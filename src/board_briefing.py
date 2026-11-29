"""Board recommendations and export built from the published evidence."""

import json

from . import config


BOARD_RECOMMENDATION = (
    "Start with a small discharge and elective-access pilot in a high-strain region. "
    "Review case mix, staffing and readmissions before setting a stay target. "
    "Track waits, ED performance and discharge quality alongside capacity before deciding whether to expand."
)

ACTIONS = (
    {
        "title": "Protect staffed capacity and address the elective backlog",
        "claim_ids": ("F-02", "F-05", "PB-09", "P4-CSI", "P4-HRI"),
        "action": ("Select a region for a discharge and elective-access review. Audit scheduled capacity, transfer delays, "
                   "case mix and community follow-up. Compare waits and four-hour ED performance alongside readmissions."),
        "limit": "The timing and recovery measures describe the synthetic panel. They do not establish the effects of an intervention.",
    },
    {
        "title": "Review workforce coverage before reinvesting capacity",
        "claim_ids": ("F-13", "F-28"),
        "action": ("Review funded vacancies, rota gaps and burnout alongside waits. Ask whether staffing and follow-up "
                   "services could support additional patients under a reinvestment scenario."),
        "limit": "The vacancy–burnout correlation and the adjusted vacancy–wait estimate are observational.",
    },
    {
        "title": "Validate resource and supply opportunities before scaling",
        "claim_ids": ("PB-08", "P4-REI", "PB-13"),
        "action": ("Audit discharge bottlenecks and dated stock at pilot sites. Check expiry, donor reserve and delivery "
                   "constraints before any stock transfer. Meter occupancy-linked resource use before reporting savings."),
        "limit": ("Peer gaps can reflect case mix. The REI model has weak fit in some groups. Supply and environmental "
                  "calculations use explicit assumptions and need site evidence to estimate effects."),
    },
)


def recommendations(store):
    available = {claim["claim_id"] for claim in store.findings()}
    return [{**action, "claims": [store.get_claim(key) for key in action["claim_ids"] if key in available]}
            for action in ACTIONS]


def evidence_report(rows):
    """Render a self-contained Markdown export of the requested verified records."""
    lines = ["# APEX HealthIQ evidence report", "", config.FOOTER, ""]
    for claim in rows:
        lines.extend([
            f"## {claim['claim_id']} · {claim['category']}", "", claim["finding_description"], "",
            f"- Evidence class · {claim['evidence_tier']}",
            f"- Period · {claim['period']}",
            f"- Measured units · {claim['unit']}",
            f"- Analysis size · {claim['n']}",
            f"- Calculated value · `{json.dumps(claim['calculated_value'], ensure_ascii=False)}`",
            f"- Published interval · `{json.dumps(claim['confidence_interval'], ensure_ascii=False)}`",
            f"- Source · {claim['dataset_source']}",
            f"- Analysis scope · {claim['filters']}",
            f"- Method and formula · {claim['formula']}",
            f"- Aggregation · {claim['aggregation_method']}",
            f"- Weighting · {claim['weighting_label']}",
            f"- Assumptions · {claim['assumptions']}",
            f"- Limitations · {claim['limitations']}",
            f"- Verification · {claim['validation_status']}",
            f"- Supporting outputs · {', '.join(claim['supporting_outputs'])}",
            f"- Reproduce · `{claim['reproduce_command']}`",
            "",
        ])
    return "\n".join(lines)


def executive_report(store, capacity=None, scenarios=()):
    lines = ["# APEX HealthIQ executive intelligence briefing", "", config.FOOTER, "",
             "## Board recommendation", "", BOARD_RECOMMENDATION, "", "## Five verified discoveries", ""]
    for claim in store.executive():
        lines.extend([f"- **{claim['headline']}** · {claim['finding_description']} "
                      f"({claim['claim_id']} · {claim['period']} · {claim['weighting_label']})"])
    lines.extend(["", "## What to investigate", ""])
    for action in recommendations(store):
        ids = ", ".join(claim["claim_id"] for claim in action["claims"])
        lines.extend([f"### {action['title']}", "", action["action"], "", action["limit"], "", f"Evidence · {ids}", ""])
    if capacity:
        result = capacity["calculated_outcomes"]
        fraction = capacity["assumptions"]["gap_closure"]
        lines.extend([
            "## Scenario projections", "",
            f"- Capacity · {fraction:.0%} gap closure across {result['regions']} regions projects "
            f"{result['bed_days_released']:,.0f} annual bed-days released at fixed volume ({capacity['scenario_id']}). "
            "Use it to scope the pilot and test assumptions about discharge, staffing and demand.",
        ])
        for record in scenarios:
            outcome = record["calculated_outcomes"]
            if "Purchase only" in outcome and "Transfer plus purchase" in outcome:
                old, new = outcome["Purchase only"], outcome["Transfer plus purchase"]
                lines.append(f"- Supply · The illustrated transfer changes receiver stockout days from {old['stockout_days']} "
                             f"to {new['stockout_days']} and network expiry from {old['expired_units']} to {new['expired_units']} units "
                             f"({record['scenario_id']}). Verify lot eligibility and donor reserve.")
            elif "electricity_kwh" in outcome:
                lines.append(f"- Environment · Fixed-volume electricity reduction is {outcome['electricity_kwh']:,.0f} kWh "
                             f"under illustrative factors ({record['scenario_id']}). Validate local intensities, grid factors "
                             "and fixed loads before reporting savings.")
        lines.extend(["", "These are synthetic planning projections. Realized environmental and procurement outcomes require site data.", ""])
    lines.extend(["## Reproduction", "",
                  "Run `python -m src.run_phase1`, `python -m src.run_phase4`, and `python -m src.run_phase7` "
                  "against the documented source snapshot. Evidence Inspector includes the complete calculation records.", ""])
    return "\n".join(lines)
