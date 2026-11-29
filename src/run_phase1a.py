import argparse
from collections import Counter
import csv
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .brief import convert_brief
from .config import (
    BASELINE, BRAND_NAME, BRIEF_ANNUAL_BASELINE_YEAR, DOCS, FOOTER, OUTPUT,
    PHASES, PROCESSED, RAW, SURGE_THRESHOLD,
)
from .data import load_data
from .data_quality import inspect_sources, issue, outlier_flags, profile_validated_data
from .preprocessing import build_datasets, export_datasets


QUALITY_NAME = "data_quality_report"
OUTLIER_FILE = "data_quality_outliers.csv"


class Phase1AError(ValueError):
    pass


def _markdown(report):
    lines = [f"# {BRAND_NAME} Phase 1A data quality", "", f"**Status** {report['status']}", "",
             "## Source files", "", "| Source | Expected | Observed | Schema | Original hash match |",
             "| --- | ---: | ---: | --- | --- |"]
    for name, source in report["sources"].items():
        lines.append(f"| {name} | {source['expected_rows']:,} | {source['observed_rows']} | "
                     f"{source['schema_matches']} | {source['matches_original']} |")
    lines.extend(("", "## Validation", ""))
    for name, result in report["checks"].items():
        lines.append(f"- {name.replace('_', ' ').capitalize()} — {result}.")
    lines.append(f"- Missing source cells among audited columns — {report['missing_source_cells']:,}.")
    if report["issues"]:
        lines.extend(("", "### Discrepancies and validation messages", ""))
        for entry in report["issues"]:
            source = f" ({entry['dataset']})" if entry["dataset"] else ""
            message = entry["message"].rstrip(".")
            lines.append(f"- **{entry['severity'].capitalize()}** {message}{source}.")
    else:
        lines.extend(("", "All five source counts match the challenge expectations. No validation discrepancies were detected."))

    if "temporal_coverage" in report:
        span = report["temporal_coverage"]
        phase_counts = ", ".join(f"{phase} ({n})" for phase, n in span["phase_quarters"].items())
        lines.extend(("", "## Coverage and alignment", "",
                      f"The observed date dimension runs from {span['first_quarter']} to {span['last_quarter']}. "
                      f"Quarter counts by phase are {phase_counts}.",
                      "", f"There are {span['missing_performance_region_quarters']:,} missing region-quarters and "
                      f"{span['missing_workforce_region_years']:,} missing region-year surveys. "
                      f"Annual performance has {span['annual_rows_with_fewer_than_four_quarters']:,} partial region-years."))
    if report["processed"]:
        lines.extend(("", "## Processed datasets", "", "| Parquet file | Rows | Columns | Key |", "| --- | ---: | ---: | --- |"))
        for name, dataset in report["processed"].items():
            lines.append(f"| {name}.parquet | {dataset['rows']:,} | {dataset['columns']} | {', '.join(dataset['key'])} |")
        lines.extend(("", "Field-level units and dataset aggregation notes are stored in the Parquet schema. "
                      "Annualized source measures remain annualized. An annual mean of quarterly excess mortality still describes a typical quarter. "
                      "Country wait values are population-weighted aggregates of regional medians.", ""))
        feature_report = report["forecast_features"]
        if feature_report["first_target_quarter"] is not None:
            lines.append(f"Forecast targets span {feature_report['first_target_quarter']} to {feature_report['last_target_quarter']}. "
                         f"The feature builder left out {feature_report['excluded_region_quarters']:,} source region-quarters "
                         "without enough eligible historical data. Predictors are dated at or before the forecast origin.")
        outliers = report["outliers"]
        lines.extend(("", "## Outlier flags", "",
                      f"{outliers['flag_count']:,} metric-level flags are available in [{OUTLIER_FILE}]({OUTLIER_FILE}). "
                      "All source observations remain in the processed data where eligible.", "", outliers["method"]))

    lines.extend(("", "## Source notes", "", "- The dictionary calls the performance file health_performance.csv. "
                  "The supplied file is named fact_health_performance.csv.",
                  f"- The {SURGE_THRESHOLD:g}% default ICU surge threshold is an analytical choice. "
                  f"This run flags occupancy strictly above {report['icu_surge_threshold_pct']:g}%.",
                  "- Workforce was surveyed annually in Q4. The feature export treats Q4 survey data as available at quarter-end.",
                  "", FOOTER, ""))
    return "\n".join(lines)


def _write_reports(folder, report):
    folder.mkdir(parents=True, exist_ok=True)
    json_text = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    for ext, text in (("json", json_text), ("md", _markdown(report))):
        target = folder / f"{QUALITY_NAME}.{ext}"
        with TemporaryDirectory(prefix=".quality-", dir=folder) as directory:
            staged = Path(directory) / target.name
            staged.write_text(text, encoding="utf-8", newline="\n")
            staged.replace(target)


