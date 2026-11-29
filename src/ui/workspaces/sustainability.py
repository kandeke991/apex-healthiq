import json

import pandas as pd
import plotly.express as px
import streamlit as st

from src import config
from src.capacity_scenario import GAP_OPTIONS
from src.environmental_scenario import FACTOR_SOURCE, EnvironmentalFactors, environmental_impact, environmental_record
from src.procurement import Delivery, Procurement, Transfer, procurement_record

from ..charts import SERIES, chart_block
from ..components import card_grid, compact_number, end_page, heading
from ..data import evidence, table
from .common import download, reference
from .intervention import SESSION_LEDGER, cohort_scenario, scenario_profiles


SUPPLY_SOURCE = "Source: Illustrative facility inventory, orders and demand entered in this planner"
PROJECTED_SOURCE = "Projected outcomes · Illustrative conversion factors and user-entered assumptions"
ORDER_NAMES = ("Purchase only", "Transfer plus purchase")


def default_records(capacity=None):
    plan = procurement_record(Procurement(), Transfer())
    return [plan] if capacity is None else [plan, environmental_record(capacity, 0., EnvironmentalFactors())]


def _record_controls(record, key):
    code = record["scenario_id"]
    if st.button("Save to Evidence Inspector", key=f"{key}_save"):
        st.session_state.setdefault(SESSION_LEDGER, {})[code] = record
        st.success(f"Saved {code} for this session.")
    st.download_button("Download scenario evidence", json.dumps(record, ensure_ascii=False, indent=2),
                       f"{code}.json", "application/json", key=f"{key}_{code}", on_click="ignore")


def _pressure(store):
    source = "resource_pressure_by_region"
    rows = table(store, source)
    year = int(rows["year"].max())
    latest = rows[rows["year"].eq(year)].copy()
    countries = ["All countries", *sorted(latest["country_name"].unique())]
    country = st.selectbox("Region comparison scope", countries, key="sustain_country")
    shown = latest if country == countries[0] else latest[latest["country_name"].eq(country)]
    shown = shown.assign(above_both=shown["stay_gap_days"].gt(0) & shown["readmission_gap_pp"].gt(0))
    surge_count, valid = shown[["surge_quarters", "valid_quarters"]].sum()
    card_grid([
        (len(shown), "Healthcare regions", str(year)),
        (f"{surge_count / valid:.1%}" if valid else "—", f"ICU quarters above {config.SURGE_THRESHOLD:g}%",
         f"{int(surge_count)} of {int(valid)} region-quarters"),
        (int(shown["stay_gap_days"].gt(0).sum()), "Regions with above-peer stays", "Peer country mean"),
        (int(shown["above_both"].sum()), "Regions above both benchmarks", "Stay length and readmission"),
    ])
    st.caption("ICU surges, stay gaps and readmissions indicate operational pressure. The challenge provides no direct waste measurements.")
    chart = px.scatter(shown, x="stay_gap_days", y="readmission_gap_pp", color="income_group",
                       hover_name="system_code", hover_data=["country_name", "surge_quarters", "valid_quarters"],
                       labels={"stay_gap_days": "Stay gap (days)", "readmission_gap_pp": "Readmission gap (percentage points)",
                               "income_group": "Income group"}, color_discrete_sequence=SERIES)
    chart.add_hline(y=0, line_dash="dot", line_color="#94A3B8")
    chart.add_vline(x=0, line_dash="dot", line_color="#94A3B8")
    chart_block(chart, store.table_metadata(source)["weighting_label"], "sustain_pressure", height=375)
    download(shown, "sustainability-regional-pressure")
    if store.has_models:
        frame, cutoffs = scenario_profiles(store)
        outcome = cohort_scenario(frame, cutoffs)["calculated_outcomes"]
        subset = [row for row in outcome["country_contributions"] if country == countries[0] or row["country"] == country]
        days = sum(row["bed_days_released"] for row in subset)
        card_grid([(compact_number(days), "Projected annual bed-days released",
                    "Contribution to the 25% closure cohort at 80% occupancy", days)], columns=2)
        st.caption("Capacity Recovery Engine uses a same-income peer median and a fixed 2024 cohort. Its projections are separate from the peer-mean comparison above.")
    reference(store, ("PB-08", "F-31") if country == countries[0] else (), (source,))


