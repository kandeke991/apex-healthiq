from html import escape
import json
from pathlib import Path

from .config import FOOTER, SYNTHETIC_EXPLANATION


EXECUTIVE_IDS = ("F-02", "F-03", "F-05", "F-08")
BOARD_RECOMMENDATION = (
    "Prioritize regional capacity reviews where emergency access and elective waits remain below or behind their own "
    "baseline. Confirm the staffing bottleneck with local operating data before committing capital, and pilot a "
    "controlled stock-transfer workflow with the procurement and clinical safety teams."
)
SECTIONS = [
    ("Acute care and recovery timing", "capacity.png", ("F-02", "F-03", "F-04", "F-31", "F-32"),
     [("Country ICU comparisons", "acute_icu_by_country"), ("Quarterly signals", "quarterly_signals"),
      ("Respiratory phases", "respiratory_phases"), ("ICU surge sensitivity", "icu_surge"),
      ("Peak timing", "signal_peak_timing")]),
    ("Elective waiting times", "elective_recovery.png", ("F-05", "F-06", "F-07"),
     [("Annual waits by country", "elective_wait_by_country"), ("Specified recovery trajectories", "elective_recovery_quarters")]),
    ("United Kingdom and EU peers", "uk_eu.png", ("F-08", "F-09", "F-10", "F-11", "F-14"),
     [("Annual UK and EU comparisons", "uk_eu_annual")]),
    ("Workforce pressure", "workforce.png", ("F-12", "F-13", "F-15"),
     [("Annual burnout and vacancies", "workforce_annual"), ("Correlation intervals", "vacancy_burnout_correlations"),
      ("High-income burnout comparison", "burnout_high_income"), ("Region-year scatter points", "vacancy_burnout_points")]),
    ("Long-running disease trends", "disease.png", ("F-16", "F-17", "F-18"),
     [("WHO-region series", "disease_by_who_region"), ("Cancer series", "cancer_by_income")]),
    ("Spending, staffing and bed-day pressure", None, ("F-28", "F-37", "F-29", "F-36", "F-33"),
     [("Controlled estimates and robustness checks", "controlled_estimates"), ("Bed-day pressure proxy", "bed_day_pressure_proxy"),
      ("Outlier flags", "outlier_flags")]),
    ("Capacity, recovery and resource-efficiency indices", None, ("F-27", "F-35"),
     [("Index scores by weight set", "index_scores"), ("Rank stability", "index_rank_stability")]),
    ("Forecast backtest", None, ("F-34",),
     [("Validation and test metrics", "forecast_metrics"), ("2024 forecasts and observed outcomes", "forecast_backtest")]),
    ("Supply, procurement and waste scenario", "resource_scenario.png", ("F-21", "F-22", "F-23"),
     [("Scenario results and quality guardrails", "resource_scenario")]),
]


def load_findings(path: Path) -> dict:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return {row["claim_id"]: row for row in rows}


def _statement(claim):
    return f"- **{claim['evidence_tier']} · {claim['claim_id']}** {claim['finding_description']}"


def _table_links(tables):
    return " · ".join(f"[{title}](tables/{file}.csv)" for title, file in tables)


def _method_table(findings, selected):
    rows = ["| Finding | Measure and aggregation | Period and filter | n |",
            "| --- | --- | --- | ---: |"]
    for claim_id in selected:
        f = findings[claim_id]
        rows.append(f"| {claim_id} | {f['formula']}. {f['aggregation_method']}. | {f['period']}. {f['filters']}. | {f['n']} |")
    return rows


def analytical_report(folder: Path) -> None:
    findings = load_findings(folder / "findings.json")
    methods = load_findings(folder / "claim_ledger.json")
    report = ["# APEX HealthIQ", "", "## Executive summary", "", SYNTHETIC_EXPLANATION, "",
              f"**Board recommendation** {BOARD_RECOMMENDATION}", ""]
    report.extend(_statement(findings[claim]) for claim in EXECUTIVE_IDS)
    for title, image, ids, tables in SECTIONS:
        report.extend(("", f"## {title}", ""))
        if image:
            report.extend((f"![{title}](figures/{image})", ""))
        report.extend(_statement(findings[claim]) for claim in ids)
        report.extend(("", _table_links(tables)))

        if ids == ("F-27", "F-35"):
            result = findings["F-27"]["calculated_value"]
            stability = result["rank_stability_minimum_rho"]
            report.extend(("", f"The minimum Spearman rank correlation across weight alternatives was **{stability:.2f}**. "
                           "Use the stability table to identify the index and peer group driving each change. "
                           "The three indices are project-developed measures."))
        if ids == ("F-34",):
            result = findings["F-34"]["calculated_value"]
            report.extend(("", f"On the {result['test']['n']:,} held-out forecasts, RMSE was "
                           f"{result['test']['rmse_weeks']:.2f} weeks and the nominal 90% empirical interval covered "
                           f"{result['empirical_90pct_interval_test_coverage']:.1%} of outcomes. The forecast used only "
                           "previously observed quarters and Q4 surveys from prior years."))
        if "F-18" in ids:
            report.extend(("", "Recorded incidence is influenced by detection and recording. The supplied crude cancer "
                           "and cardiovascular rates are affected by population age. Diabetes prevalence is age-adjusted."))
        if "F-23" in ids:
            mass = findings["F-23"]["calculated_value"]["gross_kg_per_pack_assumption"]
            report.extend(("", f"The discarded mass uses a hypothetical gross packaged weight of {mass:g} kg per pack. "
                           "Direct stock levels, waste, energy, water and emissions measurements were unavailable."))

    report.extend(("", "## Method notes", "",
                   "The phase baseline uses all nine pre-pandemic quarters. The 2019 comparisons use the 2019 annual mean. "
                   "A country wait summarizes regional medians using population weights. The dataset supplies no "
                   "national patient-level median, discharge counts, visit counts or ICU bed denominators.", "",
                   *_method_table(methods, EXECUTIVE_IDS), "",
                   "The full ledger records units, dataset sources, filters, periods, sample sizes, confidence intervals "
                   "where appropriate, and reproduction commands.", "",
                   "[Claim ledger CSV](claim_ledger.csv) · [Claim ledger JSON](claim_ledger.json) · "
                   "[Brief checklist](../docs/brief_checklist.csv) · [Assumptions and limitations](../docs/assumptions.md)", "",
                   "## Actions for the board", "",
                   "1. Review acute and elective recovery separately for systems that remain under strain. Ask operational "
                   "teams to verify staffed beds, service volumes and waiting lists before allocating additional capacity.",
                   "2. Review bed-day pressure alongside readmissions and case mix. A released bed-day that serves another "
                   "patient adds capacity. Quantifying energy, water or waste reductions requires actual measurements.",
                   "3. Pilot transfers with real expiry dates, stock consumption, transport cost and a donor reserve. "
                   "Record stockouts, clinically usable units, units discarded and their measured mass before and after the pilot. "
                   "Have clinical and procurement leads approve each transfer policy.",
                   "",
                   "The controlled models describe associations in this scenario. They do not establish causes or the impact of an intervention.",
                   "", FOOTER, ""))
    (folder / "analytical_report.md").write_text("\n".join(report), encoding="utf-8")


