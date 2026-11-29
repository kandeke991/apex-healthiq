import csv
from io import StringIO

import numpy as np
import pandas as pd
import pytest
from scipy.stats import rankdata
from streamlit.testing.v1 import AppTest

from src.config import CHART_CAPTION, FOOTER, PROCESSED
from src.evidence_store import EvidenceStore
from src.intelligence.indices import ADVERSE, CSI_WEIGHTS, recovery, annual_csi, resource_efficiency
from src.intelligence.prediction import BASELINE_MODEL, forecast_inputs, forward_inputs, select_model
from src.run_phase4 import run


@pytest.fixture(scope="module")
def tables(tmp_path_factory):
    return run(destination=tmp_path_factory.mktemp("phase4"))


@pytest.fixture(scope="module")
def inputs():
    return {name: pd.read_parquet(PROCESSED / f"{name}.parquet") for name in (
        "annual_workforce_performance", "country_benchmark", "forecast_features", "quarterly_performance"
    )}


def test_normalization_and_contributions_are_recomputed(tables, inputs):
    annual = inputs["annual_workforce_performance"]
    base = annual[annual["year"].isin([2018, 2019])]
    target = annual[(annual["year"] == 2024) & annual["iso3"].eq("GBR")]
    values = {}
    for indicator, weight in CSI_WEIGHTS["Primary"].items():
        z = ADVERSE[indicator] * (target[indicator] - np.mean(base[indicator])) / np.std(base[indicator])
        values[indicator] = weight * (50 + 50 * np.clip(z, -3, 3) / 3)
    national = tables["csi_scores"].query("iso3 == 'GBR' and year == 2024 and grain == 'Country' and weights == 'Primary'").iloc[0]
    expected = np.sum(list(values.values()), axis=0)
    assert national.score == pytest.approx(np.average(expected, weights=target["population_thousands"]))
    for indicator, points in values.items():
        assert national[f"{indicator}_contribution"] == pytest.approx(np.average(points, weights=target["population_thousands"]))
    changed = annual.assign(icu_occupancy_pct=annual["icu_occupancy_pct"].where(annual["year"].lt(2023), 100))
    _, ref, _ = annual_csi(changed)
    pd.testing.assert_frame_equal(ref, tables["csi_reference"])


def test_csi_sensitivity_and_annual_alignment(tables, inputs):
    frame = tables["csi_scores"].query("year == 2024 and grain == 'Region'")
    paired = frame.pivot(index="system_id", columns="weights", values="score")
    rho = np.corrcoef(rankdata(paired["Primary"]), rankdata(paired["Workforce focused"]))[0, 1]
    stored = tables["csi_stability"].query("grain == 'Region' and year == 2024 and weights == 'Workforce focused'").iloc[0]
    assert stored.rho == pytest.approx(rho)
    assert paired.shape == (212, 4)
    assert not np.array_equal(paired["Primary"].rank(), paired["Workforce focused"].rank())
    annual = inputs["annual_workforce_performance"].copy()
    annual.loc[0, "survey_year"] -= 1
    with pytest.raises(ValueError, match="aligned"):
        annual_csi(annual)


def test_hri_baseline_timing_and_official_classification(tables, inputs):
    store = EvidenceStore(include_models=False)
    baseline = store.table("country_quarter", country="GBR", phase="Pre-Pandemic")["icu_occupancy_pct"].mean()
    cut = tables["hri_indicators"].query("iso3 == 'GBR' and indicator == 'icu_occupancy_pct'")
    yearly = inputs["country_benchmark"].query("iso3 == 'GBR' and year >= 2020")["icu_occupancy_pct"]
    endpoint = cut.query("year == 2024").iloc[0]
    assert endpoint.baseline == pytest.approx(baseline)
    assert endpoint.worst_gap == pytest.approx(yearly.max() - baseline)
    assert endpoint.recovery_pct == pytest.approx(100 * (1 - endpoint.adverse_gap / endpoint.worst_gap))
    published = store.table("elective_recovery_rank").set_index("iso3")["recovery_status"]
    final = tables["hri_summary"].query("year == 2024").set_index("iso3").sort_index()
    pd.testing.assert_series_equal(final["recovery_status"], published.sort_index())
    assert final["recovery_status"].eq("Full recovery").eq(final["wait_2024_weeks"].le(final["wait_2019_weeks"])).all()
    assert final["archetype"].nunique() > 1


def test_hri_zero_denominator_stays_missing(inputs):
    country = inputs["country_benchmark"].copy()
    country["burnout_index"] = 50
    store = EvidenceStore(include_models=False)
    indicators, _ = recovery(country, store.table("country_quarter"), store.table("elective_recovery_rank"))
    row = indicators[indicators["indicator"].eq("burnout_index")]
    assert row["worst_gap"].eq(0).all() and row["recovery_pct"].isna().all()