def _factor_inputs():
    defaults = EnvironmentalFactors()
    with st.container(border=True, key="panel_sustain_factors"):
        st.subheader("Environmental scenario assumptions")
        st.caption(FACTOR_SOURCE)
        first, second, third = st.columns(3)
        with first:
            kwh = st.number_input("Electricity (kWh per occupied bed-day)", min_value=0.,
                                  value=defaults.electricity_kwh_per_bed_day, key="env_power")
            power_fraction = st.slider("Marginal electricity (%)", 0, 100, 20, key="env_power_fraction")
        with second:
            water = st.number_input("Water (L per occupied bed-day)", min_value=0.,
                                    value=defaults.water_l_per_bed_day, key="env_water")
            water_fraction = st.slider("Marginal water (%)", 0, 100, 30, key="env_water_fraction")
        with third:
            waste = st.number_input("Clinical waste (kg per occupied bed-day)", min_value=0.,
                                    value=defaults.clinical_waste_kg_per_bed_day, key="env_waste")
            waste_fraction = st.slider("Marginal clinical waste (%)", 0, 100, 50, key="env_waste_fraction")
        factor = st.number_input("Electricity emissions factor (kg CO₂e/kWh)", min_value=0., step=.01,
                                 value=defaults.electricity_kg_co2e_per_kwh, key="env_grid")
        return EnvironmentalFactors(kwh, water, waste, factor, power_fraction / 100, water_fraction / 100, waste_fraction / 100)


def _environment(store):
    if not store.has_models:
        st.info("Publish the Phase 4 models to load the capacity cohort.")
        return
    rows, cutoffs = scenario_profiles(store)
    a, b = st.columns(2)
    with a:
        closure = st.selectbox("Capacity cohort gap closure", GAP_OPTIONS, format_func=lambda value: f"{value:.0%}", key="env_closure")
    with b:
        reuse = st.slider("Released bed-days reinvested (%)", 0, 100, 0, 5, key="env_reinvest",
                          help="0% holds volume fixed. 100% reuses all released capacity for additional patients.")
    capacity = cohort_scenario(rows, cutoffs, closure)
    factors = _factor_inputs()
    try:
        record = environmental_record(capacity, reuse / 100, factors)
    except ValueError as error:
        st.info(str(error))
        return
    outcome = record["calculated_outcomes"]
    st.subheader("Projected environmental outcomes")
    st.caption(f"{compact_number(outcome['unallocated_bed_days'])} released bed-days remain unallocated after reinvestment. "
               "Full benchmark attainment is an exploratory upper bound.")
    metrics = {
        "electricity_kwh": "Electricity savings", "water_l": "Water savings",
        "clinical_waste_kg": "Clinical waste reduction", "electricity_emissions_kg_co2e": "Electricity emissions reduction",
    }
    card_grid([(f"{compact_number(outcome[key])} {record['units'][key]}", label, "Conditional annual estimate",
                f"{outcome[key]} {record['units'][key]}") for key, label in metrics.items()])
    metric = st.selectbox("Resource sensitivity measure", list(metrics), format_func=metrics.__getitem__, key="env_metric")
    unit = record["units"][metric]
    comparison = pd.DataFrame([
        {"reinvestment": level, "impact": environmental_impact(outcome["released_bed_days"], level / 100, factors)[metric]}
        for level in sorted({0, 25, 50, 75, 100, reuse})
    ])
    figure = px.line(comparison, x="reinvestment", y="impact", markers=True, color_discrete_sequence=[SERIES[0]],
                     labels={"reinvestment": "Released bed-days reinvested (%)", "impact": f"{metrics[metric]} ({unit})"},
                     hover_data={"impact": ":,.3f"})
    figure.add_vline(x=reuse, line_dash="dot", line_color="#64748B")
    chart_block(figure, PROJECTED_SOURCE, "environment_tradeoff", height=265)
    with st.expander("Conversion formulas and boundaries"):
        for name, formula in record["formulas"].items():
            st.write(f"**{name.capitalize()}** · {formula}")
        st.write(record["limitations"])
    download(pd.DataFrame([{"scenario_id": record["scenario_id"], "metric": key, "value": value,
                            "unit": record["units"][key]} for key, value in outcome.items()]),
             "environmental-projections", "Download resource projections")
    _record_controls(record, "environment")


def _units(label, value, key, *, low=0, high=10_000_000):
    return st.number_input(label, min_value=low, max_value=high, value=value, step=1, key=key)


