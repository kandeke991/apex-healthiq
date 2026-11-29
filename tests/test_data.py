import csv
from collections import Counter
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from src.brief import NS, brief_markdown
from src.config import DOCS, RAW
from src.data import ORIGINAL_HASHES, load_data, weighted_means


def raw_rows(name, raw=RAW):
    with (raw / name).open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data()

    def test_source_hashes_and_fact_grains(self):
        self.assertEqual(self.data.raw_hashes, ORIGINAL_HASHES)
        for name, count in self.data.row_counts.items():
            self.assertEqual(count, len(raw_rows(name)))
        quarter_grain = {(r["system_id"], r["date_id"]) for r in raw_rows("fact_health_performance.csv")}
        staff_grain = {(r["system_id"], r["survey_year"]) for r in raw_rows("workforce.csv")}
        self.assertEqual(len(self.data.quarterly), len(quarter_grain))
        self.assertEqual(len(self.data.region_year), len(staff_grain))

    def test_phase_assignment_and_strict_icu_threshold(self):
        expected = {"Pre-Pandemic": 9, "Acute Pandemic": 6, "Recovery": 5, "Post-Pandemic": 8}
        self.assertEqual(Counter(row["pandemic_phase"] for row in self.data.dates), expected)
        raw = raw_rows("fact_health_performance.csv")
        self.assertEqual(sum(row["icu_surge"] for row in self.data.quarterly),
                         sum(float(r["icu_occupancy_pct"]) > 85 for r in raw))

    def test_annual_performance_uses_four_quarters_and_one_staff_survey(self):
        dates = {r["date_id"] for r in raw_rows("date.csv") if r["year"] == "2021"}
        waits = [float(r["elective_wait_weeks"]) for r in raw_rows("fact_health_performance.csv")
                 if r["system_id"] == "1" and r["date_id"] in dates]
        burnout, = [float(r["burnout_index"]) for r in raw_rows("workforce.csv")
                    if r["system_id"] == "1" and r["survey_year"] == "2021"]
        row, = [row for row in self.data.region_year if row["system_id"] == 1 and row["year"] == 2021]
        self.assertEqual(len(waits), 4)
        self.assertAlmostEqual(row["elective_wait_weeks"], sum(waits) / 4)
        self.assertAlmostEqual(row["burnout_index"], burnout)

    def test_weighting_uses_metric_specific_denominators(self):
        rows = [
            {"peer": "A", "population_thousands": 1, "wait": 4.0, "spend": None},
            {"peer": "A", "population_thousands": 3, "wait": 8.0, "spend": 900.0},
            {"peer": "B", "population_thousands": 2, "wait": None, "spend": None},
        ]
        result = {row["peer"]: row for row in weighted_means(rows, ["peer"], ["wait", "spend"])}
        self.assertAlmostEqual(result["A"]["wait"], (4 + 3 * 8) / 4)
        self.assertEqual(result["A"]["spend"], 900.0)
        self.assertIsNone(result["B"]["spend"])

    def test_duplicate_or_mismatched_fact_is_rejected(self):
        for mutation, message in (("duplicate", "Duplicate region-quarter"),
                                  ("country", "region-country mismatch")):
            with self.subTest(mutation=mutation), TemporaryDirectory() as directory:
                raw = Path(directory) / "raw"
                copytree(RAW, raw)
                file = raw / "fact_health_performance.csv"
                rows = raw_rows(file.name, raw)
                if mutation == "duplicate":
                    rows[1]["date_id"] = rows[0]["date_id"]
                else:
                    rows[0]["country_id"] = "2"
                with file.open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
                with self.assertRaisesRegex(ValueError, message):
                    load_data(raw)

    def test_converted_brief_contains_every_source_paragraph_in_order(self):
        source = DOCS / "CHALLENGE_BRIEF.docx"
        output = brief_markdown(source)
        with ZipFile(source) as archive:
            doc = ET.fromstring(archive.read("word/document.xml"))
        paragraphs = ["".join(t.text or "" for t in p.findall(".//w:t", NS)).strip()
                      for p in doc.findall(".//w:body/w:p", NS)]
        cursor = 0
        for paragraph in filter(None, paragraphs):
            cursor = output.index(paragraph, cursor) + len(paragraph)
