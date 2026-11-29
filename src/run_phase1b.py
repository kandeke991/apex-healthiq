import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from .analysis import descriptive
from .config import BRAND_NAME, DOCS, FOOTER, OUTPUT, PHASE1B_OUTPUT, PROCESSED, RAW, SYNTHETIC_EXPLANATION
from .evidence import Study
from .phase1b_descriptive import acute_recovery, elective_recovery, peak_timing, resource_pressure, spending_and_staffing
from .phase1b_export import provisional_findings, publish_analysis, table_catalog
from .phase1b_inputs import load_phase1a
from .phase1b_quality import quality_review
from .phase1b_relationships import SEASONAL_LIMIT, associations, lagged_associations, null_diagnostics


HEADLINES = ("F-02", "PB-03", "PB-09", "F-05", "PB-04", "F-08", "PB-05", "F-13", "PB-12", "PB-08")
ANALYTICAL_REQUIREMENTS = {
    "BR-02": (("F-02", "PB-03"), ("acute_phase_comparison", "icu_occupancy_recovery")),
    "BR-03": (("F-03", "PB-09"), ("quarterly_signals", "signal_peak_timing")),
    "BR-04": (("F-04",), ("respiratory_phases", "quarterly_signals")),
    "BR-05": (("F-05", "PB-04"), ("elective_wait_by_country", "elective_recovery_rank")),
    "BR-06": (("F-06",), ("elective_wait_by_country",)),
    "BR-07": (("F-07",), ("elective_recovery_quarters",)),
    "BR-08": (("F-08",), ("uk_eu_annual",)),
    "BR-09": (("F-09",), ("uk_eu_annual",)),
    "BR-10": (("F-10", "PB-06"), ("uk_eu_annual", "spending_by_country")),
    "BR-11": (("F-11",), ("uk_eu_annual",)),
    "BR-12": (("F-12", "PB-07"), ("staffing_annual_trends",)),
    "BR-13": (("F-13",), ("vacancy_burnout_points", "vacancy_burnout_correlations")),
    "BR-14": (("F-14",), ("uk_eu_annual",)),
    "BR-15": (("F-15",), ("burnout_high_income",)),
    "BR-16": (("F-16",), ("disease_by_who_region",)),
    "BR-17": (("F-17",), ("disease_by_who_region",)),
    "BR-18": (("F-18",), ("cancer_by_income",)),
    "BR-20": (("F-02", "F-03", "PB-04"), ("quarterly_signals", "elective_recovery_rank")),
    "BR-24": (HEADLINES, ()),
    "BR-26": (("F-02", "PB-09"), ("quarterly_signals", "signal_peak_timing")),
    "BR-27": (("PB-03", "PB-04", "PB-08", "F-36"), ("icu_occupancy_recovery", "resource_pressure_by_region")),
    "BR-28": (("F-28", "F-37", "PB-10", "PB-11"), ("controlled_estimates", "disease_operational_associations")),
    "BR-29": (("F-29", "PB-13"), ("null_diagnostics", "null_category_contrasts")),
}
CHART_REQUIREMENTS = {
    "BR-13": ("figures/workforce.png",),
    "BR-20": ("figures/capacity.png", "figures/elective_gap.png", "figures/surge_sensitivity.png"),
    "BR-26": ("catalog.json", "figures/capacity.png"),
}
PENDING = {
    "BR-19": "The competition executive summary and board recommendation belong to the final report.",
    "BR-21": "The source has no inventory or stockout records. Supply scenario work is deferred.",
    "BR-22": "Observed procurement and waste records are unavailable. Scenario work is deferred.",
    "BR-23": "Observed energy, water, waste and emissions records are unavailable. Environmental scenario work is deferred.",
    "BR-25": "Board-facing intervention recommendations belong to the final report.",
}


def analyze(processed=PROCESSED, quality=OUTPUT) -> Study:
    inputs = load_phase1a(Path(processed), Path(quality))
    study = Study()
    descriptive(inputs.data, study, country_benchmark=inputs.country_year, include_outlier_review=False)
    for analysis in (acute_recovery, elective_recovery, peak_timing):
        analysis(study)
    for analysis in (quality_review, spending_and_staffing, resource_pressure,
                     associations, lagged_associations, null_diagnostics):
        analysis(inputs, study)
    return study


