from collections import Counter
from pathlib import Path

from .config import BRAND_NAME, FOOTER, PROCESSED, RAW, SYNTHETIC_EXPLANATION
from .evidence import MEASURED, MODEL, SCENARIO
from .evidence_store import EvidenceStore
from .phase1b_export import write_json
from .phase1b_relationships import SEASONAL_LIMIT
from .phase1c_audit import audit, brief_report, write_checklist
from .phase1c_evidence import assemble_ledger, executive_findings, findings_pack, publish_evidence
from .phase1c_sources import load_sources
from .reconciliation import compare, reconcile


def _findings_summary(executive, ledger, target):
    by_id = {row["claim_id"]: row for row in ledger}
    lines = [f"# {BRAND_NAME} verified findings summary", "", SYNTHETIC_EXPLANATION, "",
             "## Five executive findings", ""]
    for item in executive:
        value = f"{item['value']:,.{item['display_decimals']}f}"
        unit = "%" if item["display_unit"] == "%" else f" {item['display_unit']}"
        lines.extend((f"### {item['headline']}", "",
                      f"**{value}{unit}** · {item['claim_id']} · {item['evidence_tier']}", "",
                      item["finding_description"], "", item["interpretation"], "",
                      f"**Period** {item['period']}. **Weighting** {item['weighting_label']}. "
                      f"**Aggregation** {item['aggregation_method']}. "
                      f"**Limitations** {item['limitations']}", ""))
    lines.extend(("## Null findings", "",
                  by_id["PB-13"]["finding_description"],
                  by_id["F-29"]["finding_description"], "",
                  SEASONAL_LIMIT, "",
                  "The adjusted bed-availability association with readmissions and doctor-availability association with burnout "
                  "were inconclusive. The diagnostic table includes effect estimates, intervals, and adjusted p values.", "",
                  "[Findings Pack](../outputs/findings_pack.json) · [Claim ledger](../outputs/claim_ledger.csv) · "
                  "[Null diagnostics](../outputs/phase1b/tables/null_diagnostics.csv) · [Methodology](methodology.md)", "", FOOTER, ""))
    target.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def _reconciliation_report(output, result, totals):
    independent = ", ".join(result["independently_recomputed_claims"])
    lines = [f"# {BRAND_NAME} statistical reconciliation", "",
             f"**Status** {result['status']}", "",
             f"- Compared {result['raw_performance_rows_compared']:,} quarterly performance rows and "
             f"{result['raw_workforce_rows_compared']:,} annual surveys with the preserved CSVs.",
             f"- Independently rebuilt {result['region_years_compared']:,} region-years, "
             f"{result['country_years_compared']:,} country-years, and {result['country_quarters_compared']:,} country-quarters.",
             f"- Independently recomputed all {len(result['independently_recomputed_claims'])} measured claims ({independent}). "
             "Reproduced the correlation intervals with a separate region-block bootstrap.",
             f"- Independently refitted the tables behind all {len(result['independently_refitted_claims'])} model claims. "
             "Compared coefficients, clustered standard errors, intervals, p values, sample sizes, diagnostics and lag periods.",
             "- Verified the numeric fields and original units in the processed tables. The executive values retain full precision "
             "and use the published decimal settings for display.",
             "", "## Resolved discrepancies", "",
             "- The app previously read superseded demonstration outputs. Active views and the evidence bundle now use the verified "
             "Phase 1B publication. The historic outputs are archived separately.",
             "- The UK-only elective comparison F-08 previously inherited the pooled equal-country label. It is now identified as "
             "a population-weighted within-country series.",
             "- Elective recovery and ICU occupancy recovery are tracked separately. Post-pandemic quarter effects are "
             "consistent with continuing recovery in a dataset with no designed seasonality.",
             "- The data dictionary names the performance file health_performance.csv. The pipeline uses the supplied "
             "fact_health_performance.csv and retains that source name in the ledger.",
             "- The independent comparisons agreed within tolerance "
             "(1e−11 for descriptive values; 1e−7 relative and 1e−8 absolute for refitted models). "
             "Case mix, service volumes and direct sustainability measurements remain unavailable.",
             "", "## Evidence classification", "",
             f"- {totals[MEASURED]} directly calculated synthetic-data findings.",
             f"- {totals[MODEL]} estimates from statistical models.",
             f"- {totals[SCENARIO]} hypothetical scenario projections in the current pack.",
             "", FOOTER, ""]
    (output / "reconciliation_report.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")


def run(output: Path, processed: Path = PROCESSED, *, docs_stage: Path) -> dict:
    sources = load_sources(output, processed)
    reconciliation = reconcile(RAW, processed, sources)
    ledger = assemble_ledger(sources, reconciliation)
    pack = findings_pack(ledger)
    executive = executive_findings(pack)
    publish_evidence(output, sources, ledger, pack, executive)

    # Exercise the public data contract before recording verified output status.
    store = EvidenceStore(output)
    compare(store.executive(), executive, "Dashboard executive evidence")
    for country in (row["iso3"] for row in sources.phase1a.data.countries):
        profile = store.country_profile(country)
        if any(frame.empty for frame in profile["tables"].values()):
            raise ValueError(f"Incomplete dashboard country profile: {country}")
    if any(frame.empty for frame in store.global_comparisons().values()):
        raise ValueError("A global dashboard table is empty.")
    compare(len({row["claim_id"] for row in pack}), len(ledger), "Pack and ledger claim count")

    fields, rows = audit(output / "phase1b" / "brief_checklist.csv", output, ledger)
    write_checklist(output / "phase1c_brief_checklist.csv", fields, rows)
    write_checklist(docs_stage / "brief_checklist.csv", fields, rows)
    status = brief_report(rows, output / "brief_compliance_report.md")
    _findings_summary(executive, ledger, docs_stage / "findings_summary.md")

    counts = Counter(row["evidence_tier"] for row in ledger)
    classification_counts = {key: counts[key] for key in (MEASURED, MODEL, SCENARIO)}
    _reconciliation_report(output, reconciliation, classification_counts)
    result = {"claims": len(ledger), "findings": len(pack), "executive": len(executive),
              "classification_counts": classification_counts, "brief_status": status}
    write_json(output / "phase1c_validation.json", {**result, "reconciliation": reconciliation})
    return result
