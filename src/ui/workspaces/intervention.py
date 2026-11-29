import json

import pandas as pd
import plotly.express as px
import streamlit as st

from src.capacity_scenario import (
    DEFAULT_GAP_CLOSURE, DEFAULT_OCCUPANCY, GAP_OPTIONS, FORMULAS, LIMITATIONS, LOS, PEER_METHOD, PRIORITIES, PRIORITY_METHOD,
    READMISSION, SELECTION_METHOD, CapacityAssumptions, capacity_inputs, default_record, profiles,
    recommendations, regional_record, sensitivity, target_stay,
)

from ..charts import chart_block
from ..components import card_grid, compact_number, end_page, heading
from ..data import evidence, model_table
from .common import download, panel, reference

SESSION_LEDGER = "phase5_scenario_ledger"
REGION_KEY = "phase5_region"
MATRIX_KEY = "phase5_matrix"
COLORS = dict(zip(PRIORITIES, ("#C34F00", "#235AC8", "#087F72", "#64748B"), strict=True))
PROJECTED = "Theoretical projection using verified region data and explicit occupancy assumptions"


@st.cache_data(show_spinner=False)
def _profiles(annual, country, csi):
    return profiles(annual, country, csi)


def scenario_profiles(store):
    return _profiles(panel(store, "annual_workforce_performance"), panel(store, "country_benchmark"),
                     model_table(store, "csi_scores"))


@st.cache_data(show_spinner=False)
def cohort_scenario(rows, cutoffs, closure=DEFAULT_GAP_CLOSURE):
    return default_record(rows, cutoffs, closure)


def _gap_closure(label, key, *, allow_custom_stay=False):
    custom = "Custom percentage"
    options = (*GAP_OPTIONS, 0., custom)
    if allow_custom_stay:
        options += (None,)

    def format_option(value):
        if value is None:
            return "Custom stay"
        return custom if value == custom else f"{value:.0%}"

    choice = st.selectbox(label, options, format_func=format_option, key=key)
    if choice == custom:
        percentage = st.slider(f"{label} (%)", 0, 100, int(DEFAULT_GAP_CLOSURE * 100), key=f"{key}_percent")
        return percentage / 100
    return choice


def _overview(rows, cutoffs):
    with st.container(border=True, key="panel_phase5_overview"):
        st.subheader("Capacity opportunity overview")
        closure = _gap_closure("Cohort gap closure", "cohort_gap_closure")
        record = cohort_scenario(rows, cutoffs, closure)
        result = record["calculated_outcomes"]
        st.caption(f"Projected outcome · {record['data_year']} inputs · {DEFAULT_OCCUPANCY:.0%} assumed general bed occupancy. "
                   "Full benchmark attainment is an exploratory upper bound.")
        card_grid([
            (f"{result['regions']:,}", "Regions in the default scenario", "Upper quartile of positive stay gaps"),
            (compact_number(result["bed_days_released"]), "Annual bed-days released", "Existing patient volumes held constant",
             result["bed_days_released"]),
            (compact_number(result["bed_capacity_equivalent"]), "Bed capacity equivalent", f"At {DEFAULT_OCCUPANCY:.0%} assumed occupancy",
             result["bed_capacity_equivalent"]),
            (compact_number(result["reinvestment_admissions"]), "Potential added admissions", "Separate full-reinvestment scenario",
             result["reinvestment_admissions"]),
        ])
        st.caption(f"{result['quality_flags']} selected regions also have above-peer readmission rates. "
                   "Review case mix, discharge readiness and support services before assessing avoidable delays.")
        with st.expander("Default cohort and calculation"):
            st.write(PEER_METHOD)
            st.write(SELECTION_METHOD)
            if result["bed_day_improvement_pct"] is not None:
                st.write(f"Gap cutoff {cutoffs['stay_gap_days']:.2f} days. Estimated occupied-bed equivalent "
                         f"{result['occupied_bed_equivalent']:,.0f}. Bed-days released account for "
                         f"{result['bed_day_improvement_pct']:.1f}% of baseline occupied bed-days in the selected cohort.")
            selected = pd.DataFrame(record["dataset_inputs"]["regions"])
            st.dataframe(selected, hide_index=True, width="stretch")
            download(selected, "phase5-default", "Download default cohort")
        country = pd.DataFrame(result["country_contributions"])
        total = result["bed_days_released"]
        if total > 0 and not country.empty:
            country = country.sort_values("bed_days_released", ascending=False)
            country["share_pct"] = 100 * country["bed_days_released"] / total
            largest = country.iloc[0]
            if largest.share_pct > 50:
                st.info(f"**{largest.country} accounts for {largest.share_pct:.1f}%** of the projected annual bed-days "
                        "released in this synthetic cohort.")
            with st.expander("Country contributions"):
                figure = px.bar(country.sort_values("bed_days_released"), x="bed_days_released", y="country", orientation="h",
                                labels={"bed_days_released": "Annual bed-days released", "country": "Country"},
                                hover_data={"bed_days_released": ":,.3f", "share_pct": ":.2f", "regions": True},
                                color_discrete_sequence=["#FF6B00"])
                chart_block(figure, PROJECTED, "cohort_countries")
                download(country, "capacity-country-contributions", "Download country contributions")
        else:
            st.caption("This scenario releases zero bed-days. Percentage contributions are undefined.")


