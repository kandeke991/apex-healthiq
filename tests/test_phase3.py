import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.config import CHART_CAPTION, FOOTER, SURGE_THRESHOLD
from src.evidence_store import EvidenceStore
from src.ui.workspaces.capacity import surge_intensity
from src.ui.workspaces.common import panel
from src.ui.workspaces.global_view import map_rows


def workspace(name):
    return AppTest.from_string(
        f"from src.ui.workspaces.{name} import render\nrender()", default_timeout=45
    ).run()


@pytest.mark.parametrize(("module", "chart_count"), [
    ("global_view", 1), ("capacity", 6), ("workforce", 4), ("resource", 5), ("disease", 3),
])
def test_workspace_reads_verified_data(module, chart_count):
    app = workspace(module)
    assert not app.exception, app.exception
    assert [caption.value for caption in app.caption].count(FOOTER) == 1
    if EvidenceStore().has_models:
        chart_count += {"capacity": 2, "resource": 1}.get(module, 0)
    assert [caption.value for caption in app.caption].count(CHART_CAPTION) == chart_count
    assert len(app.get("download_button")) >= 1


def test_global_scope_preserves_annual_q4_measurements():
    store = EvidenceStore()
    annual = panel(store, "country_benchmark")
    quarters = store.table("country_quarter")
    countries = annual["iso3"].unique()
    metric = "burnout_index"
    mapped, history, key = map_rows(annual, quarters, countries, metric, 2024, None)
    expected = annual.loc[annual["year"].eq(2024)].set_index("iso3")[metric].sort_index()
    pd.testing.assert_series_equal(mapped.set_index("iso3")[metric].sort_index(), expected)
    assert key == "year" and len(history) == 32
    empty, _, _ = map_rows(annual, quarters, countries, metric, 2021, "Acute Pandemic")
    assert empty.empty  # The 2021 Q4 survey falls in the recovery phase.
    _, recovery, _ = map_rows(annual, quarters, countries, metric, None, "Recovery")
    assert set(recovery["year"]) == {2021, 2022}


def test_country_profiles_and_map_reset():
    app = workspace("global_view")
    selected = app.selectbox(key="global_filter_focus").set_value("GBR").run()
    assert not selected.exception
    assert any(item.value.startswith("Country profiles") for item in selected.subheader)
    assert any("United Kingdom" in frame.value.columns for frame in selected.dataframe)
    selected.multiselect(key="global_filter_countries").set_value(["DEU", "SWE"]).run()
    assert any({"United Kingdom", "Germany", "Sweden"} <= set(frame.value.columns) for frame in selected.dataframe)
    selected.button(key="global_reset").click().run()
    assert not selected.exception
    assert selected.selectbox(key="global_filter_focus").value is None
    assert selected.multiselect(key="global_filter_countries").value == []
    selected.selectbox(key="global_filter_metric").set_value("burnout_index").run()
    selected.selectbox(key="global_filter_year").set_value(2021).run()
    selected.selectbox(key="global_filter_phase").set_value("Acute Pandemic").run()
    assert not selected.exception
    assert any("No countries have observations" in item.value for item in selected.info)


def test_capacity_surge_intensity_reconciles_to_published_counts():
    store = EvidenceStore()
    raw = panel(store, "quarterly_performance")
    phase = "Acute Pandemic"
    eligible = raw.loc[raw["pandemic_phase"].eq(phase)]
    expected = store.table("icu_surge_sensitivity", phase=phase)
    expected = expected.loc[expected["threshold_pct"].eq(SURGE_THRESHOLD)].iloc[0]
    events = surge_intensity(eligible, SURGE_THRESHOLD)
    assert len(events) == expected.surge_observations
    assert len(eligible.dropna(subset=["icu_occupancy_pct"])) == expected.valid_observations
    assert events["excess_pp"].gt(0).all()
    assert events["excess_pp"].mean() == pytest.approx(events["icu_occupancy_pct"].mean() - SURGE_THRESHOLD)


def test_elective_recovery_empty_classification():
    app = workspace("capacity")
    app.selectbox(key="capacity_filter_recovery_class").set_value("Full recovery").run()
    assert not app.exception
    assert any("No countries in this selection" in item.value for item in app.info)


def test_workforce_subset_keeps_full_study_correlations_out_of_filtered_view():
    app = workspace("workforce")
    assert any("Pearson correlation" in item.value for item in app.markdown)
    app.select_slider(key="workforce_filter_years").set_value((2022, 2024)).run()
    app.multiselect(key="workforce_filter_countries").set_value(["GBR", "DEU"]).run()
    assert not app.exception
    assert not any("Pearson correlation" in item.value for item in app.markdown)
    assert any("published full-study Pearson and Spearman" in item.value for item in app.caption)
    app.button(key="workforce_reset").click().run()
    assert app.select_slider(key="workforce_filter_years").value == (2018, 2024)
    assert any("Pearson correlation" in item.value for item in app.markdown)


def test_resource_headline_matches_verified_peer_count():
    store = EvidenceStore()
    expected = store.get_claim("PB-08")["calculated_value"]["above_both"]
    app = workspace("resource")
    assert any(f'apex-card-value">{expected}</div>' in item.value and "Regions above both benchmarks" in item.value
               for item in app.markdown)
    app.multiselect(key="resource_filter_countries").set_value(["GBR"]).run()
    assert not app.exception
    assert not any("PB-08 · Measured" in item.value for item in app.markdown)


def test_disease_empty_cohort_can_reset():
    app = workspace("disease")
    app.selectbox(key="disease_filter_region").set_value("European Region").run()
    app.selectbox(key="disease_filter_income").set_value("Low income").run()
    assert not app.exception
    assert any("No observations match" in item.value for item in app.info)
    app.button(key="disease_reset").click().run()
    assert not app.exception and not app.info