def _checklist_rows(checklist, findings, catalog, folder):
    with checklist.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        fields = list(reader.fieldnames)
    new_fields = ["phase1b_status", "phase1b_finding_ids", "phase1b_output", "phase1b_functions", "phase1b_note"]
    fields += [name for name in new_fields if name not in fields]
    prefix = "outputs/phase1b/"
    for row in rows:
        row.update(dict.fromkeys(new_fields, ""))
        requirement = row["requirement_id"]
        if requirement in ANALYTICAL_REQUIREMENTS:
            ids, tables = ANALYTICAL_REQUIREMENTS[requirement]
            locations = [catalog[name]["file"] for name in tables]
            locations.extend(CHART_REQUIREMENTS.get(requirement, ()))
            locations.append("provisional_findings.json")
            if not all((folder / name).is_file() for name in locations):
                raise ValueError(f"Missing published evidence for {requirement}")
            functions = sorted({findings[key]["script_and_function"] for key in ids})
            row["phase1b_status"] = "Partial" if requirement == "BR-27" else "Complete"
            row["phase1b_finding_ids"] = " | ".join(ids)
            row["phase1b_output"] = " | ".join(prefix + name for name in locations)
            row["phase1b_functions"] = " | ".join(functions)
            if requirement == "BR-27":
                row["phase1b_note"] = "Observed capacity and peer resource pressure are analyzed. Custom indices are deferred."
        elif row.get("phase1a_status") == "Complete":
            row["phase1b_status"] = "Verified in Phase 1A"
            row["phase1b_output"] = row["phase1a_evidence"]
        else:
            row["phase1b_status"] = "Pending"
            row["phase1b_note"] = PENDING.get(requirement, "Deferred in the Phase 1B scope.")
    return fields, rows


