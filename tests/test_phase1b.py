from collections import defaultdict
import csv
from itertools import groupby
import json
from statistics import correlation, fmean

import numpy as np
import pandas as pd
import pytest

from src.config import OUTPUT, PROCESSED, RAW
from src.run_phase1b import HEADLINES, run


ICU = "icu_occupancy_pct"
WAIT = "elective_wait_weeks"
ED = "ed_4hr_pct"
PERF = "fact_health_performance.csv"


def _raw(name, directory=RAW):
    with (directory / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.fixture(scope="module")
def delivery(tmp_path_factory):
    folder = tmp_path_factory.mktemp("phase1b") / "results"
    result = run(folder)
    return folder, result


def _table(delivery, name):
    return pd.read_csv(delivery[0] / "tables" / f"{name}.csv", encoding="utf-8-sig")


def _findings(delivery):
    return json.loads((delivery[0] / "provisional_findings.json").read_text(encoding="utf-8"))


def _national_summaries(metric, period):
    dates = {row["date_id"]: row[period] for row in _raw("date.csv")}
    geography = {row["system_id"]: int(row["population_thousands"]) for row in _raw("health_system.csv")}
    groups = defaultdict(list)
    for row in _raw(PERF):
        groups[row["country_id"], dates[row["date_id"]]].append((float(row[metric]), geography[row["system_id"]]))
    return {key: sum(value * weight for value, weight in rows) / sum(weight for _, weight in rows)
            for key, rows in groups.items()}


def test_four_phase_differences_and_country_comparisons(delivery):
    national = _national_summaries(ICU, "pandemic_phase")
    codes = {row["iso3"]: row["country_id"] for row in _raw("country.csv")}
    compare = _table(delivery, "acute_phase_comparison")
    assert len(compare) == (len(codes) + 1) * 4
    for row in compare.itertuples(index=False):
        ids = list(codes.values()) if row.iso3 == "ALL" else [codes[row.iso3]]
        observed = fmean(national[code, row.pandemic_phase] for code in ids)
        pre = fmean(national[code, "Pre-Pandemic"] for code in ids)
        assert row.icu_occupancy_pct == pytest.approx(observed)
        assert row.icu_occupancy_change_pp == pytest.approx(observed - pre)
        assert row.icu_occupancy_relative_change_pct == pytest.approx(100 * (observed - pre) / pre)


def test_wait_recovery_and_rank_recomputed_by_country(delivery):
    observed = _national_summaries(WAIT, "year")
    code = {row["iso3"]: row["country_id"] for row in _raw("country.csv")}
    ranks = _table(delivery, "elective_recovery_rank")
    expect = {}
    for row in ranks.itertuples(index=False):
        baseline, peak, latest = [observed[code[row.iso3], year] for year in ("2019", "2021", "2024")]
        gap = latest - baseline
        expect[row.iso3] = 100 * (peak - latest) / (peak - baseline)
        assert row.recovery_gap_weeks == pytest.approx(gap)
        assert row.increase_reversed_pct == pytest.approx(expect[row.iso3])
        if latest <= baseline:
            expected_label = "Full recovery"
        elif latest >= peak:
            expected_label = "No recovery"
        elif gap <= 1:
            expected_label = "Near recovery"
        else:
            expected_label = "Partial recovery"
        assert row.recovery_status == expected_label
    assert ranks["iso3"].tolist() == sorted(expect, key=expect.get, reverse=True)
    changes = [observed[identity, "2021"] - observed[identity, "2019"] for identity in code.values()]
    median = sorted(changes)
    midpoint = (median[15] + median[16]) / 2
    reported = _findings(delivery)["F-06"]["calculated_value"]
    assert reported["median_change_weeks"] == pytest.approx(midpoint)
    assert reported["countries_within_tolerance_weeks"]["1"] == sum(abs(value-midpoint) <= 1 for value in changes)


def test_uk_eu_wait_spending_and_vacancies_independently_recomputed(delivery):
    countries = _raw("country.csv")
    uk, = [row["country_id"] for row in countries if row["iso3"] == "GBR"]
    eu = [row["country_id"] for row in countries if row["is_eu_member"] == "TRUE"]
    actual = _table(delivery, "uk_eu_annual").set_index("year")
    for metric, suffix in [(WAIT, "wait_weeks"), ("health_spend_per_capita_usd", "spend_usd")]:
        expected = _national_summaries(metric, "year")
        for year in actual.index:
            assert actual.at[year, f"uk_{suffix}"] == pytest.approx(expected[uk, str(year)])
            assert actual.at[year, f"eu_{suffix}"] == pytest.approx(fmean(expected[code, str(year)] for code in eu))
    weights = {row["system_id"]: int(row["population_thousands"]) for row in _raw("health_system.csv")}
    staff = defaultdict(list)
    for row in _raw("workforce.csv"):
        if row["survey_year"] == "2024":
            staff[row["country_id"]].append((float(row["vacancy_rate_pct"]), weights[row["system_id"]]))
    rate = lambda code: sum(v*w for v, w in staff[code]) / sum(w for _, w in staff[code])
    assert actual.at[2024, "vacancy_gap_pp"] == pytest.approx(rate(uk) - fmean(rate(code) for code in eu))


def test_surges_match_raw_counts_with_strict_threshold(delivery):
    dates = {row["date_id"]: row["pandemic_phase"] for row in _raw("date.csv")}
    codes = {row["country_id"]: row["iso3"] for row in _raw("country.csv")}
    raw = defaultdict(list)
    for row in _raw(PERF):
        raw[codes[row["country_id"]], dates[row["date_id"]]].append(float(row[ICU]))
    by_country = _table(delivery, "icu_surge")
    aggregated = _table(delivery, "icu_surge_sensitivity")
    assert len(by_country) == len(raw) * 3
    for row in by_country.itertuples(index=False):
        values = raw[row.iso3, row.pandemic_phase]
        count = sum(v > row.threshold_pct for v in values)
        assert row.surge_observations == count
        assert row.surge_proportion == pytest.approx(count / len(values))
    for row in aggregated.itertuples(index=False):
        phase_values = [v for (_, phase), values in raw.items() if phase == row.pandemic_phase for v in values]
        assert row.surge_observations == sum(v > row.threshold_pct for v in phase_values)
        assert row.valid_observations == len(phase_values)


def _ranks(values):
    output = [0.0] * len(values)
    position = 1
    for _, items in groupby(sorted(enumerate(values), key=lambda pair: pair[1]), key=lambda pair: pair[1]):
        group = list(items)
        rank = position + (len(group)-1) / 2
        for index, _ in group:
            output[index] = rank
        position += len(group)
    return output


def test_pearson_and_spearman_from_unduplicated_survey_pairs(delivery):
    staff = _raw("workforce.csv")
    assert len({(row["system_id"], row["survey_year"]) for row in staff}) == len(staff)
    vacancy = [float(row["vacancy_rate_pct"]) for row in staff]
    burnout = [float(row["burnout_index"]) for row in staff]
    output = _table(delivery, "vacancy_burnout_correlations").set_index("method")
    assert (output["n"] == len(staff)).all()
    assert output.at["Pearson", "coefficient"] == pytest.approx(correlation(vacancy, burnout))
    assert output.at["Spearman", "coefficient"] == pytest.approx(correlation(_ranks(vacancy), _ranks(burnout)))
    assert (output["ci_low"] < output["ci_high"]).all()


def test_controls_and_clustered_regression_output_consistency(delivery):
    linked = pd.read_parquet(PROCESSED / "annual_workforce_performance.parquet")
    assert len(linked) == len(linked[["system_id", "year"]].drop_duplicates())
    assert linked["year"].eq(linked["survey_year"]).all()
    linked["log2_spend"] = np.log2(linked["health_spend_per_capita_usd"])
    terms = ["log2_spend", "beds_per_1000", "vacancy_rate_pct", "burnout_index", "doctors_per_1000", "nurses_per_1000",
             "respiratory_illness_pct", "diabetes_prevalence_pct", "cardiovascular_prevalence_pct", "cancer_incidence_per_100k"]
    matrix = np.column_stack([np.ones(len(linked)), linked[terms].to_numpy(),
                              pd.get_dummies(linked["country_id"], drop_first=True).to_numpy(),
                              pd.get_dummies(linked["year"], drop_first=True).to_numpy()]).astype(float)
    independent = np.linalg.lstsq(matrix, linked[ED], rcond=None)[0]
    report = _table(delivery, "controlled_estimates")
    main = report.query("income_group == 'All countries' and cluster == 'system_id' and specification == 'Full adjustment'")
    spending = main.loc[(main["outcome"] == ED) & (main["term"] == "log2_spend")].iloc[0]
    assert spending["coefficient"] == pytest.approx(independent[1], abs=1e-8)
    assert spending["n"] == len(linked)
    assert spending["clusters"] == linked["system_id"].nunique()
    assert (report["std_error"] > 0).all()
    assert (report["ci_high"] > report["ci_low"]).all()
    assert len(set(report["income_group"]) - {"All countries"}) == 4


def test_lag_models_keep_measurement_frequencies_and_expected_samples(delivery):
    table = _table(delivery, "lagged_operational_associations")
    for row in table.itertuples(index=False):
        periods = 28 if row.lag_unit == "quarters" else 7
        assert row.n == (periods - row.lag) * 212
        assert row.clusters == 212
        assert ("C(date_id)" in row.formula) == (row.lag_unit == "quarters")
        assert row.p_holm_within_grain >= row.p_value - 1e-15


def test_null_adjustment_and_all_prespecified_questions(delivery):
    tests = _table(delivery, "null_diagnostics").sort_values("p_value")
    assert set(tests["question"]) == {"Area type", "Calendar quarter", "Beds versus readmissions", "Doctors versus burnout"}
    maximum = 0
    for i, row in enumerate(tests.itertuples(index=False)):
        maximum = max(maximum, min(1.0, row.p_value * (len(tests) - i)))
        assert row.p_holm == pytest.approx(maximum)


def test_reviews_outlier_cross_sections_and_feature_history(delivery):
    flags = _raw("data_quality_outliers.csv", OUTPUT)
    counts = _table(delivery, "outlier_summary")
    for dimension in ("metric", "country_name", "income_group", "pandemic_phase"):
        assert counts.loc[counts["dimension"].eq(dimension), "flagged_metric_values"].sum() == len(flags)
    feature = _table(delivery, "feature_eligibility").set_index("year")
    assert feature.loc[2018, "eligible_region_quarters"] == 0
    assert (feature["eligible_region_quarters"].iloc[1:] == 4 * 212).all()
    assert feature["eligible_region_quarters"].sum() == pd.read_parquet(PROCESSED / "forecast_features.parquet").shape[0]


def test_catalog_charts_report_and_checklist_consistency(delivery):
    folder, counts = delivery
    catalog = json.loads((folder / "catalog.json").read_text(encoding="utf-8"))
    findings = _findings(delivery)
    assert counts["findings"] == len(findings)
    assert set(f"tables/{name.name}" for name in (folder / "tables").glob("*.csv")) == {
        entry["file"] for entry in catalog["tables"].values()
    }
    for entry in catalog["tables"].values():
        assert all(entry[key] for key in ("period", "aggregation", "filters", "limitations", "units"))
    for name, figure in catalog["figures"].items():
        assert (folder / "figures" / name).stat().st_size > 1_000
        assert "10Alytics Simulated" in figure["caption"]
    report = (folder / "statistical_review.md").read_text(encoding="utf-8")
    assert len(HEADLINES) == 10
    assert all(findings[key]["finding_description"] in report for key in HEADLINES)
    for requirement in _raw("brief_checklist.csv", folder):
        if requirement["phase1b_status"] == "Complete":
            assert set(requirement["phase1b_finding_ids"].split(" | ")) <= set(findings)
            assert requirement["phase1b_functions"]
        if requirement["phase1b_status"] == "Pending":
            assert requirement["phase1b_note"]
