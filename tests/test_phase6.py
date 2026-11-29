from dataclasses import replace

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.capacity_scenario import default_record, profiles
from src.config import FOOTER, PROCESSED
from src.environmental_scenario import EnvironmentalFactors, environmental_impact, environmental_record
from src.evidence_store import EvidenceStore
from src.procurement import Delivery, Procurement, Transfer, plan_procurement, procurement_record


@pytest.fixture(scope="module")
def cohort():
    store = EvidenceStore()
    return profiles(pd.read_parquet(PROCESSED / "annual_workforce_performance.parquet"),
                    pd.read_parquet(PROCESSED / "country_benchmark.parquet"), store.model_table("csi_scores"))


def test_capacity_closure_scaling_and_country_reconciliation(cohort):
    rows, cutoffs = cohort
    baseline = default_record(rows, cutoffs)
    selected = rows[rows["default_selected"]]
    expected = sum(r.population_thousands * r.beds_per_1000 * .80 * 365 / r.avg_length_of_stay_days *
                   r.stay_gap_days * .25 for r in selected.itertuples())
    assert baseline["assumptions"]["gap_closure"] == .25
    assert baseline["calculated_outcomes"]["bed_days_released"] == pytest.approx(expected)
    assert sum(x["bed_days_released"] for x in baseline["calculated_outcomes"]["country_contributions"]) == pytest.approx(expected)
    for closure in (0, .37, .50, .75, 1):
        assert default_record(rows, cutoffs, closure)["calculated_outcomes"]["bed_days_released"] == pytest.approx(expected * closure / .25)
    assert {x["system_code"] for x in baseline["dataset_inputs"]["regions"]} == set(selected["system_code"])


def test_environment_units_and_reinvestment():
    factors = EnvironmentalFactors(20, 250, 2, .5, .25, .40, .50)
    outcomes = environmental_impact(100, .2, factors)
    assert outcomes == {
        "released_bed_days": 100, "reinvested_bed_days": 20, "unallocated_bed_days": 80,
        "electricity_kwh": 400, "water_l": 8000, "clinical_waste_kg": 80, "electricity_emissions_kg_co2e": 200,
    }
    baseline = environmental_impact(100, 0, factors)
    full = environmental_impact(100, 1, factors)
    partial = environmental_impact(100, .5, factors)
    for key in ("electricity_kwh", "water_l", "clinical_waste_kg", "electricity_emissions_kg_co2e"):
        assert full[key] == 0
        assert partial[key] == baseline[key] / 2
    assert environmental_impact(0, 0, factors)["water_l"] == 0
    assert environmental_impact(100, 0, replace(factors, electricity_marginal_fraction=0))["electricity_emissions_kg_co2e"] == 0


@pytest.mark.parametrize("released,reinvestment,params", [
    (-1, 0, {}), (1, 1.01, {}), (1, -.1, {}), (1, 0, {"electricity_marginal_fraction": 1.01}),
    (1, 0, {"water_l_per_bed_day": None}), (1, 0, {"electricity_kg_co2e_per_kwh": float("nan")}),
])
def test_invalid_environment_inputs(released, reinvestment, params):
    with pytest.raises(ValueError):
        environmental_impact(released, reinvestment, replace(EnvironmentalFactors(), **params))


def test_default_procurement_and_balance():
    result = plan_procurement()
    assert result["nominal_coverage_days"] == 2
    assert result["reorder_point"] == 50
    assert result["shortage_without_new_order"] == 70
    base, moved = (result[key] for key in ("Purchase only", "Transfer plus purchase"))
    assert (base["recommended_order"], base["stockout_days"], base["expired_units"], base["conditional_cost"]) == (60, 2, 60, 195.)
    assert (moved["recommended_order"], moved["stockout_days"], moved["expired_units"], moved["conditional_cost"]) == (30, 0, 10, 117.5)
    assert moved["transferred_units"] == 50 and moved["donor_ending_inventory"] >= 25
    assert base["potential_excess"] == 40 and moved["potential_excess"] == 70
    for outcome in (base, moved):
        assert 145 + 20 + 10 + outcome["recommended_order"] == (
            outcome["fulfilled_units"] + outcome["expired_units"] + outcome["ending_inventory"]
        )


