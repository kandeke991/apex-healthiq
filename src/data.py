from calendar import monthrange
from collections import defaultdict
import csv
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from math import isfinite
from pathlib import Path

from .config import (
    BOOLEAN_COLUMNS, EXPECTED_QUARTERS, INTEGER_COLUMNS, MEASUREMENT_UNITS,
    NATURAL_KEYS, PERFORMANCE, PHASES, RAW, SCHEMAS, STUDY_END, STUDY_START,
    SURGE_THRESHOLD, WORKFORCE,
)


ORIGINAL_HASHES = {
    "country.csv": "b8d0a64643400aa30d0538449f68bdeae9a8b40ad5b582d488afff21cf6539d8",
    "date.csv": "d96c5d6a5518e914524ebf38224da8b103be3e5b897731707117d7696cc0c03e",
    "health_system.csv": "32053d23b0f5b6accbcc7392625f5056d1a76295d2bf2b78f271c5196e97fffa",
    "fact_health_performance.csv": "817086491231664e70d518a7fc14448d24d48ba2db3cd3e0afc5f66be5c9399c",
    "workforce.csv": "6fed8883645e343959c2d0bd24464ab4699400f566eaa264577f3666e32c8308",
}
ANNUAL_KEYS = ["system_id", "country_id", "year"]
CONTEXT = SCHEMAS["health_system.csv"]
REGION_YEAR_CONTEXT = (*CONTEXT, *SCHEMAS["country.csv"][1:], "year")
GRAIN_LABELS = {
    "country.csv": "country code", "date.csv": "calendar", "health_system.csv": "system code",
    "fact_health_performance.csv": "region-quarter", "workforce.csv": "region-survey-year",
}
Row = dict[str, str | int | float | bool | None]


@dataclass(frozen=True)
class PreparedData:
    quarterly: list[Row]
    annual: list[Row]
    workforce: list[Row]
    region_year: list[Row]
    countries: list[Row]
    dates: list[Row]
    regions: list[Row]
    raw_hashes: dict[str, str]
    row_counts: dict[str, int]
    missing_metrics: dict[str, int]


def _parse(column: str, value: str):
    if column in BOOLEAN_COLUMNS:
        return {"TRUE": True, "FALSE": False}[value]
    if column in INTEGER_COLUMNS:
        number = int(value)
        if number < (0 if column == "hospitals_count" else 1):
            raise ValueError("Invalid integer range")
        return number
    if column in MEASUREMENT_UNITS:
        if not value.strip() and column != "population_millions":
            return None
        number = float(value)
        bounded = column.endswith("_pct") or column == "burnout_index"
        if (not isfinite(number) or (bounded and not 0 <= number <= 100)
                or (column != "excess_mortality_per_100k" and number < 0)
                or (column == "population_millions" and number == 0)):
            raise ValueError("Invalid metric range")
        return number
    if not value.strip():
        raise ValueError("Missing value")
    return value


def _table(path: Path, expected: tuple[str, ...]) -> list[Row]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != expected:
            raise ValueError(f"Unexpected columns in {path.name}: {reader.fieldnames}")
        rows = []
        for line, raw in enumerate(reader, start=2):
            if None in raw or None in raw.values():
                raise ValueError(f"Invalid field count in {path.name} row {line}")
            row = {}
            for column, value in raw.items():
                try:
                    row[column] = _parse(column, value)
                except (ValueError, KeyError) as error:
                    raise ValueError(f"Invalid {path.name} row {line}, {column}: {value!r}") from error
            rows.append(row)
    if not rows:
        raise ValueError(f"No data rows in {path.name}")
    return rows


def _unique(rows: list[Row], keys: tuple[str, ...] | list[str], label: str):
    index = {tuple(row[key] for key in keys): row for row in rows}
    if len(index) != len(rows):
        raise ValueError(f"Duplicate {label} key: {keys}")
    return index


def _quarter_calendar(dates: list[Row]) -> None:
    outside_scope = {(row["year"], row["quarter"]) for row in dates} - set(EXPECTED_QUARTERS)
    if outside_scope:
        raise ValueError(f"Calendar has invalid quarters outside {STUDY_START}–{STUDY_END}: {sorted(outside_scope)}")
    for row in dates:
        year, quarter = row["year"], row["quarter"]
        end_month = 3 * quarter
        label = f"{year} Q{quarter}"
        first = date(year, end_month - 2, 1).isoformat()
        last = date(year, end_month, monthrange(year, end_month)[1]).isoformat()
        if (row["quarter_start_date"], row["quarter_end_date"], row["year_quarter"]) != (first, last, label):
            raise ValueError("Calendar dates and quarter labels disagree")
        phase, = (name for name, (start, end) in PHASES.items() if start <= label <= end)
        if row["pandemic_phase"] != phase or row["is_acute_pandemic"] != (phase == "Acute Pandemic"):
            raise ValueError(f"Calendar disagrees with the documented phase for {label}")