def update_phase1a_checklist(report, path=DOCS / "brief_checklist.csv"):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        fields = list(reader.fieldnames)
    phase_fields = ["phase1a_status", "phase1a_evidence", "phase1a_note"]
    fields += [name for name in phase_fields if name not in fields]
    scope_codes = {"row_count", "missing_calendar_quarters", "missing_performance_region_quarters",
                   "missing_workforce_region_years"}
    covered = not any(entry["code"] in scope_codes for entry in report["issues"])
    passed = report["status"] != "Failed"
    for row in rows:
        row["phase1a_status"] = "Pending"
        row["phase1a_evidence"] = ""
        row["phase1a_note"] = "Deferred under the current Phase 1A scope."
        if row["requirement_id"] in {"BR-01", "BR-30"}:
            verified = passed and (row["requirement_id"] == "BR-30" or covered)
            row["phase1a_status"] = "Complete" if verified else "Pending"
            row["phase1a_evidence"] = f"outputs/{QUALITY_NAME}.json"
            row["phase1a_note"] = "" if verified else "Review the Phase 1A validation report."
    with TemporaryDirectory(prefix=".phase1a-", dir=path.parent) as directory:
        staged = Path(directory) / path.name
        with staged.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        staged.replace(path)


def _processed_details(datasets, stage):
    return {
        name: {"rows": len(item.frame), "columns": len(item.frame.columns), "key": list(item.key),
               "aggregation": item.aggregation, "sha256": sha256((stage / f"{name}.parquet").read_bytes()).hexdigest()}
        for name, item in datasets.items()
    }


def _build_outputs(data, report, processed, output):
    datasets = build_datasets(data)
    flags = outlier_flags(data)
    profile_validated_data(data, report, flags)
    features = datasets["forecast_features"].frame
    report["forecast_features"] = {
        "first_target_quarter": None if features.empty else features["year_quarter"].min(),
        "last_target_quarter": None if features.empty else features["year_quarter"].max(),
        "rows_by_target_year": dict(sorted(Counter(map(str, features["year"])).items())),
        "excluded_region_quarters": len(data.quarterly) - len(features),
    }

    processed.parent.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    with (TemporaryDirectory(prefix=".phase1a-", dir=processed.parent) as directory,
          TemporaryDirectory(prefix=".phase1a-", dir=output) as report_directory):
        stage = Path(directory)
        export_datasets(datasets, stage)
        report["processed"] = _processed_details(datasets, stage)
        staged_flags = Path(report_directory) / OUTLIER_FILE
        flags.to_csv(staged_flags, index=False, encoding="utf-8-sig", lineterminator="\n")
        processed.mkdir(parents=True, exist_ok=True)
        for stage_file in sorted(stage.iterdir()):
            stage_file.replace(processed / stage_file.name)
        staged_flags.replace(output / OUTLIER_FILE)


def run(raw=RAW, output=OUTPUT, processed=PROCESSED, *, surge_threshold=SURGE_THRESHOLD):
    if not 0 <= surge_threshold <= 100:
        raise Phase1AError("ICU surge threshold must be between 0 and 100 percent.")
    raw, output, processed = (Path(path).resolve() for path in (raw, output, processed))
    if any(path == raw or raw in path.parents or path == RAW or RAW in path.parents for path in (output, processed)):
        raise Phase1AError("Choose report and processed folders outside the preserved raw data.")
    use_project_docs = (raw, output, processed) == (RAW, OUTPUT, PROCESSED)

    sources, issues = inspect_sources(raw)
    report = {
        "status": "Failed", "synthetic_data_disclosure": FOOTER, "sources": sources,
        "issues": issues, "checks": {}, "processed": {}, "pandemic_phases": PHASES,
        "general_baseline": BASELINE, "brief_annual_baseline_year": BRIEF_ANNUAL_BASELINE_YEAR,
        "icu_surge_threshold_pct": surge_threshold,
        "missing_source_cells": sum(sum(source.get("missing_values", {}).values()) for source in sources.values()),
        "libraries": {key: version(key) for key in ("pandas", "numpy", "pyarrow")},
    }

    if not any(entry["severity"] == "error" for entry in issues):
        try:
            data = load_data(raw, surge_threshold=surge_threshold)
            if any(sources[name]["sha256"] != hash_value for name, hash_value in data.raw_hashes.items()):
                raise ValueError("A source file changed during validation. Rerun with a stable input snapshot.")
            _build_outputs(data, report, processed, output)
            report["status"] = "Passed with warnings" if issues else "Passed"
        except (OSError, ValueError) as error:
            issues.append(issue("error", "validation", str(error)))
    _write_reports(output, report)
    if use_project_docs:
        convert_brief()
        update_phase1a_checklist(report)
    if report["status"] == "Failed":
        raise Phase1AError(f"Phase 1A validation failed. See {output / (QUALITY_NAME + '.md')}.")
    return report


def main():
    parser = argparse.ArgumentParser(description="Validate and prepare the APEX HealthIQ datasets.")
    parser.add_argument("--raw", type=Path, default=RAW, help="Source CSV directory.")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Data quality report directory.")
    parser.add_argument("--processed", type=Path, default=PROCESSED, help="Processed dataset directory.")
    parser.add_argument("--icu-surge-threshold", type=float, default=SURGE_THRESHOLD, help="Occupancy percentage.")
    args = parser.parse_args()
    if not 0 <= args.icu_surge_threshold <= 100:
        parser.error("--icu-surge-threshold must be between 0 and 100.")
    try:
        result = run(args.raw, args.output, args.processed, surge_threshold=args.icu_surge_threshold)
    except Phase1AError as error:
        parser.exit(1, f"{error}\n")
    print(f"Phase 1A validation {result['status'].lower()}.")
    for name, dataset in result["processed"].items():
        print(f"{name}: {dataset['rows']:,} rows × {dataset['columns']} columns")
    print(f"Data quality reports: {args.output.resolve()}")


if __name__ == "__main__":
    main()
