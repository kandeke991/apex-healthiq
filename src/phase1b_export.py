from dataclasses import asdict
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

import numpy as np

from .aggregation_labels import FIGURE_WEIGHTS, UNWEIGHTED_COUNTS, table_weighting, weighting_label
from .config import CHART_CAPTION, FOOTER, MEASUREMENT_UNITS
from .evidence import COUNTRY_AGG, PERIOD, REGION_AGG, Study
from .phase1b_charts import FIGURE_COMPANIONS, FIGURE_FILTERS, FIGURE_TABLES, render_statistical_figures


ANNUAL = "2018–2024"
COUNTRY = "Population-weighted regions within country"
PHASE = f"{COUNTRY_AGG}; equal-quarter means within each phase"
CONTROLS = "Equal-region observations with country and time controls; region-clustered inference by default"
WAIT_LIMIT = "Country values are population-weighted averages of regional median waits."
RATE_LIMIT = "Patient, visit, discharge and staffed ICU bed denominators are unavailable."
STAFF_LIMIT = "Observed annual Q4 surveys are used once per region-year."
MODEL_LIMIT = "Associations in simulated data; omitted case mix and local prices can confound them. Intervals are pointwise."
DISEASE_LIMIT = "Recorded illness depends on access, diagnosis and reporting. Crude cardiovascular and cancer rates also depend on age."
RESOURCE_LIMIT = "Length of stay, beds, readmissions and ICU occupancy are operational measures. Waste and stock levels are unavailable."
ALL = "All eligible rows in the challenge dataset"
TABLE_NOTES = {
    "country_quarter": (PERIOD, COUNTRY, ALL, RATE_LIMIT + " " + WAIT_LIMIT),
    "acute_icu_by_country": ("2018 Q1–2021 Q3", PHASE, "Pre-pandemic and acute phases", RATE_LIMIT),
    "quarterly_signals": (PERIOD, COUNTRY_AGG, "All 28 quarters", RATE_LIMIT),
    "respiratory_phases": (PERIOD, PHASE, "All four phases; pre-pandemic is the reference", DISEASE_LIMIT),
    "icu_surge": (PERIOD, REGION_AGG, "Country × phase × threshold 80%, 85% or 90%; strict exceedance", RESOURCE_LIMIT),
    "icu_surge_sensitivity": (PERIOD, REGION_AGG, "Across country records pooled within phase; thresholds 80%, 85% and 90%", RESOURCE_LIMIT),
    "acute_phase_comparison": (PERIOD, PHASE, "Four phases by country and equal-country headline", RATE_LIMIT),
    "icu_occupancy_recovery": (PERIOD, PHASE, "Pre-pandemic, acute and post-pandemic phases; percent closed needs positive acute rise", RATE_LIMIT),
    "elective_wait_by_country": ("2019, 2021 and 2024", COUNTRY, "Equal-quarter annual means; all countries", WAIT_LIMIT),
    "elective_recovery_rank": ("2019, 2021 and 2024", COUNTRY, "All countries; near recovery threshold is one week above baseline", WAIT_LIMIT),
    "elective_recovery_quarters": ("2022 Q1–2024 Q4", COUNTRY, "Sweden, Norway, Denmark, Finland and Germany", WAIT_LIMIT),
    "uk_eu_annual": (ANNUAL, COUNTRY_AGG, "United Kingdom versus the ten EU members in the data; 2019 UK baseline", WAIT_LIMIT + " Nominal USD and annual Q4 vacancies."),
    "workforce_annual": (ANNUAL, COUNTRY_AGG, "All Q4 surveys", STAFF_LIMIT),
    "burnout_high_income": (ANNUAL, COUNTRY_AGG, "United Kingdom and other high-income countries", STAFF_LIMIT),
    "signal_peak_timing": (PERIOD, COUNTRY_AGG, "Calendar-quarter extrema for ICU, ED and waits; workforce extrema from Q4 surveys", "Observed timing does not establish causality."),
    "vacancy_burnout_points": (ANNUAL, REGION_AGG, "All region-year survey pairs", STAFF_LIMIT),
    "vacancy_burnout_correlations": (ANNUAL, REGION_AGG, "Complete vacancy and burnout pairs; Pearson and Spearman", "95% region-block bootstrap intervals. Pooled correlations include between-region and time variation."),
    "disease_by_who_region": (ANNUAL, COUNTRY_AGG, "Six WHO regions; annual performance", DISEASE_LIMIT + " Diabetes is age-adjusted. Two WHO regions have one country each."),
    "cancer_by_income": (ANNUAL, COUNTRY_AGG, "High- and low-income countries only", DISEASE_LIMIT),
    "bed_day_pressure_proxy": (ANNUAL, COUNTRY, "Mean length of stay scaled to a reference 100 stays", RESOURCE_LIMIT),
    "outlier_summary": (PERIOD, REGION_AGG, "Source, metric, country, income group and phase; Q4 date for surveys", "Denominator is valid metric cells. IQR flags do not imply invalid values."),
    "feature_eligibility": (PERIOD, REGION_AGG, "History of four consecutive quarters and previous year's available Q4 survey", "Counts eligible historical targets. This is preparation for later modeling."),
    "country_annual_overview": (ANNUAL, COUNTRY, "Phase 1A country-year benchmark, all countries", RATE_LIMIT + " " + STAFF_LIMIT),
    "spending_peer_groups": (ANNUAL, COUNTRY_AGG, "By supplied income group or healthcare financing label; equal-country each year", "Financing categories are editorial. One group contains a single country. Spending is nominal USD."),
    "spending_by_country": (ANNUAL, f"{COUNTRY}; equal-year average", "All countries and the latest year", "Annualized nominal USD per person. Purchasing power and service volume are unavailable."),
    "staffing_annual_trends": (ANNUAL, COUNTRY_AGG, "All annual Q4 surveys", STAFF_LIMIT),
    "resource_pressure_by_region": (ANNUAL, "Equal-region observations compared with equal-country peer means", "Peer set excludes the region's country and matches income group and year", RESOURCE_LIMIT),
    "controlled_estimates": (ANNUAL, CONTROLS, "Four outcomes; pooled basic and full adjustment, country-clustered robustness, and income-group fits", MODEL_LIMIT),
    "disease_operational_associations": (ANNUAL, CONTROLS, "Recorded disease terms in the full models for all four operational outcomes", DISEASE_LIMIT + " " + MODEL_LIMIT),
    "lagged_operational_associations": (PERIOD, CONTROLS, "Within-region lags of 1, 2 and 4 quarters or 1 and 2 survey years", "Timing is associational. Holm adjustment is within frequency and workforce is never expanded to quarters."),
    "null_diagnostics": (PERIOD, CONTROLS, "Area type, quarter, beds versus readmissions, and doctors versus burnout; Holm across tests", "An inconclusive test is compatible with several effect sizes."),
    "null_category_contrasts": (PERIOD, CONTROLS, "Area categories and quarter labels against their respective model reference", "Intervals are pointwise. Joint tests and Holm-adjusted p values are in null_diagnostics."),
}