def _write_checklist(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _write_report(folder, study, findings):
    report = [f"# {BRAND_NAME} Phase 1B statistical review", "", SYNTHETIC_EXPLANATION,
              "", "## Ten verified discoveries", ""]
    for number, key in enumerate(HEADLINES, start=1):
        row = findings[key]
        report.append(f"{number}. **{key} · {row['evidence_tier']}** {row['finding_description']}")
    report.extend(["", "![ICU and ED across quarters](figures/capacity.png)", "",
                   "![Timing relative to ICU peak](figures/peak_timing.png)", "",
                   "![Remaining wait gaps](figures/elective_gap.png)", "",
                   "## Recovery and timing details", ""])
    status = findings["PB-04"]["calculated_value"]["status_counts"]
    labels = ("Full recovery", "Near recovery", "Partial recovery", "No recovery")
    counts = ", ".join(f"{label} ({status.get(label, 0)})" for label in labels)
    report.append(f"Elective recovery by country is {counts}. Full recovery requires a 2024 mean at or below 2019. "
                  f"The equal-country 2024 mean was {findings['F-05']['calculated_value']['2024_weeks']:.1f} weeks.")
    report.extend(["", "ICU occupancy recovery describes that indicator only. The quarter offsets compare observed "
                   "ICU and ED extrema and Q4 survey peaks. Neither the chronology nor the lagged associations identifies a causal effect."])
    report.append("")
    for key in ("F-03", "F-04", "F-06", "PB-07", "PB-10", "PB-11"):
        report.append(f"- **{key}** {findings[key]['finding_description']}")
    report.extend(["", "[Four-phase comparisons](tables/acute_phase_comparison.csv) · "
                   "[ICU sensitivity](tables/icu_surge_sensitivity.csv) · [Recovery rankings](tables/elective_recovery_rank.csv) · "
                   "[Separate quarterly and annual lag models](tables/lagged_operational_associations.csv)", "",
                   "## Spending, staffing and recorded disease", "",
                   findings["PB-06"]["finding_description"], "", findings["F-12"]["finding_description"], "",
                   "![United Kingdom and EU comparisons](figures/uk_eu.png)", "",
                   "![Vacancy and burnout by region-year](figures/workforce.png)", "",
                   "![Recorded disease trends](figures/disease.png)", "",
                   "[Country spending](tables/spending_by_country.csv) · [Income-group and financing-model comparisons](tables/spending_peer_groups.csv) · "
                   "[Staffing trends](tables/staffing_annual_trends.csv) · [Disease and operational associations](tables/disease_operational_associations.csv)", "",
                   "## Null findings and sensitivity", ""])
    data = findings["PB-13"]["calculated_value"]
    report.extend([findings["PB-13"]["finding_description"], ""])
    report.extend([SEASONAL_LIMIT, ""])
    for label, key in (("Beds versus readmissions", "beds_readmissions"), ("Doctors versus burnout", "doctors_burnout")):
        row = data[key]
        report.append(f"- **{label}** {row['coefficient']:+.3f} {row['outcome_unit']} per {row['predictor_unit']} "
                      f"(95% CI {row['ci_low']:+.3f} to {row['ci_high']:+.3f}; Holm p={row['p_holm']:.3g}; "
                      f"n={row['n']:,}; {row['diagnosis'].lower()}).")
    report.append(f"- {findings['F-29']['finding_description']}")
    report.extend(["", "[All diagnostic tests](tables/null_diagnostics.csv) · "
                   "[Category contrast estimates](tables/null_category_contrasts.csv) · "
                   "[Controlled relationships and income-group sensitivity](tables/controlled_estimates.csv)", "",
                   "## Phase 1A data review", "",
                   findings["PB-01"]["finding_description"], "", findings["PB-02"]["finding_description"], "",
                   "Flagging used 1.5 interquartile ranges within each income-group and observation-period comparison. "
                   "The Phase 1B counts use valid metric values as their denominator. Phase labels for annual staff flags "
                   "use the survey's Q4 observation date.", "",
                   "![Metrics with the most flags](figures/outlier_metrics.png)", "",
                   "[Outlier counts and denominators by metric, country, income group and phase](tables/outlier_summary.csv) · "
                   "[Forecast feature eligibility by year](tables/feature_eligibility.csv)", "",
                   "## Methods and limits", "",
                   "- Equal-country averages give every country one vote after population-weighting its regions. "
                   "Models and region-quarter surge counts give each eligible region observation equal weight. "
                   "A global population-weighted mean pools regions and weights all of them by population. "
                   "The executive findings use their published labels rather than global population weighting.",
                   "- Annual workforce samples are Q4 observations joined once to annual performance. "
                   "Quarterly operational lag models and annual workforce lag models use different time scales.",
                   "- Regression intervals are pointwise. Main fits use region-clustered errors with country and time controls. "
                   "A country-clustered check and income strata test sensitivity. Lag and diagnostic p values use Holm adjustment.",
                   "- Recorded disease depends on access, diagnosis, and reporting. Cardiovascular prevalence and cancer incidence "
                   "are crude measures affected by age. The source diabetes indicator is age-adjusted.",
                   "- Elective waits aggregate reported regional medians. Spending is nominal annualized USD. Health financing labels are simplified. "
                   "Case mix and visit counts are unavailable.",
                   "- Peer resource gaps use other countries in the same income group and year. Beds, occupancy, length of stay and readmissions "
                   "characterize pressure. Procurement, inventory, waste and environmental outcomes have no direct measurements in the source.",
                   "",
                   f"The [provisional findings](provisional_findings.json) preserve methods, sample sizes and limitations. "
                   f"The [output catalog](catalog.json) documents {len(study.tables)} tables and the figures.",
                   "", FOOTER, ""])
    (folder / "statistical_review.md").write_text("\n".join(report), encoding="utf-8", newline="\n")


def run(output=PHASE1B_OUTPUT, processed=PROCESSED, quality=OUTPUT, *, checklist_path=DOCS / "brief_checklist.csv"):
    output, processed, quality = (Path(path).resolve() for path in (output, processed, quality))
    if output in (OUTPUT, quality) or any(output == path or path in output.parents for path in (RAW, PROCESSED, processed, DOCS)):
        raise ValueError("Choose a dedicated Phase 1B output directory outside the source, processed and docs directories.")
    study = analyze(processed, quality)
    findings = provisional_findings(study)
    catalog = table_catalog(study.tables)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".phase1b-", dir=output.parent) as directory:
        stage = Path(directory)
        publish_analysis(stage, study, findings, catalog)
        _write_report(stage, study, findings)
        fields, checklist = _checklist_rows(Path(checklist_path), findings, catalog, stage)
        _write_checklist(stage / "brief_checklist.csv", fields, checklist)
        for path in sorted(stage.rglob("*")):
            if path.is_file():
                target = output / path.relative_to(stage)
                target.parent.mkdir(parents=True, exist_ok=True)
                path.replace(target)
        if (output, processed, quality) == (PHASE1B_OUTPUT, PROCESSED, OUTPUT):
            with TemporaryDirectory(prefix=".phase1b-", dir=DOCS) as docs_stage:
                latest = Path(docs_stage) / "brief_checklist.csv"
                _write_checklist(latest, fields, checklist)
                latest.replace(DOCS / latest.name)
    return {"findings": len(findings), "tables": len(catalog),
            "checklist": {state: sum(row["phase1b_status"] == state for row in checklist)
                          for state in ("Complete", "Partial", "Pending", "Verified in Phase 1A")}}


def main():
    parser = argparse.ArgumentParser(description="Run the APEX HealthIQ Phase 1B statistical analysis.")
    parser.add_argument("--output", type=Path, default=PHASE1B_OUTPUT)
    args = parser.parse_args()
    summary = run(args.output)
    print(f"Phase 1B published {summary['findings']} provisional findings and {summary['tables']} analysis tables.")
    print(f"Brief checklist: {summary['checklist']}")
    print(f"Report: {args.output.resolve() / 'statistical_review.md'}")


if __name__ == "__main__":
    main()
