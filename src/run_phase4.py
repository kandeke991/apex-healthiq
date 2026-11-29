"""Validate, calculate and publish Phase 4 against the reconciled Phase 1 bundle."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from .aggregation_labels import EQUAL_REGION, WITHIN_COUNTRY
from .config import DOCS, OUTPUT, PROCESSED, MEASUREMENT_UNITS
from .evidence import LINKED_SOURCE, MEASURED, MODEL
from .evidence_store import EvidenceStore
from .intelligence.indices import CSI_WEIGHTS, REI_INPUTS, REI_WEIGHTS, TOLERANCE, annual_csi, recovery, resource_efficiency
from .intelligence.prediction import BASELINE_MODEL, evaluate_forecasts
from .phase1b_export import write_json
from .phase1b_inputs import load_phase1a
from .phase1c_evidence import findings_pack, validate_ledger, write_records
from .phase1c_sources import digest
from .run_phase1 import _publish


COMMAND = "python -m src.run_phase4"
MODELS = "phase4"
CSI_FORMULA = "Weighted sum of 50 + (50/3) × clip(signed z, −3, 3), using the pooled 2018–2019 region-year mean and population standard deviation."
HRI_FORMULA = "100 × (1 − current adverse baseline gap / worst adverse baseline gap), averaged equally across at least three meaningfully disrupted indicators."
REI_FORMULA = "Equal-weight signed service z-score minus the expected score from a train-standardized, within-income ridge regression."
FORECAST_FORMULA = "Compare last observation, ridge, random forest and gradient boosting on 2023 validation. Advance only with ≥5% lower MAE and no increase in RMSE. Prefer the simpler eligible candidate within 2% of the lowest eligible MAE."


def _claim(cid, requirement, category, description, value, unit, formula, period, n, fn, tables, *,
           tier=MEASURED, geography=(), assumptions, limitations, weighting=WITHIN_COUNTRY, filters):
    return {
        "claim_id": cid, "requirement_id": requirement, "finding_description": description,
        "calculated_value": value, "unit": unit, "evidence_tier": tier, "formula": formula,
        "dataset_source": LINKED_SOURCE, "period": period, "filters": filters, "aggregation_method": weighting,
        "n": int(n), "confidence_interval": None, "assumptions": assumptions, "limitations": limitations,
        "script_and_function": fn, "weighting_label": weighting,
        "official_requirement_id": requirement if requirement.startswith("BR-") else None,
        "category": category, "country_codes": list(geography), "supporting_outputs": [f"{MODELS}/{name}.csv" for name in tables],
        "reproduce_command": COMMAND, "validation_status": "Validated against the reconciled inputs and Phase 4 checks",
    }


def model_claims(tables):
    csi = tables["csi_scores"].query("grain == 'Country' and weights == 'Primary' and year == 2024")
    best = csi.sort_values(["score", "iso3"], ascending=[False, True]).iloc[0]
    stability = tables["csi_stability"].query("year == 2024")
    rho = float(stability["rho"].min())
    hri = tables["hri_summary"].query("year == 2024")
    eligible_hri = hri.dropna(subset=["hri_pct"])
    leading_hri = eligible_hri.sort_values(["hri_pct", "iso3"], ascending=[False, True]).iloc[0]
    rei = tables["rei_scores"].query("grain == 'Country' and year == 2024")
    leaders = rei.sort_values(["rei", "iso3"], ascending=[False, True]).groupby("income_group", as_index=False).first()
    diagnostics = tables["rei_diagnostics"].query("year == 2024")
    better = int(diagnostics["mae"].lt(diagnostics["peer_mean_mae"]).sum())
    claims = [
        _claim("P4-CSI", "BR-27", "Intelligence indices",
               f"{best.country_name} had the highest 2024 country CSI ({best.score:.1f}/100). The lowest 2024 Spearman agreement across weight alternatives and grains was {rho:.3f}.",
               {"leader": best.country_name, "iso3": best.iso3, "score": float(best.score), "minimum_2024_rho": rho},
               "index points (0–100) and Spearman rho", CSI_FORMULA, "2018–2024; 2024 ranking", len(csi),
               "src.intelligence.indices.annual_csi", ("csi_scores", "csi_reference", "csi_stability"),
               geography=(best.iso3,), filters="Primary weights; complete aligned region-year inputs",
               assumptions=f"Primary weights {CSI_WEIGHTS['Primary']}. Cut points are 35, 55 and 70.",
               limitations="Project-defined scale and thresholds. A Q4 survey represents annual workforce context. Clipping compresses extreme observations."),
        _claim("P4-HRI", "BR-27", "Intelligence indices",
               f"{leading_hri.country_name} had the highest 2024 HRI ({leading_hri.hri_pct:.1f}%). {int(hri.recovery_status.eq('Full recovery').sum())} countries met the separate full elective recovery criterion.",
               {"leader": leading_hri.country_name, "iso3": leading_hri.iso3, "hri_pct": float(leading_hri.hri_pct),
                "countries_scored": len(eligible_hri), "elective_classes": {str(key): int(value)
                    for key, value in hri["recovery_status"].value_counts().items()}}, "% disruption reversed",
               HRI_FORMULA, "2018–2024; 2024 ranking", len(eligible_hri), "src.intelligence.indices.recovery",
               ("hri_indicators", "hri_summary"), geography=(leading_hri.iso3,),
               filters="Worst observed annual adverse gap, 2020–2024",
               assumptions=f"Minimum disruptions in each source unit: {TOLERANCE}. Baseline is pre-pandemic quarters for performance and 2018–2019 Q4 for workforce.",
               limitations="Ex-post trajectories use the worst disruption observed within the study. 100% means return to baseline for that indicator. The elective class uses the separate 2019 baseline."),
        _claim("P4-REI", "BR-27", "Intelligence indices",
               f"The resource benchmark beat its training peer-mean comparator on 2024 MAE in {better} of {len(diagnostics)} income groups.",
               {"within_peer_leaders": leaders[["income_group", "iso3", "country_name", "rei"]].to_dict("records"),
                "peer_groups_below_mean_baseline_mae": better, "peer_groups": len(diagnostics),
                "test_diagnostics": diagnostics.to_dict("records")}, "standardized service-score residual",
               REI_FORMULA, "2018–2024; 2023–2024 evaluation", len(rei), "src.intelligence.indices.resource_efficiency",
               ("rei_scores", "rei_diagnostics", "rei_reference"), tier=MODEL,
               filters="Complete measurements within income group; region-year training through 2022",
               assumptions=f"Service weights {REI_WEIGHTS}. Inputs: {', '.join(REI_INPUTS)}.",
               limitations="Relative residual benchmark, with weak fit possible under time shift. No patient-level case mix, volumes or PPP costs. A positive residual is a proxy for service performance against expectation."),
    ]
    for row in tables["forecast_summary"].itertuples():
        metric = row.metric
        label = {"elective_wait_weeks": "Elective waits", "ed_4hr_pct": "ED four-hour performance",
                 "icu_occupancy_pct": "ICU occupancy"}[metric]
        unit = "percentage points" if MEASUREMENT_UNITS[metric] == "%" else MEASUREMENT_UNITS[metric]
        tag = {"elective_wait_weeks": "WAIT", "ed_4hr_pct": "ED", "icu_occupancy_pct": "ICU"}[metric]
        claims.append(_claim(
            f"P4-FC-{tag}", "AP-FORECAST", "Predictive Intelligence",
            f"{label}: {row.model} had a 2024 MAE of {row.test_mae:.2f} {unit} versus {row.baseline_mae:.2f} for persistence.",
            {key: value for key, value in row._asdict().items() if key != "Index"}, unit, FORECAST_FORMULA,
            "2019–2024 evaluation; 2025 Q1 estimate", row.test_n, "src.intelligence.prediction.evaluate_forecasts",
            ("forecast_summary", "forecast_metrics", "forecast_region", "forecast_country"),
            tier=MODEL, weighting=EQUAL_REGION,
            filters="Frozen training through 2022; 2023 selection and calibration; rolling one-quarter test in 2024",
            assumptions="Finalized prior-quarter inputs and previous survey year only. Four consecutive prior wait observations required.",
            limitations="Region-level intervals use empirical 2023 error quantiles; coverage can drift. Country means have no calibrated intervals. No observed 2025 values."))
    return claims


def validate_outputs(tables):
    import numpy as np

    csi = tables["csi_scores"].dropna(subset=["score"])
    values = csi.filter(like="_contribution")
    if not csi["score"].between(0, 100).all() or not np.allclose(values.sum(axis=1), csi["score"]):
        raise ValueError("CSI contributions and range do not reconcile.")
    hri = tables["hri_summary"].query("year == 2024")
    if not hri["recovery_status"].eq("Full recovery").eq(hri["wait_2024_weeks"].le(hri["wait_2019_weeks"])).all():
        raise ValueError("Elective classifications disagree with the verified 2019 benchmark.")
    structural = tables["hri_indicators"]
    if structural.loc[~structural["meaningful_disruption"], "recovery_pct"].notna().any():
        raise ValueError("HRI requires a material positive adverse gap.")
    rei = tables["rei_scores"]
    if not np.allclose(rei["rei"], rei["observed"] - rei["expected"]):
        raise ValueError("REI residuals do not reconcile.")
    rows = tables["forecast_region"]
    test = rows[rows["stage"].eq("Held-out 2024")]
    forward = rows[rows["stage"].eq("Forward estimate")]
    if not (test["year"].eq(2024).all() and forward["year_quarter"].eq("2025 Q1").all() and
            forward["actual"].isna().all() and rows["prediction"].between(rows["lower"], rows["upper"]).all() and
            pd.to_datetime(rows["survey_quarter_end_date"]).le(pd.to_datetime(rows["forecast_origin_end_date"])).all()):
        # Quantiles need not straddle zero mathematically; these inputs are expected to do so.
        raise ValueError("Forecast temporal or interval validation failed.")
    for summary in tables["forecast_summary"].itertuples():
        cut = test[test["metric"].eq(summary.metric)]
        if not np.isclose(np.abs(cut["actual"] - cut["prediction"]).mean(), summary.test_mae):
            raise ValueError("Reported held-out error does not reconcile with the predictions.")


def run(output=OUTPUT, processed=PROCESSED, destination=None):
    output = Path(output).resolve()
    destination = Path(destination).resolve() if destination else output / MODELS
    store = EvidenceStore(output, include_models=False)
    inputs = load_phase1a(Path(processed), output)
    annual = pd.DataFrame(inputs.data.region_year)
    quarterly = pd.DataFrame(inputs.data.quarterly)
    csi, csi_ref, stability = annual_csi(annual)
    hri, hri_summary = recovery(inputs.country_year, store.table("country_quarter"), store.table("elective_recovery_rank"))
    rei, rei_diagnostics, rei_ref = resource_efficiency(annual)
    summary, metrics, region, country = evaluate_forecasts(inputs.forecast_features, quarterly, annual)
    tables = {
        "csi_scores": csi, "csi_reference": csi_ref, "csi_stability": stability,
        "hri_indicators": hri, "hri_summary": hri_summary, "rei_scores": rei, "rei_diagnostics": rei_diagnostics,
        "rei_reference": rei_ref, "forecast_summary": summary, "forecast_metrics": metrics,
        "forecast_region": region, "forecast_country": country,
    }
    validate_outputs(tables)
    additions = model_claims(tables)
    combined = [*store.findings(), *additions]
    validate_ledger(combined)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".phase4-", dir=destination.parent) as temp:
        stage = Path(temp)
        for name, table in tables.items():
            table.to_csv(stage / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n", float_format="%.15g")
        for name, rows in (("claim_ledger", combined), ("findings_pack", findings_pack(combined))):
            write_json(stage / f"{name}.json", rows)
            write_records(stage / f"{name}.csv", rows)
        manifest = {
            "base_manifest_sha256": digest(output / "dashboard_data" / "manifest.json"),
            "base_claim_ledger_sha256": digest(output / "claim_ledger.json"),
            "files": {file.name: digest(file) for file in sorted(stage.iterdir())},
            "rows": {name: len(table) for name, table in tables.items()},
            "claims_added": [claim["claim_id"] for claim in additions],
        }
        write_json(stage / "manifest.json", manifest)
        _publish(stage, destination)
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Path to the verified Phase 1 output folder.")
    parser.add_argument("--processed", type=Path, default=PROCESSED, help="Path to the linked Phase 1A Parquet files.")
    parser.add_argument("--destination", type=Path, help="Optional independent Phase 4 output location.")
    args = parser.parse_args()
    tables = run(args.output, args.processed, args.destination)
    print(tables["forecast_summary"][["metric", "model", "test_mae", "test_rmse",
                                     "baseline_mae", "interval_coverage"]].to_string(index=False))
    print(f"Published {len(tables)} validated model tables, the extended ledger and Findings Pack.")


if __name__ == "__main__":
    main()