def _procurement_inputs():
    defaults, example = Procurement(), Transfer()
    with st.container(border=True, key="panel_supply_factors"):
        st.subheader("Procurement scenario assumptions")
        st.caption("Illustrative example · two hypothetical facilities · one packaged consumable. Day 0 is the start of the plan.")
        first, second, third = st.columns(3)
        with first:
            inventory = _units("Opening inventory (units)", defaults.inventory, "supply_inventory")
            demand = _units("Expected daily demand (units)", defaults.daily_demand, "supply_demand")
        with second:
            horizon = _units("Planning horizon (days)", defaults.horizon, "supply_horizon", low=1, high=365)
            lead = _units("Procurement lead time (days)", defaults.lead_time, "supply_lead", high=365)
        with third:
            safety = _units("Safety stock (units)", defaults.safety_stock, "supply_safety")
            cost = st.number_input("Unit procurement cost (USD)", min_value=0., value=defaults.unit_cost, key="supply_cost")
        purchase = _units("Proposed purchase for excess check (units)", defaults.planned_purchase, "supply_proposed")
        with st.expander("Existing orders and expiry"):
            orders = st.data_editor(pd.DataFrame([{"Day": 6, "Units": 10}]), num_rows="dynamic", hide_index=True,
                                    key="supply_deliveries", column_config={
                                        "Day": st.column_config.NumberColumn(min_value=0, max_value=365, step=1),
                                        "Units": st.column_config.NumberColumn(min_value=0, max_value=10_000_000, step=1),
                                    })
            a, b = st.columns(2)
            with a:
                expiring = _units("Receiver units with explicit expiry", defaults.expiring_stock, "supply_expiring")
            with b:
                expiry_day = _units("Receiver expiry day", defaults.expiry_day, "supply_expiry", high=365)
        with st.expander("Stock redistribution assumptions"):
            enabled = st.checkbox("Compare a donor transfer", value=True, key="supply_transfer")
            donor = None
            if enabled:
                columns = st.columns(3)
                specs = [
                    ("Donor opening inventory", "donor_inventory"), ("Donor expiring units", "donor_expiring"),
                    ("Donor daily demand", "donor_demand"), ("Donor safety reserve", "donor_reserve"),
                    ("Donor expiry day", "expiry_day"), ("Dispatch day", "dispatch_day"),
                    ("Transit time (days)", "transit_days"), ("Requested transfer (units)", "quantity"),
                    ("Transport capacity (units)", "transport_capacity"), ("Receiver storage capacity (units)", "receiver_storage_capacity"),
                ]
                values = {}
                for index, (label, key) in enumerate(specs):
                    with columns[index % 3]:
                        values[key] = _units(label, getattr(example, key), f"transfer_{key}")
                values["handling_cost"] = st.number_input("Transfer handling cost (USD)", min_value=0.,
                                                         value=example.handling_cost, key="transfer_cost")
                values["eligible"] = st.checkbox("Confirm lot eligibility", value=True, key="transfer_eligible")
                values["storage_compatible"] = st.checkbox("Confirm compatible storage", value=True, key="transfer_storage")
                values["transport_compatible"] = st.checkbox("Confirm compatible transport", value=True, key="transfer_transport")
                donor = Transfer(**values)
    orders = orders.dropna(how="all")
    if orders.isna().any().any() or any(float(value) % 1 for value in orders.to_numpy().flatten()):
        raise ValueError("Enter both a whole-number day and quantity for each existing order.")
    deliveries = tuple(Delivery(int(row.Day), int(row.Units)) for row in orders.itertuples(index=False))
    return Procurement(horizon, inventory, demand, lead, safety, cost, deliveries, expiring, expiry_day, purchase), donor


def _supply():
    try:
        plan, transfer = _procurement_inputs()
        record = procurement_record(plan, transfer)
    except ValueError as error:
        st.info(str(error))
        return
    result = record["calculated_outcomes"]
    base = result["Purchase only"]
    preferred = result.get("Transfer plus purchase", base)
    st.subheader("Projected supply and procurement outcomes")
    st.caption(SUPPLY_SOURCE)
    coverage = result["nominal_coverage_days"]
    quantity = preferred["recommended_order"]
    card_grid([
        (f"{coverage:.1f} days" if coverage is not None else "—", "Nominal inventory coverage", "Opening inventory ÷ daily demand"),
        (result["reorder_point"], "Reorder point (units)", "Lead-time demand plus safety stock"),
        (quantity if quantity is not None else "—", "New order (units)", "Preferred scenario within horizon"),
        (preferred["stockout_days"], "Receiver stockout days", f"{preferred['unmet_units']} units of unmet demand"),
    ])
    st.caption(result["transfer_decision"])
    if not result["adding_purchase_within_horizon"]:
        st.info("The lead time places a new order outside the planning horizon. Review near-term coverage before relying on procurement.")
    elif preferred["stockout_days"]:
        st.caption(f"The preferred projection still has {preferred['stockout_days']} stockout days. Review delivery timing and near-term coverage.")
    elif "Transfer plus purchase" in result:
        expiry = base["expired_units"] - preferred["expired_units"]
        st.caption(f"The selected transfer produces {expiry:,} fewer expired units when expiry falls, "
                   "with donor demand and reserve protected under the entered assumptions." if expiry > 0 else
                   "Review the supply and expiry results together before evaluating a transfer.")
    summary = pd.DataFrame([{"Approach": name, **{key: value for key, value in result[name].items() if not key.startswith("daily_")}}
                            for name in ORDER_NAMES if name in result])
    daily = pd.DataFrame([{"Approach": name, **row} for name in ORDER_NAMES if name in result
                          for row in result[name]["daily_receiver"]])
    metric = st.selectbox("Supply comparison measure", ["ending_inventory", "unmet_units", "expired_units"],
                          format_func={"ending_inventory": "Receiver closing inventory", "unmet_units": "Unmet daily demand",
                                       "expired_units": "Receiver units expired"}.__getitem__, key="supply_chart_measure")
    figure = px.line(daily, x="day", y=metric, color="Approach", markers=True, color_discrete_sequence=SERIES,
                     labels={"day": "Planning day", metric: "Units"})
    chart_block(figure, None, "supply_daily", height=320, source=SUPPLY_SOURCE)
    show = {"Approach": "Approach", "recommended_order": "New units", "existing_receipts": "Existing deliveries",
            "transferred_units": "Units moved", "stockout_days": "Stockout days", "unmet_units": "Unmet units",
            "expired_units": "Network expiry", "potential_excess": "Potential excess", "conditional_cost": "New cost (USD)"}
    st.dataframe(summary[list(show)].rename(columns=show), hide_index=True, width="stretch")
    stock_metrics = ["recommended_order", "transferred_units", "unmet_units", "expired_units"]
    display = summary.melt(id_vars="Approach", value_vars=stock_metrics, var_name="Measure", value_name="Units")
    display["Measure"] = display["Measure"].map(show)
    bars = px.bar(display, x="Measure", y="Units", color="Approach", barmode="group", color_discrete_sequence=SERIES)
    chart_block(bars, "Network expiry includes both facilities. Unmet units are for the receiver.", "supply_comparison",
                height=280, source=SUPPLY_SOURCE)
    with st.expander("Procurement formulas and safeguards"):
        for name, formula in record["formulas"].items():
            st.write(f"**{name.capitalize()}** · {formula}")
        st.write(record["limitations"])
    download(summary.assign(scenario_id=record["scenario_id"]), "procurement-plan", "Download procurement comparison")
    download(daily.assign(scenario_id=record["scenario_id"]), "procurement-daily", "Download receiver daily ledger")
    _record_controls(record, "procurement")


