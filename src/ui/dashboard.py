import streamlit as st

from src import config
from src.board_briefing import BOARD_RECOMMENDATION, executive_report, recommendations

from .charts import choose_countries, elective_recovery, performance_trend, phase_comparison, workforce_trend
from .components import card_grid, claim_link, compact_number, end_page, heading, published_stat
from .data import evidence, executive
from .workspaces.common import reference, reset_button
from .workspaces.intervention import cohort_scenario, scenario_profiles
from .workspaces.sustainability import default_records


def _intelligence(store):
    strain = store.get_claim("P4-CSI")["calculated_value"]
    recovery = store.get_claim("P4-HRI")["calculated_value"]
    resource = store.get_claim("P4-REI")["calculated_value"]
    st.subheader("Intelligence models · 2024")
    card_grid([
        (f"{strain['score']:.1f}/100", "Highest country CSI", strain["leader"]),
        (f"{recovery['hri_pct']:.1f}%", "Highest share of disruption reversed", recovery["leader"]),
        (f"{resource['peer_groups_below_mean_baseline_mae']} of {resource['peer_groups']}",
         "REI peer models with lower MAE", "Compared with training peer means"),
    ], columns=3)
    reference(store, ("P4-CSI", "P4-HRI", "P4-REI"), label="Intelligence evidence and methodology")


def _board_briefing(store, claims):
    capacity = None
    coverage = store.get_claim("F-01")["calculated_value"]
    with st.container(key="executive_period_strip"):
        st.markdown(
            '<div class="apex-period-strip">'
            f'<div><span>Study period</span><strong>{config.STUDY_START[:4]}–{config.STUDY_END[:4]}</strong></div>'
            f'<div><span>Coverage</span><strong>{coverage["country.csv"]} countries</strong></div>'
            f'<div><span>Health regions</span><strong>{coverage["health_system.csv"]}</strong></div>'
            f'<div><span>Observed quarters</span><strong>{coverage["date.csv"]}</strong></div>'
            '</div>',
            unsafe_allow_html=True,
        )
    steps = (
        ("01", "Identify", "Capacity strain"),
        ("02", "Compare", "Pandemic recovery"),
        ("03", "Explain", "Workforce and spending"),
        ("04", "Forecast", "Future access"),
        ("05", "Act", "Recovery scenarios"),
    )
    with st.container(key="executive_decision_path"):
        st.markdown(
            '<div class="apex-decision-path">'
            + "".join(
                f'<div><span>{number}</span><strong>{title}</strong><small>{description}</small></div>'
                for number, title, description in steps
            )
            + "</div>",
            unsafe_allow_html=True,
        )
    with st.container(key="card_slot_board"), st.container(border=True, key="panel_board_briefing"):
        st.subheader("Board recommendation")
        st.write(BOARD_RECOMMENDATION)
        with st.expander("Investigation priorities and supporting evidence"):
            for action in recommendations(store):
                st.markdown(f"**{action['title']}**")
                st.write(action["action"])
                st.caption(action["limit"])
                st.markdown(" · ".join(claim_link(claim["claim_id"]) for claim in action["claims"]))
        if store.has_models:
            capacity = cohort_scenario(*scenario_profiles(store))
        st.download_button("Download executive briefing", executive_report(store, capacity, default_records(capacity)),
                           "APEX-HealthIQ-executive-briefing.md", "text/markdown", on_click="ignore",
                           icon=":material/download:")
    st.subheader("Five verified discoveries")
    card_grid([
        (
            published_stat(claim),
            claim["headline"],
            f'{claim["evidence_tier"]} · {claim["period"]}',
            f"{claim['claim_id']} · {claim['value']} {claim['display_unit']}",
        )
        for claim in claims
    ], columns=5)
    if capacity:
        outcome = capacity["calculated_outcomes"]
        st.subheader("Capacity and sustainability scenario")
        share = capacity["assumptions"]["gap_closure"]
        released = outcome["bed_days_released"]
        card_grid([(compact_number(released), "Projected annual bed-days released",
                    f"Scenario projection · {share:.0%} peer gap closure · {outcome['regions']} regions · fixed volume", released)], columns=2)
        st.caption("Review staffing, readmissions, inventory and metered resource use before applying these projections at a facility.")
        st.markdown("[Explore the Capacity Recovery Engine](./capacity-recovery-engine) · "
                    "[Explore sustainability and procurement](./sustainability-and-procurement)")


def render():
    store = evidence()
    claims = executive(store)
    heading("Executive Dashboard",
            f"Compare healthcare capacity, access and staffing from {config.STUDY_START[:4]} to {config.STUDY_END[:4]}.",
            "Overview")
    st.subheader("Choose your starting point")
    roles = (
        ("Health Authority", "Compare national trends, pandemic recovery and resource allocation.", "public", "./global-intelligence"),
        ("Hospital Administrator", "Review capacity strain, workforce pressure and regional interventions.", "monitor_heart", "./capacity-and-recovery"),
        ("Evidence Analyst", "Inspect claim calculations, assumptions, confidence and methodology.", "fact_check", "./evidence-inspector"),
    )
    for column, (title, description, icon, target) in zip(st.columns(3), roles):
        with column, st.container(key=f"card_slot_role_{icon}"), st.container(border=True, key=f"panel_role_{icon}"):
            st.markdown(f":material/{icon}: **{title}**")
            st.caption(description)
            st.markdown(
                f'<a class="apex-inline-link" href="{target}" target="_self" '
                'rel="noopener">Open workspace <span aria-hidden="true">→</span></a>',
                unsafe_allow_html=True,
            )
    _board_briefing(store, claims)
    if store.has_models:
        _intelligence(store)

    st.subheader("Historical performance")
    selection = choose_countries(store, "executive_filter_countries")
    reset_button("executive")
    st.caption("Country selection applies to the four charts. Executive discoveries and pilot scenarios retain their published scope.")
    main, phases = st.columns([1.62, 1], gap="medium")
    with main, st.container(border=True, key="panel_exec_quarterly"):
        st.subheader("Quarterly performance")
        performance_trend(store, selection, "executive_filter_performance")
    with phases, st.container(border=True, key="panel_exec_phases"):
        st.subheader("Pandemic phase comparison")
        phase_comparison(store, selection, "executive_filter_phases")

    recovery, workforce = st.columns(2, gap="medium")
    with recovery, st.container(border=True, key="panel_exec_recovery"):
        st.subheader("Elective waiting-time recovery")
        st.caption("The published comparison uses 2019, 2021 and 2024.")
        elective_recovery(store, selection, "executive_elective")
    with workforce, st.container(border=True, key="panel_exec_workforce"):
        st.subheader("Workforce pressure")
        workforce_trend(store, selection, "executive_filter_workforce")

    st.subheader("Executive findings")
    for claim in claims:
        with st.expander(claim["headline"]):
            st.markdown(claim["finding_description"])
            st.write(claim["interpretation"])
            st.caption(f"{claim['claim_id']} · {claim['period']} · {claim['weighting_label']}")
            st.write(claim["limitations"])
            st.markdown(claim_link(claim["claim_id"]))
    end_page()
