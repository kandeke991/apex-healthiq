import csv
import json
from pathlib import Path

from .aggregation_labels import EQUAL_COUNTRY, EQUAL_REGION, GLOBAL_POPULATION, WITHIN_COUNTRY
from .config import CHART_CAPTION, FOOTER, PHASES, SURGE_THRESHOLD
from .evidence import MEASURED, MODEL, SCENARIO
from .phase1b_export import write_json
from .phase1c_sources import EvidenceSources, digest
from .reconciliation import compare


COMMAND = "python -m src.run_phase1"
EXECUTIVE_IDS = ("F-02", "F-05", "PB-09", "F-13", "PB-08")
EXECUTIVE_INTERPRETATION = {
    "F-02": "The acute phase put substantially greater pressure on intensive care across the scenario.",
    "F-05": "Elective access had yet to return to the 2019 benchmark by the end of the scenario.",
    "PB-09": "Emergency access continued to deteriorate after ICU occupancy had reached its highest point.",
    "F-13": "Vacancies and reported burnout tended to move together across region-year surveys.",
    "PB-08": "Joint gaps in stays and readmissions identify regions for further operational review.",
}
CATEGORY_CLAIMS = {
    "Data foundation": ("F-01", "PB-01", "PB-02"),
    "Pandemic shock and acute care": ("F-02", "F-03", "F-04", "F-31", "PB-03", "PB-05"),
    "Elective backlog and recovery": ("F-05", "F-06", "F-07", "F-08", "F-09", "PB-04"),
    "Healthcare expenditure": ("F-10", "F-11", "F-37", "PB-06", "PB-10"),
    "Workforce pressure": ("F-12", "F-13", "F-14", "F-15", "F-28", "PB-07"),
    "Long-running disease trends": ("F-16", "F-17", "F-18", "PB-11"),
    "Delayed operational deterioration": ("F-32", "PB-09", "PB-12"),
    "Resource-pressure indicators": ("F-36",),
    "Peer-group comparisons": ("PB-08",),
    "Null findings": ("F-29", "PB-13"),
}
MODEL_CLAIMS = {"F-28", "F-29", "F-37", "PB-10", "PB-11", "PB-12", "PB-13"}
SUPPORT = {
    "F-02": ("acute_phase_comparison", "acute_icu_by_country"),
    "F-03": ("quarterly_signals",), "F-04": ("respiratory_phases", "quarterly_signals"),
    "F-05": ("elective_wait_by_country",), "F-06": ("elective_wait_by_country",),
    "F-07": ("elective_recovery_quarters",), "F-08": ("uk_eu_annual",),
    "F-09": ("uk_eu_annual",), "F-10": ("uk_eu_annual",), "F-11": ("uk_eu_annual",),
    "F-12": ("workforce_annual",), "F-13": ("vacancy_burnout_correlations", "vacancy_burnout_points"),
    "F-14": ("uk_eu_annual",), "F-15": ("burnout_high_income",),
    "F-16": ("disease_by_who_region",), "F-17": ("disease_by_who_region",), "F-18": ("cancer_by_income",),
    "F-28": ("controlled_estimates",), "F-29": ("controlled_estimates",),
    "F-31": ("icu_surge", "icu_surge_sensitivity"), "F-32": ("signal_peak_timing",),
    "F-36": ("bed_day_pressure_proxy",), "F-37": ("controlled_estimates",),
    "PB-01": ("outlier_summary",), "PB-02": ("feature_eligibility",),
    "PB-03": ("icu_occupancy_recovery", "acute_phase_comparison"),
    "PB-04": ("elective_recovery_rank",), "PB-05": ("icu_surge_sensitivity", "icu_surge"),
    "PB-06": ("spending_by_country", "spending_peer_groups"),
    "PB-07": ("staffing_annual_trends",), "PB-08": ("resource_pressure_by_region",),
    "PB-09": ("signal_peak_timing", "country_quarter"), "PB-10": ("controlled_estimates",),
    "PB-11": ("disease_operational_associations",), "PB-12": ("lagged_operational_associations",),
    "PB-13": ("null_diagnostics", "null_category_contrasts"),
}
PROFILE_TABLES = {
    "quarterly_trends": "country_quarter",
    "annual_benchmarks": "country_annual_overview",
    "pandemic_phases": "acute_phase_comparison",
    "elective_recovery": "elective_recovery_rank",
    "icu_recovery": "icu_occupancy_recovery",
    "spending": "spending_by_country",
    "surge_frequency": "icu_surge",
    "resource_pressure": "resource_pressure_by_region",
}
GLOBAL_TABLES = {
    "quarterly_trends": "quarterly_signals",
    "pandemic_phases": "acute_phase_comparison",
    "surge_sensitivity": "icu_surge_sensitivity",
    "workforce_trends": "staffing_annual_trends",
    "spending_by_group": "spending_peer_groups",
    "international_comparison": "country_annual_overview",
    "uk_vs_eu": "uk_eu_annual",
}
REQUIRED = {
    "claim_id", "requirement_id", "official_requirement_id", "finding_description", "calculated_value",
    "unit", "evidence_tier", "formula", "dataset_source", "period", "filters", "aggregation_method",
    "n", "confidence_interval", "assumptions", "limitations", "script_and_function", "reproduce_command",
    "validation_status", "category", "country_codes", "supporting_outputs", "weighting_label",
}