def _matrix(rows, cutoffs):
    st.subheader("Intervention Priority Matrix")
    st.caption(f"Select a point to open its regional profile. The matrix uses {DEFAULT_GAP_CLOSURE:.0%} gap closure.")
    options = ["All regions", *sorted(rows["country_name"].unique())]
    country = st.selectbox("Matrix country", options, key="phase5_matrix_country")
    shown = rows if country == options[0] else rows[rows["country_name"].eq(country)]
    systems = shown.set_index("system_code")["system_id"].to_dict()

    def choose_region():
        points = st.session_state.get(MATRIX_KEY, {}).get("selection", {}).get("points", [])
        values = points[-1].get("customdata") if points else None
        if isinstance(values, list) and values and values[0] in systems:
            st.session_state[REGION_KEY] = systems[values[0]]

    figure = px.scatter(shown, x="bed_day_improvement_pct", y="csi", color="priority", hover_name="system_name",
                        custom_data=["system_code"], hover_data={"bed_days_released": ":,.0f", "stay_gap_days": ":.2f"},
                        color_discrete_map=COLORS, category_orders={"priority": list(PRIORITIES)},
                        labels={"bed_day_improvement_pct": "Potential occupied bed-days released (%)",
                                "csi": "Capacity Strain Index (0–100)", "priority": "Review classification",
                                "bed_days_released": "Released bed-days", "stay_gap_days": "Stay gap (days)"})
    for axis, name in (("x", "bed_day_improvement_pct"), ("y", "csi")):
        if cutoffs[name] is not None:
            figure.add_shape(type="line", **{f"{axis}0": cutoffs[name], f"{axis}1": cutoffs[name],
                                            f"{'y' if axis == 'x' else 'x'}0": 0,
                                            f"{'y' if axis == 'x' else 'x'}1": 1,
                                            f"{'y' if axis == 'x' else 'x'}ref": "paper"},
                             line={"dash": "dot", "color": "#94A3B8"})
    figure.update_layout(clickmode="event+select")
    chart_block(figure, PROJECTED, MATRIX_KEY, height=405, on_select=choose_region)

    with st.expander("Priority definitions"):
        st.write(PRIORITY_METHOD)
        st.write("Priority Review combines high strain and high potential. Investigate covers high strain with lower "
                 "potential. Optimize covers lower strain with high potential. Monitor covers lower strain and lower potential.")
        if cutoffs["bed_day_improvement_pct"] is not None:
            st.caption(f"High strain starts at {cutoffs['csi']:.1f} CSI points. High potential starts at "
                       f"{cutoffs['bed_day_improvement_pct']:.1f}% of baseline occupied bed-days.")
    fields = {"opportunity_rank": "Rank", "country_name": "Country", "system_name": "Region", "csi": "CSI",
              "stay_gap_days": "Stay gap (days)", READMISSION: "Readmission rate (%)",
              "readmission_gap_pp": "Readmission gap (pp)", "quality_flag": "Joint quality flag",
              "bed_days_released": "Projected bed-days", "priority": "Review class", "areas_for_review": "Areas for review"}
    with st.expander("Ranked intervention review"):
        st.caption("Regions are ranked by potential annual bed-days released. Readmission gaps compare with the same-income peer median.")
        st.dataframe(shown[list(fields)].rename(columns=fields), hide_index=True, width="stretch")
        download(shown, "phase5-matrix", "Download intervention review")


