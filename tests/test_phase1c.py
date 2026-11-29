from collections import Counter, defaultdict
from copy import deepcopy
import csv
from shutil import copytree
from statistics import correlation, fmean
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from src.aggregation_labels import EQUAL_COUNTRY, EQUAL_REGION, GLOBAL_POPULATION, PEER_COUNTS, WITHIN_COUNTRY
from src.archive_outputs import archive_legacy_outputs
from src.config import CHART_CAPTION, DOCS, FOOTER, RAW, ROOT
from src.evidence import MEASURED, MODEL, SCENARIO
from src.evidence_store import EvidenceStore
from src.phase1c_evidence import EXECUTIVE_IDS, MODEL_CLAIMS, REQUIRED, validate_ledger
from src.phase1c_sources import digest, read_json
from src.run_phase1 import run_pipeline


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    output = tmp_path_factory.mktemp("phase1c") / "outputs"
    result = run_pipeline(output)
    return output, result


def _csv(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def test_claim_ledger_and_pack_contract(bundle):
    output, result = bundle
    ledger = read_json(output / "claim_ledger.json")
    pack = read_json(output / "findings_pack.json")
    authoritative = read_json(output / "phase1b" / "provisional_findings.json")
    assert len(ledger) == len(pack) == result["claims"] == len({row["claim_id"] for row in ledger})
    assert len({row["category"] for row in pack}) == 10
    for row in ledger:
        assert REQUIRED <= set(row)
        assert row["n"] > 0 and row["formula"] and row["period"]
        assert row["reproduce_command"] == "python -m src.run_phase1"
        assert row["validation_status"].startswith("Verified")
        assert all((output / name).is_file() for name in row["supporting_outputs"])
        assert {key: row[key] for key in authoritative[row["claim_id"]]} == authoritative[row["claim_id"]]
    for name, data in (("claim_ledger", ledger), ("findings_pack", pack)):
        csv_rows = _csv(output / f"{name}.csv")
        assert len(csv_rows) == len(data)
        for csv_row, entry in zip(csv_rows, data, strict=True):
            from json import loads
            assert csv_row["claim_id"] == entry["claim_id"]
            assert csv_row["unit"] == entry["unit"] and csv_row["period"] == entry["period"]
            assert loads(csv_row["calculated_value"]) == entry["calculated_value"]
            assert loads(csv_row["confidence_interval"]) == entry["confidence_interval"]
    for row, finding in zip(ledger, pack, strict=True):
        assert finding["calculated_value"] == row["calculated_value"]
        assert finding["claim_id"] == row["claim_id"]
        assert finding["weighting_label"] == row["weighting_label"]


def _weighted_group_mean(rows, metric, population):
    return sum(float(row[metric]) * population[row["system_id"]] for row in rows) / sum(
        population[row["system_id"]] for row in rows
    )


def test_independent_reconciliation_and_headlines(bundle):
    output, _ = bundle
    proof = read_json(output / "phase1c_validation.json")["reconciliation"]
    assert proof["status"] == "Passed"
    assert (proof["raw_performance_rows_compared"], proof["raw_workforce_rows_compared"],
            proof["region_years_compared"], proof["country_years_compared"], proof["country_quarters_compared"]) == (
        5936, 1484, 1484, 224, 896
    )
    executive = read_json(output / "executive_findings.json")
    assert [row["claim_id"] for row in executive] == list(EXECUTIVE_IDS)
    by_id = {row["claim_id"]: row for row in executive}
    assert set(EXECUTIVE_IDS) <= set(proof["independently_recomputed_claims"])
    assert {"F-04", "F-07", "F-12", "F-15", "F-16", "F-17", "F-18"} <= set(proof["independently_recomputed_claims"])
    assert set(proof["independently_refitted_claims"]) == MODEL_CLAIMS
    assert len(proof["independently_recomputed_claims"]) + len(proof["independently_refitted_claims"]) == bundle[1]["claims"]
    dates = {row["date_id"]: row for row in _csv(RAW / "date.csv")}
    populations = {row["system_id"]: int(row["population_thousands"]) for row in _csv(RAW / "health_system.csv")}
    raw = _csv(RAW / "fact_health_performance.csv")
    country_phase, country_year, country_quarter, region_year = (defaultdict(list) for _ in range(4))
    for row in raw:
        date = dates[row["date_id"]]
        country_phase[row["country_id"], date["pandemic_phase"]].append(row)
        country_year[row["country_id"], date["year"]].append(row)
        country_quarter[row["country_id"], date["year_quarter"]].append(row)
        region_year[row["system_id"], date["year"]].append(row)
    countries = {row["country_id"] for row in raw}
    acute = fmean(_weighted_group_mean(country_phase[code, "Acute Pandemic"], "icu_occupancy_pct", populations)
                  for code in countries)
    assert by_id["F-02"]["value"] == pytest.approx(acute)

    above = sum(_weighted_group_mean(country_year[code, "2024"], "elective_wait_weeks", populations) >
                _weighted_group_mean(country_year[code, "2019"], "elective_wait_weeks", populations)
                for code in countries)
    assert by_id["F-05"]["value"] == above
    by_time = {}
    for quarter in {info["year_quarter"] for info in dates.values()}:
        by_time[quarter] = [fmean(_weighted_group_mean(country_quarter[code, quarter], metric, populations)
                                 for code in countries) for metric in ("icu_occupancy_pct", "ed_4hr_pct")]
    icu_peak = max(by_time, key=lambda q: by_time[q][0])
    ed_trough = min(by_time, key=lambda q: by_time[q][1])
    quarters = sorted(by_time)
    assert by_id["PB-09"]["value"] == quarters.index(ed_trough) - quarters.index(icu_peak)
    survey = _csv(RAW / "workforce.csv")
    assert by_id["F-13"]["value"] == pytest.approx(correlation(
        [float(row["vacancy_rate_pct"]) for row in survey], [float(row["burnout_index"]) for row in survey],
    ))

    group = {row["country_id"]: row["income_group"] for row in _csv(RAW / "country.csv")}
    over_both = 0
    for (_, year), rows in region_year.items():
        if year != "2024":
            continue
        home = rows[0]["country_id"]
        peers = [code for code in countries if code != home and group[code] == group[home]]
        over_both += all(fmean(float(row[metric]) for row in rows) >
                         fmean(_weighted_group_mean(country_year[code, year], metric, populations) for code in peers)
                         for metric in ("avg_length_of_stay_days", "readmission_30d_pct"))
    assert by_id["PB-08"]["value"] == over_both


def test_evidence_classification_and_incomplete_rows_are_rejected(bundle):
    output, result = bundle
    ledger = read_json(output / "claim_ledger.json")
    counts = Counter(row["evidence_tier"] for row in ledger)
    assert set(row["claim_id"] for row in ledger if row["evidence_tier"] == MODEL) == MODEL_CLAIMS
    assert counts[SCENARIO] == 0 and counts[MEASURED] + counts[MODEL] == len(ledger)
    assert result["classification_counts"] == dict(counts, **{SCENARIO: 0})
    with pytest.raises(ValueError, match="Duplicate"):
        validate_ledger([ledger[0], ledger[0]])
    invalid = deepcopy(next(row for row in ledger if row["evidence_tier"] == MODEL))
    invalid["evidence_tier"] = MEASURED
    with pytest.raises(ValueError, match="model estimate"):
        validate_ledger([invalid])
    invalid.pop("formula")
    with pytest.raises(ValueError, match="Incomplete claim"):
        validate_ledger([invalid])


def test_evidence_store_filters_and_chart_data(bundle):
    output, _ = bundle
    store = EvidenceStore(output)
    assert len(store.categories) == 10
    assert store.get_claim("F-02")["evidence_tier"] == MEASURED
    assert store.supporting_calculation("PB-12")["evidence_tier"] == MODEL
    sweden = store.findings(category="Elective backlog and recovery", country="Sweden", period="2023")
    assert "F-07" in {row["claim_id"] for row in sweden}
    assert not store.findings(category="Elective backlog and recovery", country="SWE", period="2018")
    assert all(row["evidence_tier"] == MODEL for row in store.findings(evidence_tier=MODEL))
    selected = store.table("country_quarter", country="United Kingdom", year=2024)
    assert selected["iso3"].eq("GBR").all() and len(selected) == 4
    assert store.country_profile("DEU")["tables"]["quarterly_trends"].shape[0] == 28
    assert store.global_comparisons()["pandemic_phases"]["iso3"].eq("ALL").all()
    assert store.table_metadata("country_quarter")["units"]["icu_occupancy_pct"] == "%"
    assert read_json(output / "dashboard_data" / "manifest.json")["synthetic_data_disclosure"] == FOOTER
    with pytest.raises(KeyError, match="Unknown country"):
        store.country_profile("Invalid")
    with pytest.raises(KeyError):
        store.get_claim("F-INVALID")


def test_verified_chart_inputs_reject_unrecorded_changes(bundle, tmp_path):
    output, _ = bundle
    isolated = tmp_path / "isolated"
    copytree(output, isolated)
    table = isolated / "phase1b" / "tables" / "quarterly_signals.csv"
    table.write_bytes(table.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="differs from the verified bundle"):
        EvidenceStore(isolated).table("quarterly_signals")


def test_streamlit_views_use_canonical_evidence(bundle, subtests):
    output, _ = bundle
    executive = read_json(output / "executive_findings.json")
    with patch("src.config.OUTPUT", output):
        for file in (ROOT / "app.py", ROOT / "pages" / "1_Evidence.py", ROOT / "pages" / "2_Methodology.py",
                     ROOT / "pages" / "3_Executive.py"):
            with subtests.test(page=file.name):
                view = AppTest.from_file(str(file), default_timeout=25).run()
                assert len(view.exception) == 0, str(view.exception)
                assert FOOTER in [caption.value for caption in view.caption]
                if file.name == "3_Executive.py":
                    assert all(any(row["finding_description"] in item.value for item in view.markdown) for row in executive)
                    assert len(view.get("plotly_chart")) == 4
                    assert [caption.value for caption in view.caption].count(CHART_CAPTION) == 4
                if file.name == "app.py":
                    assert any("From Data to <span>Decisions." in item.value for item in view.markdown)
                    coverage = EvidenceStore(output).get_claim("F-01")["calculated_value"]
                    assert any(f">{coverage['health_system.csv']}</div>" in item.value for item in view.markdown)
                if file.name == "1_Evidence.py":
                    assert any("Calculation and measurement" in item.label for item in view.expander)
                    record = EvidenceStore(output).get_claim("F-01")
                    assert any(record["weighting_label"] in item.value for item in view.markdown)


def test_weighting_and_recovery_metadata_follow_the_verified_output(bundle):
    output, _ = bundle
    store = EvidenceStore(output)
    labels = {row["claim_id"]: row["weighting_label"] for row in store.executive()}
    assert labels == dict(zip(EXECUTIVE_IDS, (EQUAL_COUNTRY, EQUAL_COUNTRY, EQUAL_COUNTRY, EQUAL_REGION, PEER_COUNTS), strict=True))
    assert store.get_claim("F-08")["weighting_label"] == WITHIN_COUNTRY
    assert GLOBAL_POPULATION not in labels.values()
    assert store.table_metadata("quarterly_signals")["weighting_label"] == EQUAL_COUNTRY
    ranking = store.table("elective_recovery_rank")
    assert set(ranking["recovery_status"]) <= {"Full recovery", "Near recovery", "Partial recovery", "No recovery"}
    assert ranking["recovery_status"].eq("Full recovery").eq(ranking["wait_2024_weeks"] <= ranking["wait_2019_weeks"]).all()
    assert ranking.loc[ranking["iso3"].eq("SWE"), "recovery_status"].item() == "Near recovery"
    assert "no designed seasonality" in store.get_claim("PB-13")["limitations"]


def test_legacy_archive_is_idempotent_and_preserves_active_outputs(tmp_path):
    (tmp_path / "tables").mkdir()
    (tmp_path / "phase1b").mkdir()
    files = {"findings.json": b"old", "tables/forecast_metrics.csv": b"legacy",
             "phase1b/provisional_findings.json": b"authoritative", "claim_ledger.json": b"current"}
    for name, value in files.items():
        (tmp_path / name).write_bytes(value)
    assert archive_legacy_outputs(tmp_path) == 2
    assert archive_legacy_outputs(tmp_path) == 0
    version = tmp_path / "archive" / "legacy_demo"
    assert (version / "findings.json").read_bytes() == files["findings.json"]
    assert (version / "tables" / "forecast_metrics.csv").read_bytes() == files["tables/forecast_metrics.csv"]
    assert not (tmp_path / "findings.json").exists()
    assert (tmp_path / "claim_ledger.json").read_bytes() == files["claim_ledger.json"]
    assert (tmp_path / "phase1b" / "provisional_findings.json").read_bytes() == files["phase1b/provisional_findings.json"]


def test_brief_compliance_has_valid_evidence_or_an_explicit_gap(bundle):
    output, result = bundle
    rows = _csv(output / "phase1c_brief_checklist.csv")
    by_id = {row["requirement_id"]: row for row in rows}
    findings = {row["claim_id"] for row in read_json(output / "claim_ledger.json")}
    assert len(rows) == len(by_id) == 30
    assert Counter(row["completion_status"] for row in rows) == result["brief_status"]
    assert {key for key, row in by_id.items() if row["completion_status"] == "Pending"} == {
        "BR-21", "BR-22", "BR-23", "BR-25"
    }
    assert {key for key, row in by_id.items() if row["completion_status"] == "Partial"} == {"BR-19", "BR-27"}
    for row in rows:
        assert row["validation_tests"]
        if row["completion_status"] == "Pending":
            assert row["incomplete_reason"] and not row["finding_id"]
            continue
        assert row["implementation_functions"]
        assert set(row["finding_id"].split(" | ")) <= findings
        for path in row["supporting_outputs"].split(" | "):
            root = output if path.startswith("outputs/") else DOCS
            assert (root / path.split("/", 1)[1]).is_file()


def test_unified_pipeline_reproduces_outputs_byte_for_byte(bundle):
    output, result = bundle
    before = {path.relative_to(output): digest(path) for path in output.rglob("*") if path.is_file()}
    assert run_pipeline(output) == result
    after = {path.relative_to(output): digest(path) for path in output.rglob("*") if path.is_file()}
    assert before == after