SLIDES = [
    ("Where should the next capacity investment go?", "Board recommendation", EXECUTIVE_IDS[:2], "capacity.png"),
    ("The elective backlog persisted", "Recovery", ("F-05", "F-08"), "elective_recovery.png"),
    ("Workforce pressure deserves a closer look", "Staffing and resource evidence", ("F-13", "F-28", "F-29"), "workforce.png"),
    ("A supply transfer can be tested", "Scenario projection", ("F-21", "F-22", "F-23"), "resource_scenario.png"),
    ("Start with a targeted operational review", "Decision", ("F-34", "F-36"), None),
]


def board_presentation(folder: Path) -> None:
    findings = load_findings(folder / "findings.json")
    slides = []
    for slide, (title, label, ids, image) in enumerate(SLIDES, start=1):
        bullets = "".join(f"<li>{escape(findings[key]['finding_description'])} "
                          f"<small>{escape(findings[key]['evidence_tier'])} · {key}</small></li>" for key in ids)
        extra = f"<p class='decision'>{escape(BOARD_RECOMMENDATION)}</p>" if slide == len(SLIDES) else ""
        graph = f"<img src='figures/{escape(image)}' alt='{escape(title)}'>" if image else ""
        slides.append(f"""
<section id="slide-{slide}">
  <div class="copy">
    <p class="label">{escape(label)}</p>
    <h2>{escape(title)}</h2>
    {extra}
    <ul>{bullets}</ul>
  </div>
  {graph}
  <footer>{escape(FOOTER)}</footer>
</section>""")
    navigation = "".join(f"<a href='#slide-{i}'>{escape(slide[1])}</a>" for i, slide in enumerate(SLIDES, start=1))
    html = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>APEX HealthIQ · Board briefing</title>
<style>
:root { color-scheme: dark; font-family: "Segoe UI", Arial, sans-serif; background: #0c1423; color: #f4f7ff; }
* { box-sizing: border-box; }
body { margin: 0; }
header { position: sticky; top: 0; z-index: 2; display: flex; gap: 1.2rem; align-items: baseline; padding: 1rem 5vw; background: #111d30; }
header strong { color: #ff9158; white-space: nowrap; }
nav { display: flex; flex-wrap: wrap; gap: .4rem 1rem; }
a { color: #d8e7ff; }
section { min-height: 88vh; scroll-margin-top: 6rem; max-width: 1320px; margin: 0 auto; padding: 4vw 5vw 1.5rem; display: grid; gap: 1.7rem; align-content: center; }
section + section { border-top: 1px solid #354259; }
.label { color: #ffab7d; font-weight: 700; margin: 0 0 .5rem; }
h2 { margin: 0; font-size: clamp(2rem, 4vw, 3.6rem); line-height: 1; letter-spacing: -.025em; }
li, .decision { font-size: clamp(1rem, 1.5vw, 1.3rem); line-height: 1.42; margin-bottom: .55rem; }
small, footer { color: #b8c8e0; }
img { display: block; width: min(100%, 990px); max-height: 48vh; object-fit: contain; object-position: left center; }
footer { font-size: .84rem; }
@media print { :root { color: #17233b; background: #fff; } header { position: static; background: white; } nav { display: none; } section { min-height: 0; break-after: page; } small, footer { color: #263c56; } }
</style></head><body>"""
    html += f"<header><strong>APEX HealthIQ</strong><nav aria-label='Slides'>{navigation}</nav></header>"
    html += "<main>" + "".join(slides) + "</main></body></html>\n"
    (folder / "board_briefing.html").write_text(html, encoding="utf-8")