def test_rei_residual_diagnostics_and_holdout(tables, inputs):
    source = inputs["annual_workforce_performance"]
    modified = source.assign(ed_4hr_pct=source["ed_4hr_pct"].mask(source["year"].eq(2024), 60))
    altered, _, _ = resource_efficiency(modified)
    original = tables["rei_scores"]
    np.testing.assert_allclose(altered["expected"], original["expected"])
    assert not np.array_equal(altered["observed"], original["observed"])
    group = original.query("grain == 'Region' and year == 2024 and income_group == 'Low income'")
    diag = tables["rei_diagnostics"].query("year == 2024 and income_group == 'Low income'").iloc[0]
    error = group["observed"] - group["expected"]
    assert diag.mae == pytest.approx(np.abs(error).mean())
    assert diag.rmse == pytest.approx(np.sqrt((error ** 2).mean()))
    assert diag.mean_residual == pytest.approx(error.mean())


def test_forecast_provenance_and_predictor_availability(inputs):
    quarter = inputs["quarterly_performance"]
    annual = inputs["annual_workforce_performance"]
    features = inputs["forecast_features"]
    combined = forecast_inputs(features, quarter)
    sample = combined.iloc[421]
    prior = quarter[(quarter["system_id"] == sample.system_id) & quarter["year_quarter"].eq(sample.forecast_origin)].iloc[0]
    assert prior.icu_occupancy_pct == sample.icu_last
    assert prior.ed_4hr_pct == sample.ed_last
    assert prior.elective_wait_weeks == sample.wait_last
    assert sample.survey_year == sample.year - 1
    future = forward_inputs(combined, quarter, annual)
    assert {"2025 Q1"} == set(future["year_quarter"])
    assert future["survey_year"].eq(2024).all() and future["forecast_origin"].eq("2024 Q4").all()
    assert not {"pandemic_phase", "actual"} & set(future.columns)
    leaked = features.copy()
    leaked.loc[0, "survey_quarter_end_date"] = "2030-12-31"
    with pytest.raises(ValueError, match="workforce dates"):
        forecast_inputs(leaked, quarter)


def test_errors_and_coverage_reproduce(tables):
    metrics = tables["forecast_metrics"]
    rows = tables["forecast_region"]
    assert rows[rows["stage"].eq("Forward estimate")]["actual"].isna().all()
    for summary in tables["forecast_summary"].itertuples():
        overall = metrics.query("split == 'Validation' and scope == 'Overall' and metric == @summary.metric").set_index("model")
        assert summary.model == select_model(overall)
        test = rows.query("stage == 'Held-out 2024' and metric == @summary.metric")
        error = test["actual"] - test["prediction"]
        assert summary.test_mae == pytest.approx(np.abs(error).mean())
        assert summary.test_rmse == pytest.approx(np.sqrt((error ** 2).mean()))
        assert summary.baseline_mae == pytest.approx(np.abs(test["actual"] - test["baseline"]).mean())
        assert summary.interval_coverage == pytest.approx(test["actual"].between(test["lower"], test["upper"]).mean())
        scopes = metrics.query("metric == @summary.metric and split == 'Test' and model == @summary.model")
        assert scopes.query("scope == 'Country'")["n"].sum() == len(test)
        assert scopes.query("scope == 'Income group'")["n"].sum() == len(test)
        if summary.model == BASELINE_MODEL:
            assert error.equals(test["actual"] - test["baseline"])


def test_extended_claims_preserve_base_and_csv(tables):
    store = EvidenceStore()
    base = EvidenceStore(include_models=False)
    assert store.has_models and not base.has_models
    assert store.findings()[:len(base.findings())] == base.findings()
    ids = {row["claim_id"] for row in store.findings()}
    assert ids == {row["claim_id"] for row in store.findings_pack()}
    assert ids == {row["claim_id"] for row in csv.DictReader(StringIO(store.ledger_csv().decode("utf-8-sig")))}
    assert ids - {row["claim_id"] for row in base.findings()} == {
        "P4-CSI", "P4-HRI", "P4-REI", "P4-FC-WAIT", "P4-FC-ED", "P4-FC-ICU"
    }
    for table, frame in tables.items():
        assert len(store.model_table(table)) == len(frame)


@pytest.mark.parametrize(("render_path", "heading"), [
    ("src.ui.workspaces.predictive.render", "Predictive Intelligence"),
    ("src.ui.workspaces.intelligence.confidence", "Model Confidence and Robustness"),
    ("src.ui.dashboard.render", "Executive Dashboard"),
])
def test_model_views_render(render_path, heading):
    module, function = render_path.rsplit(".", 1)
    view = AppTest.from_string(f"from {module} import {function}\n{function}()", default_timeout=60).run()
    assert not view.exception, view.exception
    assert heading in [title.value for title in view.title]
    captions = [caption.value for caption in view.caption]
    assert captions.count(FOOTER) == 1
    if function == "render":
        assert CHART_CAPTION in captions
