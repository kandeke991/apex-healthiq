from dataclasses import replace
from statistics import median

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.capacity_scenario import (
    DEFAULT_GAP_CLOSURE, DEFAULT_OCCUPANCY, LOS, READMISSION, CapacityAssumptions, CapacityInputs, classify, compare_capacity,
    default_record, profiles, regional_record, sensitivity,
)
from src.config import CHART_CAPTION, FOOTER, PROCESSED
from src.evidence import SCENARIO
from src.evidence_store import EvidenceStore


@pytest.fixture(scope="module")
def case():
    store = EvidenceStore()
    annual = pd.read_parquet(PROCESSED / "annual_workforce_performance.parquet")
    countries = pd.read_parquet(PROCESSED / "country_benchmark.parquet")
    rows, cutoffs = profiles(annual, countries, store.model_table("csi_scores"))
    return store, rows, cutoffs, annual, countries


def test_capacity_and_independent_approach_accounting():
    source = CapacityInputs(100, 4, 8)
    assumption = CapacityAssumptions(6, .75, 100, 20000, 50000)
    rows = compare_capacity(source, assumption)
    baseline, fixed, reuse, expansion = rows.values()
    assert baseline["estimated_beds"] == 400
    assert baseline["annual_admissions"] == 13687.5
    assert fixed["bed_days_released"] == 27375
    assert fixed["occupied_bed_equivalent"] == 75
    assert fixed["bed_capacity_equivalent"] == 100
    assert fixed["bed_day_improvement_pct"] == 25
    assert fixed["annual_admissions"] == baseline["annual_admissions"]
    assert fixed["occupied_bed_days"] + fixed["unallocated_bed_days"] == baseline["occupied_bed_days"]
    assert reuse["additional_admissions"] == 4562.5
    assert reuse["unallocated_bed_days"] == 0
    assert reuse["occupied_bed_days"] == baseline["occupied_bed_days"]
    assert reuse["annual_admissions"] * 6 == baseline["occupied_bed_days"]
    assert expansion["annual_admissions"] == 17109.375
    assert expansion["bed_days_released"] == 0
    assert expansion["assumed_cost_usd"] == 50000 and fixed["assumed_cost_usd"] == 20000


def test_zero_and_unchanged_capacity():
    source = CapacityInputs(10, 0, 3)
    rows = compare_capacity(source, CapacityAssumptions(3, 0, 20))
    assert all(outcome["annual_admissions"] == 0 and outcome["occupied_bed_days"] == 0 for outcome in rows.values())
    assert all(outcome["throughput_change_pct"] is None and outcome["bed_capacity_equivalent"] is None
               for outcome in rows.values())
    empty = compare_capacity(source, CapacityAssumptions(3, .5, 20))
    assert empty["Infrastructure expansion"]["annual_admissions"] > 0
    assert empty["Infrastructure expansion"]["throughput_change_pct"] is None
    normal = compare_capacity(replace(source, beds_per_1000=3), CapacityAssumptions(3))
    assert normal["Peer improvement"]["bed_day_improvement_pct"] == 0


@pytest.mark.parametrize("patch", [
    {"occupancy": 1.01}, {"occupancy": float("nan")}, {"target_stay": 0}, {"target_stay": 9},
    {"additional_beds": 1.5}, {"additional_beds": -1}, {"improvement_cost": -1}, {"expansion_cost": float("inf")},
    {"occupancy": "0.8"}, {"occupancy": True},
])
def test_invalid_assumptions(patch):
    with pytest.raises(ValueError):
        compare_capacity(CapacityInputs(100, 4, 8), replace(CapacityAssumptions(6), **patch))


