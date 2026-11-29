from collections import defaultdict
from math import fsum, sqrt
from statistics import mean
import unittest

import numpy as np

from src.analysis import BURNOUT, ED, ICU, VACANCY, WAIT
from src.data import load_data
from src.forecast import forecast_features
from src.indices import _standardize
from src.models import CONTROLLED, SPENDING
from src.scenario import Assumptions, simulate
from src.study import build_study
from test_data import raw_rows


class AnalyticalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data()
        cls.study = build_study(cls.data)
        cls.claims = {claim.claim_id: claim for claim in cls.study.claims}
        cls.perf = raw_rows("fact_health_performance.csv")
        cls.dates = {row["date_id"]: row for row in raw_rows("date.csv")}
        cls.population = {row["system_id"]: int(row["population_thousands"])
                          for row in raw_rows("health_system.csv")}

    def _aggregate(self, key, metric):
        numerators, denominators = defaultdict(list), defaultdict(list)
        for row in self.perf:
            label = key(self.dates[row["date_id"]]), row["country_id"]
            weight = self.population[row["system_id"]]
            numerators[label].append(float(row[metric]) * weight)
            denominators[label].append(weight)
        grouped = defaultdict(list)
        for label in numerators:
            grouped[label[0]].append(fsum(numerators[label]) / sum(denominators[label]))
        return {key: mean(values) for key, values in grouped.items()}

    def test_icu_and_ed_headlines_recomputed_from_raw(self):
        icu = self._aggregate(lambda row: row["pandemic_phase"], ICU)
        claim = self.claims["F-02"].calculated_value
        self.assertAlmostEqual(claim["pre_pct"], icu["Pre-Pandemic"])
        self.assertAlmostEqual(claim["change_pp"], icu["Acute Pandemic"] - icu["Pre-Pandemic"])
        ed = self._aggregate(lambda row: row["year_quarter"], ED)
        trough = min(ed, key=ed.get)
        self.assertEqual(self.claims["F-03"].calculated_value["quarter"], trough)
        self.assertAlmostEqual(self.claims["F-03"].calculated_value["pct"], ed[trough])

    def test_wait_aggregations_and_uk_annual_baseline(self):
        annual = self._aggregate(lambda row: row["year"], WAIT)
        headline = self.claims["F-05"].calculated_value
        for year in ("2019", "2021", "2024"):
            self.assertAlmostEqual(headline[f"{year}_weeks"], annual[year])
        uk = defaultdict(list)
        for row in self.perf:
            if row["country_id"] == "1":
                uk[self.dates[row["date_id"]]["year"]].append(
                    (float(row[WAIT]), self.population[row["system_id"]]),
                )
        changes = self.claims["F-08"].calculated_value
        average = lambda year: fsum(x * w for x, w in uk[year]) / sum(w for _, w in uk[year])
        self.assertAlmostEqual(changes[-1]["uk_wait_vs_2019_weeks"], average("2024") - average("2019"))

    def test_surge_counts_proportions_and_alternatives(self):
        ids = {row["iso3"]: row["country_id"] for row in raw_rows("country.csv")}
        grouped = defaultdict(list)
        for row in self.perf:
            phase = self.dates[row["date_id"]]["pandemic_phase"]
            grouped[row["country_id"], phase].append(float(row[ICU]))
        table = self.study.tables["icu_surge"]
        self.assertEqual(len(table), len(grouped) * 3)
        for row in table.itertuples(index=False):
            observed = grouped[ids[row.iso3], row.pandemic_phase]
            count = sum(value > row.threshold_pct for value in observed)
            self.assertEqual(row.surge_observations, count)
            self.assertAlmostEqual(row.surge_proportion, count / len(observed))

    def test_raw_pearson_and_bootstrap_metadata(self):
        pairs = [(float(row[VACANCY]), float(row[BURNOUT])) for row in raw_rows("workforce.csv")]
        avg_x, avg_y = mean(x for x, _ in pairs), mean(y for _, y in pairs)
        centered = [(x - avg_x, y - avg_y) for x, y in pairs]
        corr = fsum(x * y for x, y in centered) / sqrt(fsum(x*x for x, _ in centered) * fsum(y*y for _, y in centered))
        claim = self.claims["F-13"]
        self.assertAlmostEqual(claim.calculated_value["Pearson"], corr)
        lower, upper = claim.confidence_interval["Pearson"]
        self.assertLess(lower, upper)
        self.assertEqual(claim.n, len(pairs))

    def test_controlled_vacancy_effect_recomputed_with_independent_design(self):
        rows = self.data.region_year
        countries = sorted({row["country_id"] for row in rows})[1:]
        years = sorted({row["year"] for row in rows})[1:]
        design = [[1.0, *(np.log2(row["health_spend_per_capita_usd"]) if key == SPENDING else row[key]
                          for key in CONTROLLED),
                   *(row["country_id"] == code for code in countries),
                   *(row["year"] == year for year in years)] for row in rows]
        coefficients = np.linalg.lstsq(design, [row[WAIT] for row in rows], rcond=None)[0]
        result, = [row for row in self.claims["F-28"].calculated_value
                   if row["outcome"] == WAIT and row["term"] == VACANCY]
        self.assertAlmostEqual(result["coefficient"], coefficients[1 + CONTROLLED.index(VACANCY)], places=7)
        self.assertEqual(result["clusters"], len({row["system_id"] for row in rows}))
        self.assertLess(result["ci_low"], result["ci_high"])

    def test_forecast_no_future_survey_and_recomputed_holdout_error(self):
        panel = forecast_features(self.data)
        for row in panel.itertuples(index=False):
            self.assertLess(row.forecast_origin, row.year_quarter)
            self.assertEqual(row.survey_year, row.year - 1)
        actual = self.study.tables["forecast_backtest"]
        self.assertTrue(actual["year_quarter"].str.startswith("2024").all())
        forecast_claim = self.claims["F-34"].calculated_value
        errors = [abs(a - b) for a, b in zip(actual[WAIT], actual["forecast_weeks"], strict=True)]
        self.assertAlmostEqual(forecast_claim["test"]["mae_weeks"], mean(errors))
        self.assertAlmostEqual(forecast_claim["test"]["rmse_weeks"], sqrt(mean(e*e for e in errors)))

    def test_index_formula_sensitivity_and_missing_scale(self):
        import pandas as pd

        flat = pd.DataFrame({"metric": [1.0, 1.0]})
        self.assertTrue(_standardize(flat, flat).isna().all().all())
        scores = self.study.tables["index_scores"]
        primary = scores[scores["weights"] == "Primary"]
        self.assertEqual(len(primary), 32)
        country = primary.loc[primary["iso3"] == "GBR"].iloc[0]
        self.assertAlmostEqual(country["recovery"], 100 * (1 - country["post_gap_to_baseline"] / country["acute_shock"]))
        stability = self.study.tables["index_rank_stability"]
        self.assertTrue(stability["spearman_rho"].between(-1, 1).all())
        self.assertTrue((stability["index"] == "efficiency").sum() >= 8)

    def test_scenario_stock_balance_and_donor_safety(self):
        a = Assumptions()
        default = simulate(a, 0)
        transfer = simulate(a, 50)
        self.assertEqual(default["receiver_stockout_days"], 4 - 20 // 10)
        self.assertEqual(default["expired_packs"], 95 - 7 * 5)
        self.assertEqual(transfer["expired_packs"], 95 - 7 * 5 - 50)
        self.assertAlmostEqual(transfer["discarded_pack_mass_kg"], (95 - 7 * 5 - 50) * a.gross_kg_per_pack)
        self.assertEqual((transfer["receiver_stockout_days"], transfer["donor_stockout_days"]), (0, 0))
        with self.assertRaisesRegex(ValueError, "reserve"):
            simulate(Assumptions(donor_durable_stock=20), 50)
