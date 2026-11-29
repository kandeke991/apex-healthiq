from collections import Counter
import csv
from hashlib import sha256
from itertools import product
from pathlib import Path

import pandas as pd

from .config import EXPECTED_QUARTERS, EXPECTED_SOURCE_ROWS, MEASUREMENT_UNITS, NATURAL_KEYS, PHASES, SCHEMAS
from .data import ORIGINAL_HASHES, PreparedData


OUTLIER_METHOD = (
    "Flag values outside Q1 − 1.5 × IQR or Q3 + 1.5 × IQR within income group and quarter "
    "for performance, or income group and survey year for workforce. Use at least four valid values and a positive IQR."
)
OUTLIER_COLUMNS = ["dataset", "record_id", "system_id", "system_code", "income_group", "period",
                   "metric", "value", "lower_fence", "upper_fence", "reference_n"]


def issue(severity, code, message, dataset=None):
    return {"severity": severity, "code": code, "dataset": dataset, "message": message}


def _key_audit(rows, names):
    keys = [tuple(row[name].strip() for name in names) for row in rows]
    counts = Counter(key for key in keys if all(key))
    return {"columns": list(names), "missing_rows": sum(not all(key) for key in keys),
            "duplicate_rows": sum(count - 1 for count in counts.values())}


def inspect_sources(raw: Path):
    sources, issues = {}, []
    for name, schema in SCHEMAS.items():
        path = raw / name
        summary = {"expected_rows": EXPECTED_SOURCE_ROWS[name], "observed_rows": None,
                   "schema_matches": None, "sha256": None, "matches_original": None}
        sources[name] = summary
        try:
            summary["sha256"] = sha256(path.read_bytes()).hexdigest()
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.reader(stream, strict=True)
                header = next(reader, [])
                rows = [row for row in reader if row]
        except (OSError, UnicodeError, csv.Error) as error:
            issues.append(issue("error", "source_unreadable", str(error), name))
            continue

        summary["matches_original"] = summary["sha256"] == ORIGINAL_HASHES[name]
        summary["observed_rows"] = len(rows)
        summary["schema_matches"] = tuple(header) == schema
        summary["columns"] = header
        summary["malformed_rows"] = sum(len(row) != len(header) for row in rows)
        summary["duplicate_full_rows"] = len(rows) - len({tuple(row) for row in rows})
        if summary["observed_rows"] != summary["expected_rows"]:
            issues.append(issue("warning", "row_count", f"Expected {summary['expected_rows']:,} rows, found {len(rows):,}.", name))
        if not summary["matches_original"]:
            issues.append(issue("warning", "source_hash", "File differs from the preserved challenge snapshot.", name))
        if not summary["schema_matches"]:
            issues.append(issue("error", "schema", f"Expected columns {list(schema)}, found {header}.", name))
        if summary["malformed_rows"]:
            issues.append(issue("error", "field_count", f"{summary['malformed_rows']:,} rows have an unexpected field count.", name))

        if summary["schema_matches"]:
            valid = [dict(zip(header, row, strict=True)) for row in rows if len(row) == len(header)]
            missing = {column: sum(not row[column].strip() for row in valid) for column in header}
            summary["missing_values"] = missing
            summary["primary_key"] = _key_audit(valid, (schema[0],))
            summary["natural_key"] = _key_audit(valid, NATURAL_KEYS[name])
            for key in ("primary_key", "natural_key"):
                counts = summary[key]
                if counts["missing_rows"] or counts["duplicate_rows"]:
                    issues.append(issue("error", key, f"{counts['columns']} has {counts['missing_rows']} missing "
                                        f"keys and {counts['duplicate_rows']} duplicate rows.", name))
            if sum(missing.values()):
                affected = ", ".join(f"{column} ({count})" for column, count in missing.items() if count)
                issues.append(issue("warning", "missing_values", f"Empty fields by column: {affected}.", name))
    return sources, issues