@pytest.mark.parametrize("override, message", [
    ({"eligible": False}, "Eligibility"), ({"transport_compatible": False}, "compatibility"),
    ({"storage_compatible": False}, "compatibility"), ({"transit_days": 7}, "precede expiry"),
    ({"transport_capacity": 49}, "transport capacity"), ({"receiver_storage_capacity": 30}, "storage capacity"),
    ({"donor_reserve": 36}, "reserve"), ({"donor_expiring": 49}, "remaining at dispatch"),
    ({"quantity": 50, "expiry_day": 3, "donor_reserve": 0}, "cannot use all"),
])
def test_transfer_guardrails(override, message):
    result = plan_procurement(transfer=replace(Transfer(), **override))
    assert "Transfer plus purchase" not in result
    assert message in result["transfer_decision"]


def test_orders_and_expiry_follow_day_timing():
    before = Procurement(horizon=4, inventory=6, expiring_stock=3, expiry_day=0, daily_demand=2,
                         lead_time=1, deliveries=(Delivery(2, 2), Delivery(6, 100)), safety_stock=2)
    result = plan_procurement(before, None)["Purchase only"]
    assert result["existing_receipts"] == 2 and result["receiver_expired_units"] == 3
    assert result["recommended_order"] == 5 and result["receiver_ending_inventory"] == 2
    late = plan_procurement(replace(before, lead_time=4), None)
    assert late["Purchase only"]["recommended_order"] is None
    assert late["Purchase only"]["unmet_units"] == 3


def test_zero_procurement_and_invalid_quantities():
    zero = plan_procurement(Procurement(inventory=0, daily_demand=0, deliveries=(), safety_stock=0), None)
    assert zero["nominal_coverage_days"] is None
    assert zero["Purchase only"]["recommended_order"] == 0
    for case in ({"horizon": 0}, {"inventory": 3, "expiring_stock": 4}, {"inventory": -1},
                 {"daily_demand": 1.5}, {"unit_cost": float("inf")}, {"deliveries": (Delivery(1, -3),)}):
        with pytest.raises(ValueError):
            plan_procurement(replace(Procurement(), **case), None)


def test_scenario_ledger_fingerprints_and_units(cohort):
    capacity = default_record(*cohort)
    store = EvidenceStore()
    environmental = environmental_record(capacity, .4, EnvironmentalFactors())
    procurement = procurement_record(Procurement(), Transfer())
    assert environmental["dataset_inputs"]["capacity_scenario_id"] == capacity["scenario_id"]
    assert environmental["units"]["electricity_emissions_kg_co2e"] == "kg CO₂e"
    assert procurement["data_year"] is None
    for value in (environmental, procurement):
        key = value["scenario_id"]
        assert key.startswith("P6-")
        assert store.scenario_calculation(key, {key: value}) == value
        assert value["evidence_tier"] == "Scenario projection"
        assert not any(row["claim_id"] == key for row in store.findings())
        with pytest.raises(ValueError, match="fingerprint"):
            store.scenario_calculation(key, {key: {**value, "units": {}}})


def test_workspace_and_evidence_render():
    source = "from src.ui.workspaces.sustainability import render\nrender()"
    view = AppTest.from_string(source, default_timeout=65).run()
    assert not view.exception
    assert view.title[0].value == "Sustainability and Procurement"
    assert len(view.get("plotly_chart")) == 4
    assert FOOTER in [item.value for item in view.caption]
    view.slider(key="env_reinvest").set_value(100).run()
    assert not view.exception
    assert any("0 unallocated" in item.value or "0 released bed-days" in item.value for item in view.caption)
    view.button(key="environment_save").click().run()
    saved = view.session_state["phase5_scenario_ledger"]
    assert next(iter(saved.values()))["calculated_outcomes"]["electricity_kwh"] == 0
    inspector = AppTest.from_string("from src.ui.governance import inspector\ninspector()", default_timeout=60).run()
    assert not inspector.exception
    assert any("Illustrative medical supply plan" in option for w in inspector.selectbox for option in w.options)


def test_capacity_workspace_custom_closure_and_zero_contributions():
    source = "from src.ui.workspaces.intervention import render\nrender()"
    view = AppTest.from_string(source, default_timeout=65).run()
    assert not view.exception
    control = view.selectbox(key="cohort_gap_closure")
    assert control.value == .25
    assert any("accounts for 69.1%" in item.value for item in view.info)
    control.set_value("Custom percentage").run()
    view.slider(key="cohort_gap_closure_percent").set_value(37).run()
    assert not view.exception and any("Country contributions" == item.label for item in view.expander)
    view.slider(key="cohort_gap_closure_percent").set_value(0).run()
    assert not view.exception
    assert any("Percentage contributions are undefined" in item.value for item in view.caption)