NUMERIC_UNITS = {
    "pre_icu_pct": "%", "acute_icu_pct": "%", "post_icu_pct": "%", "threshold_pct": "%",
    "surge_proportion": "proportion (0–1)", "surge_quarters": "quarters", "valid_quarters": "quarters",
    "surge_observations": "region-quarters", "valid_observations": "region-quarters",
    "quarter": "calendar quarter", "year": "calendar year", "quarters_from_icu_peak": "quarters",
    "bed_days_per_100_stays_proxy": "bed-days per reference 100 stays",
    "avg_length_of_stay_days_peer": "days", "readmission_30d_pct_peer": "%",
    "coefficient": "Per row outcome and predictor units; correlations are unitless",
    "std_error": "Same units as coefficient", "ci_low": "Same units as coefficient", "ci_high": "Same units as coefficient",
    "p_value": "unitless probability", "p_holm": "unitless probability",
    "p_holm_within_grain": "unitless probability", "r_squared": "proportion (0–1)",
    "statistic": "test statistic, unitless", "n": "observations", "clusters": "clusters",
    "lag": "per row lag_unit", "source_region_quarters": "region-quarters",
    "eligible_region_quarters": "region-quarters", "excluded_region_quarters": "region-quarters",
    "uk_spend_usd": "annualized USD per person", "eu_spend_usd": "annualized USD per person",
    "spend_gap_usd": "annualized USD per person", "spend_latest_annualized_usd": "annualized USD per person",
    "vacancy_gap_pp": "percentage points",
}


