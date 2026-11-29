"""Earlier standalone demonstration export and its regression-test API."""

import argparse
import csv
from dataclasses import asdict, fields, replace
from importlib.metadata import version
import json
from math import isfinite
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .config import DOCS, OUTPUT, RAW
from .data import load_data
from .evidence import Claim, MEASURED, MODEL, SCENARIO
from .figures import render_figures
from .reporting import EXECUTIVE_IDS, analytical_report, board_presentation
from .study import build_study


STATUS = "Recomputed and validated"
DEMO_OUTPUT = OUTPUT / "archive" / "demo_regenerated"
FINDING_FIELDS = ["claim_id", "requirement_id", "finding_description", "calculated_value",
                  "unit", "evidence_tier", "validation_status"]
CHECKLIST_MAP = {
    "BR-01": ["F-01"], "BR-19": list(EXECUTIVE_IDS), "BR-20": ["F-02", "F-03", "F-05"],
    "BR-24": list(EXECUTIVE_IDS), "BR-25": ["F-02", "F-21", "F-28", "F-36"],
    "BR-26": ["F-01"], "BR-30": ["F-01"],
}
GAPS = {
    "BR-21": "Chart delivered as a hypothetical stockout scenario. No observed inventory or stockout data were supplied.",
    "BR-22": "Chart delivered as a hypothetical procurement and expiry scenario. Actual purchasing and waste records were unavailable.",
    "BR-23": "Chart delivered as a hypothetical discarded-pack mass scenario. Energy, water, emissions and measured waste were unavailable.",
}


def _plain(value):
    if isinstance(value, dict):
        return {str(key): _plain(val) for key, val in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, np.generic):
        return _plain(value.item())
    if isinstance(value, float) and not isfinite(value):
        return None
    return value


def _write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")


def _write_csv(path, rows, headers):
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: json.dumps(value, ensure_ascii=False, allow_nan=False)
                if isinstance(value, (dict, list)) or value is None and key in {"calculated_value", "confidence_interval"}
                else value
                for key, value in row.items()
            })


def _validation_claim(study, data):
    quarter_count, staff_count = len(data.quarterly), len(data.region_year)
    study.add("F-01", "BR-01", f"The source tables yielded {quarter_count:,} unique region-quarters and "
              f"{staff_count:,} unique region-years after validated joins.",
              {"region_quarters": quarter_count, "region_years": staff_count,
               "missing_metrics_by_column": data.missing_metrics}, "records",
              formula="Count validated rows and confirm unique region-quarter and region-year keys",
              source=", ".join(data.raw_hashes), period="2018 Q1–2024 Q4",
              filters="All input columns and rows", aggregation="Counts at the original fact grain",
              n=quarter_count + staff_count, function="src.run_phase1._validation_claim",
              limitations="The supplied operational and workforce figures are synthetic.")


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_claims(study):
    indexed = {claim.claim_id: claim for claim in study.claims}
    _require(len(indexed) == len(study.claims), "Duplicate claim ID")
    _require(set(EXECUTIVE_IDS) <= indexed.keys(), "Executive summary evidence missing")
    for claim in indexed.values():
        _require(claim.evidence_tier in {MEASURED, MODEL, SCENARIO}, f"Unknown evidence tier for {claim.claim_id}")
        _require(claim.n > 0 and claim.calculated_value is not None, f"Missing sample or result for {claim.claim_id}")
        _require(all((claim.formula, claim.dataset_source, claim.period, claim.filters, claim.aggregation_method,
                      claim.script_and_function)), f"Missing method metadata for {claim.claim_id}")
    for key in ("F-21", "F-22", "F-23"):
        _require(indexed[key].evidence_tier == SCENARIO, f"Incorrect evidence tier for {key}")

    counts = study.tables["icu_surge"]
    _require(counts["surge_observations"].le(counts["valid_observations"]).all()
             and counts["surge_proportion"].between(0, 1).all(), "ICU counts or shares outside their denominators")
    b = study.tables["forecast_backtest"]
    _require((b["forecast_origin"] < b["year_quarter"]).all()
             and b["survey_year"].lt(b["year_quarter"].str[:4].astype(int)).all(), "Forecast contains future features")
    _require(b["interval_low_weeks"].le(b["interval_high_weeks"]).all(), "Forecast interval bounds are invalid")
    scenario = study.tables["resource_scenario"]
    _require(scenario.iloc[1]["donor_unfilled_packs"] == 0, "Stock transfer breaches donor service guardrail")

    return [_plain(asdict(replace(claim, validation_status=STATUS))) for claim in sorted(study.claims, key=lambda c: c.claim_id)]