def test_peer_country_medians_and_quartile_independently_reproduce(case):
    _, rows, cutoffs, annual, country = case
    assert rows["year"].nunique() == 1 and rows["year"].iat[0] == annual["year"].max()
    national = country[country["year"] == annual["year"].max()]
    sample = rows[rows["iso3"].eq("GBR")].iloc[0]
    peers = national[(national["income_group"] == sample.income_group) & national["iso3"].ne("GBR")]
    assert sample[f"peer_{LOS}"] == pytest.approx(median(peers[LOS]))
    assert sample[f"peer_{READMISSION}"] == pytest.approx(median(peers[READMISSION]))
    assert sample.stay_gap_days == pytest.approx(sample[LOS] - median(peers[LOS]))
    positive = sorted(x for x in rows["stay_gap_days"] if x > 0)
    pos = (len(positive) - 1) * .75
    index = int(pos)
    gap = positive[index] + (pos - index) * (positive[index + 1] - positive[index])
    assert cutoffs["stay_gap_days"] == pytest.approx(gap)
    selected = rows[rows["default_selected"]]
    assert set(selected["system_id"]) == {r.system_id for r in rows.itertuples() if r.stay_gap_days >= gap}
    results = default_record(rows, cutoffs)["calculated_outcomes"]
    recomputed = sum(
        r.population_thousands * r.beds_per_1000 * .8 * 365 / r.avg_length_of_stay_days * r.stay_gap_days
        for r in selected.itertuples()
    )
    assert results["bed_days_released"] == pytest.approx(recomputed * DEFAULT_GAP_CLOSURE)
    assert default_record(rows, cutoffs, .5)["calculated_outcomes"]["bed_days_released"] == pytest.approx(recomputed / 2)
    assert results["quality_flags"] == sum(r.readmission_gap_pp > 0 for r in selected.itertuples())


def test_priority_and_sensitivity(case):
    _, rows, cutoffs, _, _ = case
    assert [classify(a, b) for a, b in [(True, True), (True, False), (False, True), (False, False)]] == [
        "Priority Review", "Investigate", "Optimize", "Monitor"
    ]
    for row in rows.itertuples():
        assert row.priority == classify(row.csi >= cutoffs["csi"],
                                        row.bed_day_improvement_pct >= cutoffs["bed_day_improvement_pct"])
    trials = pd.DataFrame(sensitivity(CapacityInputs(100, 4, 8), CapacityAssumptions(6, .85)))
    full = trials[trials["stay_case"].eq("Configured target")]
    assert full["bed_days_released"].is_monotonic_increasing
    assert (trials[trials["stay_case"].eq("Current stay")]["bed_days_released"] == 0).all()
    half = trials[trials["stay_case"].eq("Half the change")]
    assert list(half["bed_days_released"]) == pytest.approx(list(full["bed_days_released"] / 2))


def test_scenario_evidence_stays_separate_and_is_verifiable(case):
    store, rows, cutoffs, _, _ = case
    scenario = default_record(rows, cutoffs)
    key = scenario["scenario_id"]
    assert store.scenario_calculation(key, {key: scenario}) == scenario
    assert scenario["evidence_tier"] == SCENARIO
    assert key not in {claim["claim_id"] for claim in store.findings()}
    assert store.findings(evidence_tier=SCENARIO) == []
    modified = {**scenario, "assumptions": {"occupancy": .9}}
    with pytest.raises(ValueError, match="fingerprint"):
        store.scenario_calculation(key, {key: modified})
    row = next(rows.itertuples())
    low = regional_record(row, CapacityAssumptions(row.default_target_stay))
    high = regional_record(row, CapacityAssumptions(row.default_target_stay, .9))
    assert low["scenario_id"] != high["scenario_id"]
    assert low["assumptions"]["occupancy"] == DEFAULT_OCCUPANCY


def test_workspace_matches_model_and_saves_to_evidence(case):
    _, rows, cutoffs, _, _ = case
    app = AppTest.from_string("from src.ui.workspaces.intervention import render\nrender()", default_timeout=60).run()
    assert not app.exception
    result = default_record(rows, cutoffs)["calculated_outcomes"]
    assert any(f'title="{result["bed_days_released"]}"' in item.value for item in app.markdown)
    assert sum(item.value == FOOTER for item in app.caption) == 1
    assert sum(item.value == CHART_CAPTION for item in app.caption) == 4
    occupancy = next(widget for widget in app.number_input if widget.label == "Assumed general bed occupancy (%)")
    occupancy.set_value(0.).run()
    assert any("No occupied baseline bed-days" in item.value for item in app.markdown)
    app.button(key="phase5_save").click().run()
    saved = app.session_state["phase5_scenario_ledger"]
    assert next(iter(saved.values()))["assumptions"]["occupancy"] == 0
    app.button(key="phase5_reset").click().run()
    assert next(widget for widget in app.number_input if widget.label == occupancy.label).value == 80.
    inspector = AppTest.from_string("from src.ui.governance import inspector\ninspector()", default_timeout=60)
    inspector.session_state["phase5_scenario_ledger"] = saved
    inspector.run()
    assert not inspector.exception
    records = next(widget for widget in inspector.selectbox if widget.label == "Scenario record")
    records.set_value(next(iter(saved))).run()
    assert any(SCENARIO in caption.value and next(iter(saved)) in caption.value for caption in inspector.caption)
