import json

from streamlit.testing.v1 import AppTest

from src import config
from src.board_briefing import BOARD_RECOMMENDATION, evidence_report, executive_report, recommendations
from src.evidence_store import EvidenceStore
from src.run_phase7 import run
from src.ui.components import card, claim_link


def test_reproduced_briefing_and_scenarios(tmp_path):
    store = EvidenceStore()
    records = run(destination=tmp_path)
    briefing = (tmp_path / "executive_briefing.md").read_text(encoding="utf-8")
    assert briefing == executive_report(store, records[0], records[1:])
    assert BOARD_RECOMMENDATION in briefing
    assert len(store.executive()) == 5
    for claim in store.executive():
        assert claim["finding_description"] in briefing
    for action in recommendations(store):
        assert action["claims"] and action["limit"] in briefing
    for record in records:
        assert record["scenario_id"] in briefing
    assert all(row["evidence_tier"] == "Scenario projection"
               for row in json.loads((tmp_path / "default_scenarios.json").read_text(encoding="utf-8")))
    assert records[0]["assumptions"]["gap_closure"] == .25


def test_evidence_report_has_measurements_and_reproduction():
    store = EvidenceStore()
    rows = [store.get_claim("F-13"), store.get_claim("P4-FC-ICU")]
    report = evidence_report(rows)
    assert config.FOOTER in report
    for row in rows:
        for field in ("claim_id", "finding_description", "formula", "aggregation_method", "reproduce_command"):
            assert row[field] in report
    assert "Published interval" in report
    assert "Scenario projection" not in report


def test_evidence_deep_link_and_reset():
    view = AppTest.from_file(str(config.ROOT / "pages" / "1_Evidence.py"), default_timeout=60)
    view.query_params["claim"] = "P4-FC-ICU"
    view.run()
    assert not view.exception
    assert view.selectbox(key="inspector_filter_claim").value == "P4-FC-ICU"
    assert any(item.label == "Forecast validation results" for item in view.expander)
    view.button(key="inspector_reset").click().run()
    assert view.selectbox(key="inspector_filter_claim").value is None
    assert "claim" not in view.query_params
    view.text_input(key="inspector_filter_search").set_value("<script>alert(1)</script>").run()
    assert not view.exception and any("No published findings" in item.value for item in view.info)


def test_methodology_index_and_evidence_footer():
    view = AppTest.from_file(str(config.ROOT / "pages" / "2_Methodology.py"), default_timeout=60).run()
    assert not view.exception
    assert [item.label for item in view.expander] == [
        "Dataset overview", "Data preparation and validation", "Statistical methodology", "Aggregation methods",
        "CSI, HRI and REI formulas", "Predictive model evaluation", "Capacity Recovery Engine calculations",
        "Sustainability and procurement assumptions", "Null findings", "Project limitations", "Reproducibility",
    ]
    assert [item.value for item in view.caption].count(config.FOOTER) == 1


def test_card_values_and_evidence_links_escape_markup():
    html = card("<b>1</b>", "<img>", detail="<svg>", exact='" onclick="alert(1)')
    assert "<img>" not in html and "<svg>" not in html and "<b>1</b>" not in html
    assert '&quot; onclick=&quot;alert(1)' in html
    assert "%29" in claim_link("F-01)")
