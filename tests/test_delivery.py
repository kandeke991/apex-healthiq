import csv
from dataclasses import fields
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from src.data import ORIGINAL_HASHES
from src.evidence import Claim
from src.legacy_phase1 import run
from src.reporting import EXECUTIVE_IDS


class DeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.output = Path(temp.name) / "primary"
        cls.summary = run(cls.output)
        cls.ledger = json.loads((cls.output / "claim_ledger.json").read_text(encoding="utf-8"))
        cls.findings = json.loads((cls.output / "findings.json").read_text(encoding="utf-8"))

    def test_ledger_formats_and_findings_agree(self):
        with (self.output / "claim_ledger.csv").open(newline="", encoding="utf-8-sig") as stream:
            ledger_rows = list(csv.DictReader(stream))
        with (self.output / "findings.csv").open(newline="", encoding="utf-8-sig") as stream:
            finding_rows = list(csv.DictReader(stream))
        self.assertEqual(self.summary["findings"], len(ledger_rows))
        self.assertEqual(len(self.findings), len(finding_rows))
        for csv_row, json_row, claim, finding_csv in zip(ledger_rows, self.ledger, self.findings, finding_rows, strict=True):
            self.assertEqual(set(csv_row), {field.name for field in fields(Claim)})
            self.assertEqual(csv_row["claim_id"], json_row["claim_id"])
            self.assertEqual(claim["claim_id"], json_row["claim_id"])
            self.assertEqual(finding_csv["claim_id"], json_row["claim_id"])
            self.assertEqual(int(csv_row["n"]), json_row["n"])
            self.assertEqual(json.loads(csv_row["calculated_value"]) if isinstance(json_row["calculated_value"], (dict, list))
                             else float(csv_row["calculated_value"]), json_row["calculated_value"])
            self.assertEqual(json.loads(csv_row["confidence_interval"]), json_row["confidence_interval"])
        receipt = json.loads((self.output / "validation.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["raw_sha256"], ORIGINAL_HASHES)

    def test_brief_checklist_links_and_explicit_measurement_gaps(self):
        ids = {claim["claim_id"] for claim in self.ledger}
        with (self.output / "brief_checklist.csv").open(newline="", encoding="utf-8-sig") as stream:
            checklist = list(csv.DictReader(stream))
        self.assertEqual(len(checklist), self.summary["checklist"])
        for row in checklist:
            self.assertTrue(set(row["finding_id"].split(" | ")) <= ids)
            if row["completion_status"] != "Complete":
                self.assertTrue(row["incomplete_reason"])
        self.assertEqual({row["requirement_id"] for row in checklist if row["completion_status"] == "Partial"},
                         {"BR-21", "BR-22", "BR-23"})

    def test_report_and_presentation_consume_same_executive_findings(self):
        report = (self.output / "analytical_report.md").read_text(encoding="utf-8")
        slides = (self.output / "board_briefing.html").read_text(encoding="utf-8")
        from html import escape
        for claim in self.findings:
            if claim["claim_id"] in EXECUTIVE_IDS:
                description = claim["finding_description"]
                self.assertIn(description, report)
                self.assertIn(escape(description), slides)

    def test_reproduction_yields_identical_core_artifacts(self):
        rerun = self.output.parent / "rerun"
        self.assertEqual(run(rerun), self.summary)
        for name in ("findings.json", "claim_ledger.csv", "claim_ledger.json", "analytical_report.md", "board_briefing.html"):
            self.assertEqual((rerun / name).read_bytes(), (self.output / name).read_bytes(), name)