def _region(rows):
    labels = dict(zip(rows["system_id"], rows["system_name"], strict=True))
    options = list(labels)
    if REGION_KEY not in st.session_state:
        default = rows[rows["default_selected"] & rows["priority"].eq(PRIORITIES[0])]
        st.session_state[REGION_KEY] = int(default["system_id"].iat[0] if not default.empty else options[0])
    system = st.selectbox("Healthcare region", options, format_func=labels.__getitem__, key=REGION_KEY)
    return next(row for row in rows.itertuples(index=False) if row.system_id == system)


def _profile(row):
    st.subheader("Regional intelligence profile")
    st.caption(f"{row.country_name} · {row.income_group} · {row.year} · {row.priority}")
    card_grid([
        (f"{row.csi:.1f}/100", "Capacity strain", "Primary regional CSI"),
        (compact_number(row.population_thousands * 1000), "Regional population",
         f"{row.estimated_beds:,.0f} estimated hospital beds", f"{row.population_thousands * 1000:,.0f}"),
        (f"{row.stay_gap_days:+.2f} days", "Average stay gap", f"{row.peer_countries} other countries in peer group"),
        (f"{row.readmission_gap_pp:+.2f} pp", "Readmission gap", f"{row.readmission_30d_pct:.1f}% of discharges"),
    ])
    if row.quality_flag:
        st.info("Average stays and readmissions both exceed their peer medians. Review quality and case mix together before evaluating operational changes.")
    values = [
        ("Hospital beds per 1,000", row.beds_per_1000), ("Average inpatient stay, days", row.avg_length_of_stay_days),
        ("Same-income peer-median stay, days", row.peer_avg_length_of_stay_days),
        ("Doctors per 1,000", row.doctors_per_1000), ("Nurses and midwives per 1,000", row.nurses_per_1000),
        ("Vacancy, %", row.vacancy_rate_pct), ("Burnout, index points", row.burnout_index),
        ("Doctors trained abroad, %", row.international_recruit_pct),
    ]
    with st.expander("Observed inputs and workforce"):
        st.dataframe(pd.DataFrame(values, columns=["Measure", "Value"]), hide_index=True, width="stretch")
    st.subheader("Recommended areas for investigation")
    for index, action in enumerate(recommendations(row)):
        with st.container(key=f"card_slot_recommendation_{index}"), st.expander(action["area"]):
            st.write(action["trigger"])
            st.write(action["investigate"])
            st.caption("Peer signals prompt investigation. Case mix, staffing and local demand can shape the observed differences.")
    st.caption("Use these comparisons for strategic planning. Preserve medically necessary stays and appropriate discharge criteria.")


def _configuration(row):
    revision_key = f"phase5_{row.system_id}_revision"
    revision = st.session_state.get(revision_key, 0)

    def reset():
        st.session_state[revision_key] = revision + 1

    keys = [f"phase5_{row.system_id}_{revision}_{field}"
            for field in ("occ", "beds", "preset", "improve_cost", "expand_cost")]
    a, b, c = st.columns(3)
    with a:
        occupancy = st.number_input("Assumed general bed occupancy (%)", 0., 100., DEFAULT_OCCUPANCY * 100, 1., key=keys[0])
    with b:
        extra = st.number_input("Added beds for expansion", min_value=0, value=0, step=10, key=keys[1])
    with c:
        preset = _gap_closure("Peer gap closure", keys[2], allow_custom_stay=True)
    target = (target_stay(row.avg_length_of_stay_days, max(0, row.stay_gap_days), preset)
              if preset is not None else
              st.number_input("Target average stay (days)", .01, float(row.avg_length_of_stay_days),
                              float(row.default_target_stay), .01, format="%.3f", key=f"{keys[2]}_stay"))
    if target is not None:
        st.caption(f"Target average stay: {target:.3f} days. Full benchmark attainment is an exploratory upper bound.")
    with st.expander("Optional intervention costs"):
        improvement = st.number_input("Peer improvement cost (USD)", min_value=0., value=None, step=1000., key=keys[3])
        expansion = st.number_input("Expansion cost (USD)", min_value=0., value=None, step=1000., key=keys[4])
        st.caption("Enter total hypothetical costs on the same time basis. Occupancy and throughput calculations are independent of costs.")
    st.button("Reset scenario", key="phase5_reset", on_click=reset, icon=":material/restart_alt:")
    if occupancy is None or extra is None or target is None:
        return None
    return CapacityAssumptions(target, occupancy / 100, extra, improvement, expansion)