def updated_checklist(checklist, ledger):
    with checklist.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        requirement = row["requirement_id"]
        linked = sorted({entry["claim_id"] for entry in ledger if entry["requirement_id"] == requirement}
                        | set(CHECKLIST_MAP.get(requirement, ())))
        if not linked:
            row["finding_id"] = ""
            row["completion_status"] = "Pending"
            row["incomplete_reason"] = "No verified finding linked during this pipeline run."
            continue
        row["finding_id"] = " | ".join(linked)
        row["completion_status"] = "Partial" if requirement in GAPS else "Complete"
        row["incomplete_reason"] = GAPS.get(requirement, "")
    return rows


def _export(folder, data, study, ledger, checklist):
    table_folder = folder / "tables"
    table_folder.mkdir()
    for name, frame in sorted(study.tables.items()):
        frame.to_csv(table_folder / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.12g")

    findings = [{key: entry[key] for key in FINDING_FIELDS} for entry in ledger]
    _write_json(folder / "findings.json", findings)
    _write_csv(folder / "findings.csv", findings, FINDING_FIELDS)
    _write_json(folder / "claim_ledger.json", ledger)
    _write_csv(folder / "claim_ledger.csv", ledger, [field.name for field in fields(Claim)])
    _write_csv(folder / "brief_checklist.csv", checklist, list(checklist[0]))
    _write_json(folder / "validation.json", {
        "raw_sha256": data.raw_hashes,
        "input_row_counts": data.row_counts,
        "missing_metrics": data.missing_metrics,
        "finding_count": len(ledger),
        "analytical_table_count": len(study.tables),
        "checklist_statuses": {status: sum(row["completion_status"] == status for row in checklist)
                               for status in ("Complete", "Partial", "Pending")},
        "libraries": {name: version(name) for name in ("numpy", "pandas", "scipy", "statsmodels", "matplotlib")},
    })
    render_figures(study.tables, folder / "figures")
    analytical_report(folder)
    board_presentation(folder)


def run(output=DEMO_OUTPUT):
    output = Path(output).resolve()
    if output in (RAW, OUTPUT) or RAW in output.parents:
        raise ValueError("Choose a separate demonstration output folder.")
    data = load_data()
    study = build_study(data)
    _validation_claim(study, data)
    ledger = validate_claims(study)
    checklist_path = DOCS / "brief_checklist.csv"
    checklist = updated_checklist(checklist_path, ledger)
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".phase1-", dir=output.parent) as directory:
        staged = Path(directory)
        _export(staged, data, study, ledger, checklist)
        for source in sorted(staged.rglob("*")):
            if source.is_file():
                target = output / source.relative_to(staged)
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(source, target)
    return {"findings": len(ledger), "tables": len(study.tables), "checklist": len(checklist)}


def main():
    parser = argparse.ArgumentParser(description="Run APEX HealthIQ Phase 1 from preserved challenge data.")
    parser.add_argument("--output", type=Path, default=DEMO_OUTPUT, help="Destination for demonstration artifacts.")
    args = parser.parse_args()
    result = run(args.output)
    print(f"Verified {result['findings']} findings across {result['tables']} tables and {result['checklist']} checklist items.")
    print(f"Artifacts written to {args.output.resolve()}.")


if __name__ == "__main__":
    main()