def _sdg(store):
    signals = store.get_claim("PB-08")["calculated_value"]
    workforce = store.get_claim("PB-07")["finding_description"]
    st.subheader("SDG 12 alignment")
    st.table(pd.DataFrame([
        ("12.2", "Efficient use of resources", "Measured scenario indicators + projections", "Use peer gaps and capacity estimates to identify where to investigate use of beds, electricity and water."),
        ("12.4", "Responsible waste management", "Scenario projection", "Screen dated stock and transfer eligibility and plan storage and handling checks."),
        ("12.5", "Waste prevention and reduction", "Scenario projection", "Compare modeled expiry and marginal clinical waste under alternative assumptions."),
        ("12.6", "Sustainable practices and reporting", "Evidence audit and model diagnostics", "Export observed indicators, model assumptions and projection records for documented review."),
    ], columns=["Target", "Focus", "Evidence", "How the prototype supports the target"]))
    st.caption("This is a feature-to-target mapping. Verified environmental savings require actual facility measurements.")
    st.markdown("[United Nations Goal 12 targets](https://sdgs.un.org/goals/goal12)")
    st.subheader("Priorities for investigation")
    items = [
        ("Capacity and quality", f"{signals['above_both']} regions exceeded both peer means in {signals['year']}.",
         "Audit case mix, discharge coordination and readmissions before setting length-of-stay targets."),
        ("Workforce pressure", workforce, "Review funded vacancies, skill mix and rota coverage before assuming released capacity can serve more patients."),
        ("Procurement and availability", "The example tracks lead-time shortages, expired lots and donor reserves.",
         "Verify dated inventory, demand and delivery reliability before setting reorder points or approving redistribution."),
        ("Environmental efficiency", "The model scales only the marginal share of unallocated bed-days.",
         "Measure occupancy-linked loads, separate fixed energy use and verify local grid and clinical waste factors before reporting savings."),
    ]
    for index, (area, evidence_line, action) in enumerate(items):
        with st.container(key=f"card_slot_sustain_recommendation_{index}"), st.expander(area):
            st.write(evidence_line)
            st.write(action)
    reference(store, ("PB-08", "PB-07", "P4-REI") if store.has_models else ("PB-08", "PB-07"),
              label="Measured indicators and model limitations")
    st.caption("Peer differences and forecast estimates guide review. They do not identify causal effects of an intervention.")


def render():
    store = evidence()
    heading("Sustainability and Procurement", "Review operational pressure and test resource and supply planning assumptions.",
            "Decision intelligence")
    pressure, environment, supply, sdg = st.tabs(["Resource pressure", "Environmental impact", "Procurement planner", "SDG 12"])
    with pressure:
        _pressure(store)
    with environment:
        _environment(store)
    with supply:
        _supply()
    with sdg:
        _sdg(store)
    end_page()