def _scenario(row):
    st.subheader("Policy scenario")
    st.caption(f"{row.system_name} · 365-day comparison · Each approach uses the same assumed general occupancy.")
    assumed = _configuration(row)
    if assumed is None:
        st.info("Enter general bed occupancy, added beds, and a target stay to calculate the scenario.")
        return
    record = regional_record(row, assumed)
    result = record["calculated_outcomes"]
    peer, redeploy = result["Peer improvement"], result["Improvement + reinvestment"]
    st.subheader("Projected outcomes")
    improvement = peer["bed_day_improvement_pct"]
    equivalent = peer["bed_capacity_equivalent"]
    card_grid([
        (compact_number(peer["bed_days_released"]), "Bed-days released", "Current volume held constant", peer["bed_days_released"]),
        (compact_number(peer["occupied_bed_equivalent"]), "Occupied-bed equivalent", "Released bed-days ÷ 365",
         peer["occupied_bed_equivalent"]),
        (compact_number(equivalent) if equivalent is not None else "—", "Bed capacity equivalent", "At assumed occupancy", equivalent),
        (compact_number(redeploy["additional_admissions"]), "Potential added admissions",
         f"{improvement:.1f}% of baseline bed-days released" if improvement is not None else "No occupied baseline bed-days",
         redeploy["additional_admissions"]),
    ])
    scenarios = pd.DataFrame.from_dict(result, orient="index").rename_axis("Approach").reset_index()
    measure = st.selectbox("Compare approaches by", ("annual_admissions", "occupied_bed_days", "estimated_beds"),
                           format_func={"annual_admissions": "Theoretical annual admissions",
                                        "occupied_bed_days": "Occupied bed-days", "estimated_beds": "Estimated beds"}.__getitem__)
    fig = px.bar(scenarios, x="Approach", y=measure, color="Approach",
                 color_discrete_sequence=["#64748B", "#235AC8", "#FF6B00", "#087F72"],
                 labels={"annual_admissions": "Theoretical annual admissions",
                         "occupied_bed_days": "Occupied bed-days", "estimated_beds": "Estimated beds"})
    fig.update_layout(showlegend=False)
    chart_block(fig, PROJECTED, "phase5_comparison", height=360)
    with st.expander("Detailed scenario comparison"):
        st.dataframe(scenarios, hide_index=True, width="stretch")
        st.caption("Peer improvement releases bed-days at fixed volume. Reinvestment uses those same bed-days for added admissions. "
                   "Expansion adds beds at the current stay length.")
    with st.expander("Sensitivity to occupancy and target stay"):
        trials = pd.DataFrame(sensitivity(capacity_inputs(row), assumed))
        fig = px.line(trials, x="occupancy_pct", y="bed_days_released", color="stay_case", markers=True,
                      labels={"occupancy_pct": "Assumed general occupancy (%)", "bed_days_released": "Released bed-days",
                              "stay_case": "Target stay"})
        chart_block(fig, PROJECTED, "phase5_sensitivity")
        st.dataframe(trials, hide_index=True, width="stretch")
    with st.expander("Formulas and limitations"):
        st.write(LIMITATIONS)
        for name, formula in FORMULAS.items():
            st.markdown(f"**{name.replace('_', ' ').capitalize()}** · {formula}")
    download(scenarios.assign(scenario_id=record["scenario_id"], data_year=row.year,
                              assumed_general_occupancy=assumed.occupancy, region=row.system_code),
             "phase5-comparison", "Download scenario comparison")
    if st.button("Save calculation to Evidence Inspector", key="phase5_save"):
        st.session_state.setdefault(SESSION_LEDGER, {})[record["scenario_id"]] = record
        st.success(f"Saved {record['scenario_id']} for this session.")
    st.download_button("Download complete scenario record", json.dumps(record, indent=2, ensure_ascii=False),
                       f"{record['scenario_id']}.json", "application/json",
                       key=f"scenario_export_{record['scenario_id']}", on_click="ignore")


def render():
    store = evidence()
    heading("Capacity Recovery Engine", "Compare theoretical capacity gains and identify regions for operational review.",
            "Decision intelligence")
    if not store.has_models:
        st.info("Publish the Phase 4 regional CSI to open the engine.")
        end_page()
        return
    rows, cutoffs = scenario_profiles(store)
    _overview(rows, cutoffs)
    with st.container(border=True, key="panel_phase5_priority"):
        _matrix(rows, cutoffs)
    row = _region(rows)
    with st.container(border=True, key="panel_phase5_profile"):
        _profile(row)
        reference(store, ("P4-CSI", "PB-08"), label="Related published findings and methods")
    with st.container(border=True, key="panel_phase5_policy"):
        _scenario(row)
    end_page()