def _country_tags(claim):
    key, value = claim["claim_id"], claim["calculated_value"]
    if key in {"F-08", "F-09", "F-10", "F-11", "F-14", "F-15"}:
        return ["GBR"]
    if key == "F-07":
        return sorted(value)
    if key == "PB-03":
        return [value["largest_country_increase"]["iso3"]]
    if key in {"PB-04", "PB-06"}:
        return sorted({row["iso3"] for row in value.values() if isinstance(row, dict) and "iso3" in row})
    return []


def validate_ledger(rows):
    seen = set()
    if not rows:
        raise ValueError("The ledger has no claims.")
    for row in rows:
        missing = REQUIRED - row.keys()
        if missing:
            raise ValueError(f"Incomplete claim fields: {sorted(missing)}")
        key = row["claim_id"]
        if key in seen:
            raise ValueError(f"Duplicate claim ID: {key}")
        seen.add(key)
        optional = {"official_requirement_id", "confidence_interval", "country_codes"}
        if any(row[field] is None or row[field] == "" or row[field] == [] for field in REQUIRED - optional):
            raise ValueError(f"Blank required claim field for {key}")
        if not isinstance(row["n"], int) or isinstance(row["n"], bool) or row["n"] <= 0:
            raise ValueError(f"Invalid sample size for {key}")
        if row["evidence_tier"] not in {MEASURED, MODEL, SCENARIO}:
            raise ValueError(f"Unknown evidence classification for {key}")
        official = row["requirement_id"] if row["requirement_id"].startswith("BR-") else None
        if row["official_requirement_id"] != official:
            raise ValueError(f"Official requirement mapping disagrees for {key}")
        if key in MODEL_CLAIMS and row["evidence_tier"] != MODEL:
            raise ValueError(f"Model evidence must be classified as a model estimate: {key}")
        if key in set(SUPPORT) - MODEL_CLAIMS or key == "F-01":
            if row["evidence_tier"] != MEASURED:
                raise ValueError(f"Direct evidence must be classified as measured: {key}")


def assemble_ledger(sources: EvidenceSources, reconciliation) -> list[dict]:
    categories = {key: label for label, ids in CATEGORY_CLAIMS.items() for key in ids}
    compare(len(categories), sum(map(len, CATEGORY_CLAIMS.values())), "Category coverage and uniqueness")
    claims = list(sources.provisional.values())
    compare(sorted(claim["claim_id"] for claim in claims), sorted(categories), "Claim coverage")
    independent = {*reconciliation["independently_recomputed_claims"], *reconciliation["independently_refitted_claims"]}
    ledger = []
    for claim in sorted(claims, key=lambda row: row["claim_id"]):
        key = claim["claim_id"]
        supporting = [f"phase1b/{sources.catalog['tables'][name]['file']}" for name in SUPPORT.get(key, ())]
        if key == "F-01":
            supporting = ["data_quality_report.json"]
        is_official = claim["requirement_id"].startswith("BR-")
        ledger.append({
            **claim,
            "official_requirement_id": claim["requirement_id"] if is_official else None,
            "category": categories[key],
            "country_codes": _country_tags(claim),
            "supporting_outputs": supporting,
            "reproduce_command": COMMAND,
            "validation_status": ("Verified by independent source recalculation" if key in independent
                                  else "Verified in regenerated Phase 1B evidence"),
        })
    validate_ledger(ledger)
    return ledger