def _fact_context(fact, regions, countries, dates):
    result = []
    for row in fact:
        try:
            region = regions[(row["system_id"], row["country_id"])]
            country = countries[(row["country_id"],)]
            quarter = dates[(row["date_id"],)]
        except KeyError as error:
            raise ValueError("Invalid foreign key or region-country mismatch in a fact table") from error
        result.append({**row, **{key: region[key] for key in CONTEXT}, **country, **quarter})
    return sorted(result, key=lambda row: (row["system_id"], row["year"], row["quarter"]))


def load_data(raw: Path = RAW, *, surge_threshold: float = SURGE_THRESHOLD) -> PreparedData:
    if not 0 <= surge_threshold <= 100:
        raise ValueError("ICU surge threshold must be between 0 and 100 percent")
    tables = {name: _table(raw / name, columns) for name, columns in SCHEMAS.items()}
    countries = tables["country.csv"]
    dates = tables["date.csv"]
    regions = tables["health_system.csv"]
    perf = tables["fact_health_performance.csv"]
    staff = tables["workforce.csv"]
    for name, columns in SCHEMAS.items():
        _unique(tables[name], (columns[0],), name)
        _unique(tables[name], NATURAL_KEYS[name], GRAIN_LABELS[name])
    _quarter_calendar(dates)
    country_keys = _unique(countries, ["country_id"], "country")
    if any((row["country_id"],) not in country_keys for row in regions):
        raise ValueError("Region references an unknown country")
    context = (_unique(regions, ["system_id", "country_id"], "region-country"), country_keys,
               _unique(dates, ["date_id"], "date"))
    quarterly = _fact_context(perf, *context)
    workforce = _fact_context(staff, *context)
    if any(row["survey_year"] != row["year"] or row["quarter"] != 4 for row in workforce):
        raise ValueError("Every staff survey must match Q4 of its survey year")
    for row in quarterly:
        occupancy = row["icu_occupancy_pct"]
        row["icu_surge"] = None if occupancy is None else occupancy > surge_threshold
    annual = annual_performance(quarterly)
    region_year = _join_region_year(annual, workforce)
    missing = {column: sum(row[column] is None for row in quarterly) for column in PERFORMANCE}
    missing.update({column: sum(row[column] is None for row in workforce) for column in WORKFORCE})
    return PreparedData(
        quarterly=quarterly, annual=annual, workforce=workforce, region_year=region_year,
        countries=countries, dates=dates, regions=regions,
        raw_hashes={name: sha256((raw / name).read_bytes()).hexdigest() for name in SCHEMAS},
        row_counts={name: len(rows) for name, rows in tables.items()}, missing_metrics=missing,
    )


def annual_performance(quarterly: list[Row]) -> list[Row]:
    by_year = defaultdict(list)
    for row in quarterly:
        by_year[tuple(row[key] for key in ANNUAL_KEYS)].append(row)
    output = []
    for quarters in by_year.values():
        annual = {name: quarters[0][name] for name in REGION_YEAR_CONTEXT}
        annual["quarters_observed"] = len(quarters)
        for metric in PERFORMANCE:
            values = [row[metric] for row in quarters if row[metric] is not None]
            # An annualized rate remains annualized after averaging quarterly observations.
            annual[metric] = sum(values) / len(values) if values else None
        output.append(annual)
    return output


def _join_region_year(annual: list[Row], workforce: list[Row]) -> list[Row]:
    surveys = _unique(workforce, ANNUAL_KEYS, "annual workforce")
    output = []
    for row in annual:
        survey = surveys.get(tuple(row[key] for key in ANNUAL_KEYS), {})
        output.append({
            **row, **{key: survey.get(key) for key in ("workforce_id", "survey_year", *WORKFORCE)},
            "survey_quarter_end_date": survey.get("quarter_end_date"),
        })
    return output


def weighted_means(rows: list[Row], groups: list[str], columns: list[str]) -> list[Row]:
    """Population-weight valid values separately for each metric in each group."""
    by_group = defaultdict(list)
    for row in rows:
        by_group[tuple(row[group] for group in groups)].append(row)
    output = []
    for key, members in sorted(by_group.items()):
        result = dict(zip(groups, key, strict=True))
        for column in columns:
            valid = [(row[column], row["population_thousands"]) for row in members if row[column] is not None]
            weight = sum(count for _, count in valid)
            result[column] = sum(value * count for value, count in valid) / weight if weight > 0 else None
        output.append(result)
    return output
