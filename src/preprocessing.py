from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .config import BOOLEAN_COLUMNS, FOOTER, INTEGER_COLUMNS, MEASUREMENT_UNITS, PERFORMANCE, SCHEMAS, WORKFORCE
from .data import PreparedData, weighted_means
from .features import FEATURES, FEATURE_UNITS, WAIT, forecast_features


COVERAGE_UNITS = {"quarters_observed": "quarters", "performance_regions": "regions",
                  "workforce_survey_regions": "regions", "complete_performance_regions": "regions"}
ALL_UNITS = {**MEASUREMENT_UNITS, **FEATURE_UNITS, **COVERAGE_UNITS}
COUNTRY_YEAR = [*SCHEMAS["country.csv"], "year"]
ANNUAL_METHOD = "Equal-quarter mean of available observations within each region-year in source units."


@dataclass(frozen=True)
class ProcessedDataset:
    frame: pd.DataFrame
    key: tuple[str, ...]
    aggregation: str


def country_benchmark(data: PreparedData) -> pd.DataFrame:
    """Combine independent population-weighted country-year summaries at their common grain."""
    key = ("country_id", "year")
    performance = weighted_means(data.annual, COUNTRY_YEAR, list(PERFORMANCE))
    staffing = weighted_means(data.workforce, COUNTRY_YEAR, list(WORKFORCE))
    performance_counts = Counter((row["country_id"], row["year"]) for row in data.annual)
    staff_counts = Counter((row["country_id"], row["year"]) for row in data.workforce)
    full_year_counts = Counter((row["country_id"], row["year"]) for row in data.annual
                               if row["quarters_observed"] == 4)
    performance = pd.DataFrame(performance, columns=COUNTRY_YEAR + list(PERFORMANCE))
    staffing = pd.DataFrame(staffing, columns=COUNTRY_YEAR + list(WORKFORCE))
    benchmark = performance.merge(staffing, on=COUNTRY_YEAR, how="outer", validate="one_to_one")
    keys = list(benchmark[list(key)].itertuples(index=False, name=None))
    benchmark["performance_regions"] = [performance_counts[k] for k in keys]
    benchmark["complete_performance_regions"] = [full_year_counts[k] for k in keys]
    benchmark["workforce_survey_regions"] = [staff_counts[k] for k in keys]
    return benchmark.sort_values(list(key)).reset_index(drop=True)


def build_datasets(data: PreparedData) -> dict[str, ProcessedDataset]:
    sets = {
        "quarterly_performance": ProcessedDataset(
            pd.DataFrame(data.quarterly), ("system_id", "date_id"), "Original region-quarter observations.",
        ),
        "annual_performance": ProcessedDataset(
            pd.DataFrame(data.annual), ("system_id", "year"), ANNUAL_METHOD,
        ),
        "annual_workforce_performance": ProcessedDataset(
            pd.DataFrame(data.region_year), ("system_id", "year"),
            f"{ANNUAL_METHOD} Left join to at most one Q4 survey from the same region and year.",
        ),
        "country_benchmark": ProcessedDataset(
            country_benchmark(data), ("country_id", "year"),
            "Population-weighted region-year means within each country. The performance and survey summaries are independent.",
        ),
        "forecast_features": ProcessedDataset(
            forecast_features(data), ("system_id", "year_quarter"),
            "One-quarter-ahead target with four consecutive prior quarters and the previous survey year.",
        ),
    }
    for name, dataset in sets.items():
        keys = list(dataset.key)
        if dataset.frame[keys].isna().any().any() or dataset.frame.duplicated(keys).any():
            raise ValueError(f"Unexpected null or duplicate key in processed dataset {name}: {keys}")
    if len(sets["annual_performance"].frame) != len(sets["annual_workforce_performance"].frame):
        raise ValueError("Workforce join changed the number of region-year observations")
    return sets


def _arrow_type(name):
    if name in INTEGER_COLUMNS or name in COVERAGE_UNITS:
        return pa.int64()
    if name in BOOLEAN_COLUMNS or name == "icu_surge":
        return pa.bool_()
    if name in ALL_UNITS:
        return pa.float64()
    return pa.string()


def export_datasets(datasets: dict[str, ProcessedDataset], directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, dataset in datasets.items():
        fields = []
        for column in dataset.frame.columns:
            metadata = {}
            if column in ALL_UNITS:
                metadata["unit"] = ALL_UNITS[column]
            if name == "forecast_features":
                if column == WAIT:
                    metadata["role"] = "target"
                elif column in FEATURES:
                    metadata["role"] = "predictor"
            fields.append(pa.field(column, _arrow_type(column), metadata=metadata or None))
        schema = pa.schema(fields, metadata={"key": ", ".join(dataset.key), "aggregation": dataset.aggregation,
                                             "disclosure": FOOTER})
        table = pa.Table.from_pandas(dataset.frame, schema=schema, preserve_index=False)
        pq.write_table(table, directory / f"{name}.parquet", compression="snappy")

    datasets["country_benchmark"].frame.to_csv(directory / "country_benchmark.csv", index=False,
                                                encoding="utf-8-sig", lineterminator="\n")
