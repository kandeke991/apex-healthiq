import csv
from dataclasses import replace
import json
from shutil import copytree
from statistics import mean, quantiles

import pandas as pd
import pyarrow.parquet as pq
import pytest

from src.config import EXPECTED_SOURCE_ROWS, RAW
from src.data import load_data
from src.features import FEATURES, WAIT, forecast_features
from src.run_phase1a import OUTLIER_FILE, Phase1AError, run


PERFORMANCE_FILE = "fact_health_performance.csv"


def read_csv(directory, name):
    with (directory / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def edit_csv(directory, name, edit):
    rows = read_csv(directory, name)
    fields = list(rows[0])
    edit(rows)
    with (directory / name).open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture(scope="module")
def data():
    return load_data()


@pytest.fixture(scope="module")
def delivery(tmp_path_factory):
    directory = tmp_path_factory.mktemp("phase1a")
    processed, outputs = directory / "processed", directory / "outputs"
    report = run(RAW, outputs, processed)
    return report, processed, outputs


def test_expected_input_counts_and_exported_grains(delivery):
    report, processed, _ = delivery
    assert report["status"] == "Passed"
    assert {name: source["observed_rows"] for name, source in report["sources"].items()} == EXPECTED_SOURCE_ROWS
    expected = {
        "quarterly_performance": 212 * 28,
        "annual_performance": 212 * 7,
        "annual_workforce_performance": 212 * 7,
        "country_benchmark": 32 * 7,
        "forecast_features": 212 * 24,
    }
    for name, n in expected.items():
        table = pq.read_table(processed / f"{name}.parquet")
        grain = report["processed"][name]["key"]
        assert table.num_rows == n
        assert table.num_columns == report["processed"][name]["columns"]
        keys = table.select(grain).to_pandas()
        assert not keys.isna().any().any()
        assert not keys.duplicated().any()


def test_workforce_merge_and_benchmark_independently_recomputed(delivery):
    _, directory, _ = delivery
    merged = pd.read_parquet(directory / "annual_workforce_performance.parquet")
    region_record = merged.query("system_id == 1 and year == 2021").iloc[0]
    dates = {r["date_id"] for r in read_csv(RAW, "date.csv") if r["year"] == "2021"}
    country_regions = {r["system_id"]: int(r["population_thousands"])
                       for r in read_csv(RAW, "health_system.csv") if r["country_id"] == "1"}
    raw = read_csv(RAW, PERFORMANCE_FILE)
    region_waits = [float(r[WAIT]) for r in raw if r["system_id"] == "1" and r["date_id"] in dates]
    staff = [r for r in read_csv(RAW, "workforce.csv") if r["country_id"] == "1" and r["survey_year"] == "2021"]
    survey, = [r for r in staff if r["system_id"] == "1"]
    assert region_record[WAIT] == pytest.approx(mean(region_waits))
    assert region_record["quarters_observed"] == len(region_waits) == 4
    assert region_record["burnout_index"] == float(survey["burnout_index"])
    assert region_record["survey_quarter_end_date"] == "2021-12-31"

    benchmark = pq.read_table(directory / "country_benchmark.parquet").to_pandas()
    national = benchmark.query("country_id == 1 and year == 2021").iloc[0]
    country_rows = [(float(r[WAIT]), country_regions[r["system_id"]]) for r in raw
                    if r["system_id"] in country_regions and r["date_id"] in dates]
    numerator = sum(value * pop for value, pop in country_rows)
    assert national[WAIT] == pytest.approx(numerator / sum(pop for _, pop in country_rows))
    staffing_sum = sum(float(r["burnout_index"]) * country_regions[r["system_id"]] for r in staff)
    assert national["burnout_index"] == pytest.approx(staffing_sum / sum(country_regions.values()))
    assert national["workforce_survey_regions"] == national["complete_performance_regions"] == len(country_regions)


def test_parquet_retains_measurement_units_and_target_role(delivery):
    _, directory, _ = delivery
    annual = pq.read_schema(directory / "annual_performance.parquet")
    assert annual.field(WAIT).metadata[b"unit"] == b"weeks"
    assert annual.field("health_spend_per_capita_usd").metadata[b"unit"] == b"annualized USD per person"
    assert annual.field("excess_mortality_per_100k").metadata[b"unit"] == b"quarterly deaths per 100,000 population"
    assert annual.field("icu_occupancy_pct").metadata[b"unit"] == b"%"
    raw = read_csv(RAW, PERFORMANCE_FILE)
    dates = {r["date_id"] for r in read_csv(RAW, "date.csv") if r["year"] == "2021"}
    annualized = [float(r["health_spend_per_capita_usd"]) for r in raw if r["system_id"] == "1" and r["date_id"] in dates]
    row = pd.read_parquet(directory / "annual_performance.parquet").query("system_id == 1 and year == 2021").iloc[0]
    assert row["health_spend_per_capita_usd"] == pytest.approx(mean(annualized))
    features = pq.read_schema(directory / "forecast_features.parquet")
    assert features.field(WAIT).metadata[b"role"] == b"target"
    assert all(features.field(col).metadata[b"role"] == b"predictor" for col in FEATURES)
    assert "icu_occupancy_pct" not in features.names
    assert "ed_4hr_pct" not in features.names
    assert "vacancy_rate_pct" not in features.names


@pytest.mark.parametrize(("quarter", "expected"), [
    ("2018 Q1", "Pre-Pandemic"), ("2020 Q1", "Pre-Pandemic"), ("2020 Q2", "Acute Pandemic"),
    ("2021 Q3", "Acute Pandemic"), ("2021 Q4", "Recovery"), ("2022 Q4", "Recovery"),
    ("2023 Q1", "Post-Pandemic"), ("2024 Q4", "Post-Pandemic"),
])
def test_exact_pandemic_phase_boundaries(data, quarter, expected):
    row, = [date for date in data.dates if date["year_quarter"] == quarter]
    assert row["pandemic_phase"] == expected


@pytest.mark.parametrize(("field", "value", "message"), [
    ("perf_id", "2", "Duplicate fact_health_performance.csv"),
    ("system_id", "9999", "Invalid foreign key"),
    ("country_id", "2", "region-country mismatch"),
    ("date_id", "9999", "Invalid foreign key"),
    ("icu_occupancy_pct", "100.1", "icu_occupancy_pct"),
    ("ed_4hr_pct", "-0.5", "ed_4hr_pct"),
    ("avg_length_of_stay_days", "NaN", "avg_length_of_stay_days"),
])
def test_invalid_keys_and_ranges_are_rejected(tmp_path, field, value, message):
    raw = tmp_path / "raw"
    copytree(RAW, raw)
    edit_csv(raw, PERFORMANCE_FILE, lambda rows: rows[0].update({field: value}))
    with pytest.raises(ValueError, match=message):
        load_data(raw)


def test_schema_failure_is_reported_and_does_not_publish(tmp_path):
    raw = tmp_path / "raw"
    copytree(RAW, raw)
    source = raw / "country.csv"
    source.write_text(source.read_text(encoding="utf-8-sig").replace("iso3", "iso_code", 1), encoding="utf-8")
    output = tmp_path / "outputs"
    processed = tmp_path / "processed"
    with pytest.raises(Phase1AError, match="validation failed"):
        run(raw, output, processed)
    report = json.loads((output / "data_quality_report.json").read_text(encoding="utf-8"))
    assert report["status"] == "Failed"
    assert not report["sources"]["country.csv"]["schema_matches"]
    assert any(entry["code"] == "schema" for entry in report["issues"])
    assert not processed.exists()


def test_missing_values_keep_nulls_and_exclude_only_missing_weights(tmp_path):
    raw = tmp_path / "raw"
    copytree(RAW, raw)
    edit_csv(raw, PERFORMANCE_FILE, lambda rows: rows[0].update({WAIT: ""}))
    edit_csv(raw, "workforce.csv", lambda rows: rows[0].update({"burnout_index": ""}))
    output, processed = tmp_path / "outputs", tmp_path / "processed"
    report = run(raw, output, processed)
    assert report["status"] == "Passed with warnings"
    assert report["missing_source_cells"] == 2
    quarterly = pd.read_parquet(processed / "quarterly_performance.parquet")
    assert pd.isna(quarterly.query("perf_id == 1")[WAIT].iloc[0])
    linked = pd.read_parquet(processed / "annual_workforce_performance.parquet")
    region = linked.query("system_id == 1 and year == 2018").iloc[0]
    source = read_csv(raw, PERFORMANCE_FILE)
    waits = [float(row[WAIT]) for row in source if row["system_id"] == "1"
             and int(row["date_id"]) in (2, 3, 4)]
    assert region[WAIT] == pytest.approx(mean(waits))
    assert pd.isna(region["burnout_index"])
    staff = {r["system_id"]: int(r["population_thousands"]) for r in read_csv(raw, "health_system.csv")
             if r["country_id"] == "1"}
    values = [(float(r["burnout_index"]), staff[r["system_id"]]) for r in read_csv(raw, "workforce.csv")
              if r["country_id"] == "1" and r["survey_year"] == "2018" and r["burnout_index"]]
    benchmark = pd.read_parquet(processed / "country_benchmark.parquet").query("country_id == 1 and year == 2018").iloc[0]
    assert benchmark["burnout_index"] == pytest.approx(sum(v*w for v, w in values) / sum(w for _, w in values))


def test_incomplete_panels_are_reported_without_padding_or_multiplication(tmp_path):
    raw = tmp_path / "raw"
    copytree(RAW, raw)
    edit_csv(raw, PERFORMANCE_FILE, lambda rows: rows.pop(0))
    edit_csv(raw, "workforce.csv", lambda rows: rows.pop(0))
    output, processed = tmp_path / "outputs", tmp_path / "processed"
    report = run(raw, output, processed)
    assert report["status"] == "Passed with warnings"
    assert report["sources"][PERFORMANCE_FILE]["observed_rows"] == EXPECTED_SOURCE_ROWS[PERFORMANCE_FILE] - 1
    counts = report["temporal_coverage"]
    assert counts["missing_performance_region_quarters"] == counts["missing_workforce_region_years"] == 1
    assert counts["annual_rows_with_fewer_than_four_quarters"] == counts["performance_years_without_survey"] == 1
    linked = pd.read_parquet(processed / "annual_workforce_performance.parquet")
    row = linked.query("system_id == 1 and year == 2018").iloc[0]
    assert len(linked) == report["processed"]["annual_performance"]["rows"]
    assert row["quarters_observed"] == 3 and pd.isna(row["survey_year"])


def test_feature_cutoffs_and_lag_values_independently_recomputed(delivery):
    _, directory, _ = delivery
    frame = pd.read_parquet(directory / "forecast_features.parquet")
    assert frame["forecast_origin"].lt(frame["year_quarter"]).all()
    assert frame["survey_year"].eq(frame["year"] - 1).all()
    assert frame["survey_quarter_end_date"].le(frame["forecast_origin_end_date"]).all()
    row = frame.query("system_id == 1 and year_quarter == '2019 Q1'").iloc[0]
    history = [r for r in read_csv(RAW, PERFORMANCE_FILE) if r["system_id"] == "1" and int(r["date_id"]) <= 4]
    assert row["wait_trailing4"] == pytest.approx(mean(float(r[WAIT]) for r in history))
    assert row["wait_last"] == float(history[-1][WAIT])
    assert row["prev_vacancy"] == float(read_csv(RAW, "workforce.csv")[0]["vacancy_rate_pct"])


def test_features_reject_calendar_gaps_and_unavailable_surveys(data):
    quarterly = [row for row in data.quarterly if (row["system_id"], row["year_quarter"]) != (1, "2019 Q2")]
    staff = [dict(row, quarter_end_date="2024-01-01") if (row["system_id"], row["survey_year"]) == (1, 2023)
             else row for row in data.workforce]
    subset = forecast_features(replace(data, quarterly=quarterly, workforce=staff)).query("system_id == 1")
    quarters = set(subset["year_quarter"])
    assert {"2019 Q3", "2019 Q4", "2020 Q1", "2020 Q2", "2024 Q1"}.isdisjoint(quarters)
    assert {"2020 Q3", "2024 Q2"} <= quarters


def test_icu_threshold_is_strict_and_configurable(data):
    original = data.quarterly[0]["icu_occupancy_pct"]
    changed = load_data(surge_threshold=original)
    assert changed.quarterly[0]["icu_surge"] is False
    assert any(row["excess_mortality_per_100k"] < 0 for row in changed.quarterly)


def test_outlier_flag_independently_recomputed_and_source_row_retained(delivery):
    report, directory, output = delivery
    flags = pd.read_csv(output / OUTLIER_FILE)
    assert len(flags) == report["outliers"]["flag_count"] > 0
    sample = flags[flags["dataset"].eq(PERFORMANCE_FILE)].iloc[0]
    rows = pd.read_parquet(directory / "quarterly_performance.parquet")
    peer = rows[rows["year_quarter"].eq(sample["period"]) & rows["income_group"].eq(sample["income_group"])]
    record, = peer.loc[peer["perf_id"].eq(sample["record_id"]), sample["metric"]]
    lower, _, upper = quantiles(peer[sample["metric"]].dropna(), n=4, method="inclusive")
    assert sample["lower_fence"] == pytest.approx(lower - 1.5 * (upper - lower))
    assert sample["upper_fence"] == pytest.approx(upper + 1.5 * (upper - lower))
    assert record == pytest.approx(sample["value"])
    assert record < sample["lower_fence"] or record > sample["upper_fence"]