def findings_pack(ledger):
    fields = ("claim_id", "category", "country_codes", "official_requirement_id", "finding_description",
              "calculated_value", "unit", "evidence_tier", "period", "aggregation_method", "weighting_label", "filters",
              "n", "confidence_interval", "limitations", "supporting_outputs", "validation_status")
    return [{**{key: row[key] for key in fields},
             "interpretation": EXECUTIVE_INTERPRETATION.get(row["claim_id"], row["finding_description"])}
            for row in ledger]


def executive_findings(pack):
    index = {row["claim_id"]: row for row in pack}
    ed = next(row for row in index["PB-09"]["calculated_value"]["timing"] if row["signal"] == "ED four-hour trough")
    stats = [
        ("Acute ICU occupancy", index["F-02"]["calculated_value"]["acute_pct"], "%", 1),
        ("Countries above their 2019 elective wait", index["F-05"]["calculated_value"]["above_2019_in_2024"], "countries", 0),
        ("ED trough after ICU peak", ed["quarters_from_icu_peak"], "quarters", 0),
        ("Vacancy and burnout association", index["F-13"]["calculated_value"]["Pearson"], "Pearson r", 2),
        ("Regions above both peer pressure benchmarks", index["PB-08"]["calculated_value"]["above_both"], "regions", 0),
    ]
    return [{**index[key], "headline": title, "value": value, "display_unit": unit, "display_decimals": digits}
            for key, (title, value, unit, digits) in zip(EXECUTIVE_IDS, stats, strict=True)]


def write_records(path: Path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: json.dumps(value, ensure_ascii=False, allow_nan=False)
                if isinstance(value, (list, dict)) or value is None and key == "confidence_interval" else value
                for key, value in row.items()
            })


def publish_evidence(output: Path, sources, ledger, pack, executive):
    for name, rows in (("claim_ledger", ledger), ("findings_pack", pack)):
        write_json(output / f"{name}.json", rows)
        write_records(output / f"{name}.csv", rows)
    write_json(output / "executive_findings.json", executive)

    folder = output / "dashboard_data"
    folder.mkdir(exist_ok=True)
    identities = [{key: row[key] for key in ("iso3", "country_name", "income_group", "who_region", "healthcare_model")}
                  for row in sorted(sources.phase1a.data.countries, key=lambda row: row["iso3"])]
    write_json(folder / "manifest.json", {
        "schema_version": 1, "synthetic_data_disclosure": FOOTER, "chart_caption": CHART_CAPTION,
        "executive_file": "executive_findings.json", "phase_definitions": PHASES,
        "authoritative_claim_source": {"file": "phase1b/provisional_findings.json",
                                       "sha256": sources.catalog["provisional_findings_sha256"]},
        "weighting_definitions": {
            EQUAL_COUNTRY: "Weight regions by population within each country, then give each country equal weight.",
            WITHIN_COUNTRY: "Weight regional records by population separately for each country.",
            EQUAL_REGION: "Give each eligible region observation equal weight at the stated observation grain.",
            GLOBAL_POPULATION: "Weight all regions together by population. No current headline uses this method.",
        },
        "evidence_hashes": {name: digest(output / name) for name in
                            ("claim_ledger.json", "findings_pack.json", "executive_findings.json")},
        "default_icu_surge_threshold_pct": SURGE_THRESHOLD,
        "countries": identities, "profile_tables": PROFILE_TABLES, "global_tables": GLOBAL_TABLES,
        "tables": {name: {**data, "file": f"phase1b/{data['file']}"}
                   for name, data in sources.catalog["tables"].items()},
    })