def _coverage(data):
    periods = set(EXPECTED_QUARTERS)
    system_ids = {row["system_id"] for row in data.regions}
    years = {year for year, _ in periods}
    observed_periods = {(row["year"], row["quarter"]) for row in data.dates}
    performance_keys = {(row["system_id"], (row["year"], row["quarter"])) for row in data.quarterly}
    survey_keys = {(row["system_id"], row["survey_year"]) for row in data.workforce}
    annual_keys = {(row["system_id"], row["year"]) for row in data.annual}
    perf_missing = set(product(system_ids, periods)) - performance_keys
    surveys_missing = set(product(system_ids, years)) - survey_keys

    # Bound examples in the report while retaining the exact discrepancy counts.
    return {
        "first_quarter": min(row["year_quarter"] for row in data.dates),
        "last_quarter": max(row["year_quarter"] for row in data.dates),
        "phase_quarters": {name: sum(row["pandemic_phase"] == name for row in data.dates) for name in PHASES},
        "missing_calendar_quarters": [f"{year} Q{quarter}" for year, quarter in sorted(periods - observed_periods)],
        "missing_performance_region_quarters": len(perf_missing),
        "missing_performance_examples": [{"system_id": system, "quarter": f"{year} Q{quarter}"}
                                          for system, (year, quarter) in sorted(perf_missing)[:10]],
        "missing_workforce_region_years": len(surveys_missing),
        "missing_workforce_examples": [{"system_id": system, "year": year} for system, year in sorted(surveys_missing)[:10]],
        "annual_rows_with_fewer_than_four_quarters": sum(row["quarters_observed"] < 4 for row in data.annual),
        "performance_years_without_survey": len(annual_keys - survey_keys),
        "survey_years_without_performance": len(survey_keys - annual_keys),
    }


def _outlier_panel(rows, dataset, record_id, period, metrics):
    frame = pd.DataFrame(rows).rename(columns={record_id: "record_id", period: "period"})
    keys = ["record_id", "system_id", "system_code", "income_group", "period"]
    values = frame.melt(id_vars=keys, value_vars=metrics, var_name="metric", value_name="value")
    values = values.dropna(subset=["value"]).copy()
    values["value"] = pd.to_numeric(values["value"])
    groups = values.groupby(["income_group", "period", "metric"])["value"]
    lo, hi = groups.transform("quantile", q=.25), groups.transform("quantile", q=.75)
    spread = hi - lo
    values["reference_n"] = groups.transform("size")
    values["lower_fence"] = lo - 1.5 * spread
    values["upper_fence"] = hi + 1.5 * spread
    outside = ~values["value"].between(values["lower_fence"], values["upper_fence"])
    flags = values.loc[outside & spread.gt(0) & values["reference_n"].ge(4)].copy()
    flags["dataset"] = dataset
    return flags[OUTLIER_COLUMNS]


def outlier_flags(data: PreparedData) -> pd.DataFrame:
    performance = _outlier_panel(data.quarterly, "fact_health_performance.csv", "perf_id", "year_quarter",
                                 SCHEMAS["fact_health_performance.csv"][4:])
    staff = _outlier_panel(data.workforce, "workforce.csv", "workforce_id", "survey_year",
                           SCHEMAS["workforce.csv"][5:])
    return pd.concat([performance, staff], ignore_index=True).sort_values(["dataset", "record_id", "metric"])


def profile_validated_data(data, report, flags):
    coverage = _coverage(data)
    report["temporal_coverage"] = coverage
    checks = ("schema", "primary_keys", "natural_keys", "foreign_keys", "numeric_ranges",
              "quarter_labels_and_pandemic_phases", "q4_workforce_dates", "join_cardinality")
    report["checks"] = dict.fromkeys(checks, "passed")
    for key in ("missing_calendar_quarters", "missing_performance_region_quarters", "missing_workforce_region_years",
                "annual_rows_with_fewer_than_four_quarters", "performance_years_without_survey",
                "survey_years_without_performance"):
        if coverage[key]:
            report["issues"].append(issue("warning", key, f"{key.replace('_', ' ')}: {coverage[key]}."))

    panels = {"country.csv": data.countries, "health_system.csv": data.regions,
              "fact_health_performance.csv": data.quarterly, "workforce.csv": data.workforce}
    ranges = {}
    for name, rows in panels.items():
        for column in SCHEMAS[name]:
            if column in MEASUREMENT_UNITS:
                observed = [row[column] for row in rows if row[column] is not None]
                ranges[column] = {"dataset": name, "unit": MEASUREMENT_UNITS[column],
                                  "min": min(observed, default=None), "max": max(observed, default=None),
                                  "valid_n": len(observed)}
    report["numeric_profiles"] = ranges
    report["outliers"] = {"method": OUTLIER_METHOD, "flag_count": len(flags),
                          "by_source": {name: int(n) for name, n in flags["dataset"].value_counts().items()},
                          "by_metric": {name: int(n) for name, n in flags["metric"].value_counts().items()},
                          "removed_rows": 0}