def _column_units(name):
    if name in MEASUREMENT_UNITS:
        return MEASUREMENT_UNITS[name]
    if name in NUMERIC_UNITS:
        return NUMERIC_UNITS[name]
    if name.endswith("_pp"):
        return "percentage points"
    if name.endswith(("_pct", "_percent")):
        return "%"
    if name.endswith("_weeks"):
        return "weeks"
    if name.endswith("_days"):
        return "days"
    if name.endswith("_id"):
        return "identifier"
    if name.startswith("df_"):
        return "degrees of freedom"
    return "count"


def table_catalog(tables):
    if set(tables) != set(TABLE_NOTES):
        missing = set(tables) - set(TABLE_NOTES)
        unused = set(TABLE_NOTES) - set(tables)
        raise ValueError(f"Table metadata mismatch. Missing {sorted(missing)}, unused {sorted(unused)}.")
    catalog = {}
    for name, frame in sorted(tables.items()):
        period, aggregation, filters, limitations = TABLE_NOTES[name]
        catalog[name] = {"file": f"tables/{name}.csv", "period": period, "aggregation": aggregation,
                         "weighting_label": table_weighting(name, aggregation),
                         "filters": filters, "limitations": limitations, "rows": len(frame),
                         "units": {col: _column_units(col) for col in frame.select_dtypes(include="number").columns}}
    for name in ("vacancy_burnout_correlations",):
        catalog[name]["units"].update({key: "correlation (unitless)" for key in ("coefficient", "ci_low", "ci_high")})
    for name in ("acute_phase_comparison", "icu_occupancy_recovery"):
        catalog[name]["weighting_label"] = "See per-row weighting_label for pooled and individual country results"
    return catalog


def _json_ready(value):
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_ready(item) for item in value]
    if isinstance(value, np.generic):
        return _json_ready(value.item())
    return None if isinstance(value, float) and not isfinite(value) else value


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(_json_ready(value), ensure_ascii=False, allow_nan=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


def provisional_findings(study: Study) -> dict:
    findings = {}
    for claim in study.claims:
        if claim.claim_id in findings or claim.n <= 0 or not claim.formula:
            raise ValueError(f"Invalid or repeated provisional finding {claim.claim_id}.")
        fields = asdict(claim)
        fields.pop("reproduce_command")
        fields.pop("validation_status")
        fields["assumptions"] = fields["assumptions"] or "The supplied synthetic panel and source definitions apply."
        fields["limitations"] = fields["limitations"] or "Interpret this result within its documented synthetic-data scope."
        fields["weighting_label"] = (UNWEIGHTED_COUNTS if claim.claim_id in {"PB-01", "PB-02"}
                                     else weighting_label(claim.aggregation_method))
        findings[claim.claim_id] = fields
    return findings


def publish_analysis(folder: Path, study: Study, findings, catalog) -> None:
    tables = folder / "tables"
    tables.mkdir(parents=True)
    for name, frame in sorted(study.tables.items()):
        file = tables / f"{name}.csv"
        frame.to_csv(file, index=False, encoding="utf-8-sig", lineterminator="\n", float_format="%.15g")
        catalog[name]["sha256"] = sha256(file.read_bytes()).hexdigest()
    write_json(folder / "provisional_findings.json", findings)
    figures = {
        file: {"primary_source_table": table, **{key: catalog[table][key] for key in (
            "period", "aggregation", "filters", "limitations", "units",
        )}, "caption": CHART_CAPTION, "weighting_label": FIGURE_WEIGHTS[file],
               "companion_tables": {name: catalog[name] for name in FIGURE_COMPANIONS.get(file, ())}}
        for file, table in FIGURE_TABLES.items()
    }
    for file, filter_note in FIGURE_FILTERS.items():
        figures[file]["filters"] += f" {filter_note}"
    render_statistical_figures(study.tables, folder / "figures")
    for name, entry in figures.items():
        entry["sha256"] = sha256((folder / "figures" / name).read_bytes()).hexdigest()
    write_json(folder / "catalog.json", {
        "data_disclosure": FOOTER, "tables": catalog, "figures": figures,
        "provisional_findings_sha256": sha256((folder / "provisional_findings.json").read_bytes()).hexdigest(),
    })
