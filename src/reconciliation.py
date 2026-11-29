from collections import Counter, defaultdict
import csv
from itertools import groupby
from math import isclose
from pathlib import Path
from statistics import correlation, fmean, median, quantiles

import numpy as np
import pyarrow.parquet as pq
from scipy.stats import rankdata

from .aggregation_labels import UNWEIGHTED_COUNTS, weighting_label
from .config import BASELINE, EXPECTED_SOURCE_ROWS, PERFORMANCE, SCHEMAS, SEED, SURGE_SENSITIVITY, SURGE_THRESHOLD, WORKFORCE
from .independent_models import MODEL_ATOL, MODEL_RTOL, verify_models
from .phase1c_sources import EvidenceSources, digest


WAIT = "elective_wait_weeks"
ICU = "icu_occupancy_pct"
ED = "ed_4hr_pct"
RESP = "respiratory_illness_pct"
SPEND = "health_spend_per_capita_usd"
STAY = "avg_length_of_stay_days"
READMIT = "readmission_30d_pct"
VACANCY = "vacancy_rate_pct"
BURNOUT = "burnout_index"


def compare(observed, expected, label) -> None:
    """Allow CSV serialization precision while requiring the asserted values and structure."""
    if isinstance(expected, dict):
        for key, value in expected.items():
            if key not in observed:
                raise ValueError(f"Reconciliation failed for {label}: missing {key}")
            compare(observed[key], value, f"{label}.{key}")
        return
    if isinstance(expected, list):
        if len(observed) != len(expected):
            raise ValueError(f"Reconciliation failed for {label}: different row count")
        for index, (row, value) in enumerate(zip(observed, expected, strict=True)):
            compare(row, value, f"{label}[{index}]")
        return
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        same = observed is not None and isclose(float(observed), expected, rel_tol=1e-11, abs_tol=1e-11)
    else:
        same = observed == expected
    if not same:
        raise ValueError(f"Reconciliation failed for {label}: expected {expected!r}, found {observed!r}")


def _read(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def _key(rows, columns):
    indexed = {tuple(row[column] for column in columns): row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError(f"Duplicate reconciliation key: {columns}")
    return indexed


def _scalar_rank(values):
    rank = [0.0] * len(values)
    first = 1
    for _, group in groupby(sorted(enumerate(values), key=lambda pair: pair[1]), key=lambda pair: pair[1]):
        ties = list(group)
        middle = first + (len(ties) - 1) / 2
        for index, _ in ties:
            rank[index] = middle
        first += len(ties)
    return rank


def _summaries(rows, dimensions, metrics, *, weighted=False):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[key] for key in dimensions)].append(row)
    summary = []
    for key, group in groups.items():
        result = dict(zip(dimensions, key, strict=True))
        for metric in metrics:
            if weighted:
                total = sum(row["population_thousands"] for row in group)
                result[metric] = sum(row[metric] * row["population_thousands"] for row in group) / total
            else:
                result[metric] = fmean(row[metric] for row in group)
        summary.append(result)
    return summary


def _raw_panels(raw, receipt):
    tables = {}
    for name in SCHEMAS:
        path = raw / name
        if digest(path) != receipt["sources"][name]["sha256"]:
            raise ValueError(f"Raw data differs from the validated snapshot: {name}")
        tables[name] = _read(path)
        compare(len(tables[name]), EXPECTED_SOURCE_ROWS[name], name)
    regions = {row["system_id"]: row for row in tables["health_system.csv"]}
    dates = {row["date_id"]: row for row in tables["date.csv"]}
    countries = {row["country_id"]: row for row in tables["country.csv"]}
    for table, metrics in (("fact_health_performance.csv", PERFORMANCE), ("workforce.csv", WORKFORCE)):
        for row in tables[table]:
            region, date, country = regions[row["system_id"]], dates[row["date_id"]], countries[row["country_id"]]
            compare(row["country_id"], region["country_id"], f"{table} country link")
            row["population_thousands"] = int(region["population_thousands"])
            row["area_type"] = region["area_type"]
            for key in ("year", "year_quarter", "pandemic_phase", "quarter_end_date", "quarter"):
                row[key] = date[key]
            for key in ("iso3", "country_name", "income_group", "who_region", "is_eu_member"):
                row[key] = country[key]
            row.update({metric: float(row[metric]) for metric in metrics})
    return tables["fact_health_performance.csv"], tables["workforce.csv"], countries


def _roundtrip(perf, staff, processed, sources):
    key_perf = ("perf_id",)
    key_year = ("system_id", "year")
    observed = sources.phase1a.data
    # Normalize identifying fields only. Numeric observations are compared to the raw CSVs.
    actual_perf = {str(row["perf_id"]): row for row in observed.quarterly}
    compare(len(actual_perf), len(perf), "Processed quarterly rows")
    for row in perf:
        saved = actual_perf[row[key_perf[0]]]
        compare(saved, {**{key: int(row[key]) for key in ("system_id", "country_id", "date_id", "population_thousands")},
                        "year_quarter": row["year_quarter"], "pandemic_phase": row["pandemic_phase"],
                        **{metric: row[metric] for metric in PERFORMANCE}}, f"Quarterly record {row['perf_id']}")

    years = _summaries(perf, key_year + ("iso3", "income_group", "population_thousands"), PERFORMANCE)
    actual_years = {(str(row["system_id"]), str(row["year"])): row for row in observed.annual}
    linked = {(str(row["system_id"]), str(row["year"])): row for row in observed.region_year}
    raw_staff = _key(staff, key_year)
    compare(len(actual_years), len(years), "Processed performance region-years")
    compare(len(linked), len(raw_staff), "Processed linked region-years")
    for row in years:
        key = (row["system_id"], row["year"])
        compare(actual_years[key], {metric: row[metric] for metric in PERFORMANCE}, f"Annual {key}")
        survey = raw_staff[key]
        compare(linked[key], {**{metric: survey[metric] for metric in WORKFORCE},
                              **{metric: row[metric] for metric in PERFORMANCE},
                              "survey_quarter_end_date": survey["quarter_end_date"],
                              "survey_year": int(survey["survey_year"])}, f"Workforce and performance {key}")

    for file, metrics in (("quarterly_performance", PERFORMANCE), ("annual_performance", PERFORMANCE),
                          ("annual_workforce_performance", PERFORMANCE | WORKFORCE),
                          ("country_benchmark", PERFORMANCE | WORKFORCE)):
        schema = pq.read_schema(processed / f"{file}.parquet")
        for name, unit in metrics.items():
            compare(schema.field(name).metadata[b"unit"].decode(), unit, f"{file}.{name} unit")
    return years


def _country_checks(years, perf, staff, sources):
    national = _summaries(years, ("iso3", "year", "income_group"), PERFORMANCE, weighted=True)
    by_staff = _key(_summaries(staff, ("iso3", "year"), WORKFORCE, weighted=True), ("iso3", "year"))
    for row in national:
        row.update(by_staff[(row["iso3"], row["year"])])
    source_benchmark = {(row["iso3"], str(row["year"])): row
                        for row in sources.phase1a.country_year.to_dict("records")}
    compare(len(source_benchmark), len(national), "Country-year benchmark rows")
    for row in national:
        key = (row["iso3"], row["year"])
        compare(source_benchmark[key], {metric: row[metric] for metric in PERFORMANCE | WORKFORCE},
                f"Country-year {key}")
    benchmark = _key(national, ("iso3", "year"))
    country_quarter = _summaries(perf, ("iso3", "year_quarter", "pandemic_phase"), PERFORMANCE, weighted=True)
    observed_q = _key(sources.tables["country_quarter"].to_dict("records"), ("iso3", "year_quarter"))
    compare(len(observed_q), len(country_quarter), "Phase 1B country-quarter rows")
    for row in country_quarter:
        key = (row["iso3"], row["year_quarter"])
        compare(observed_q[key], {metric: row[metric] for metric in PERFORMANCE}, f"Phase 1B country-quarter {key}")
    observed_y = {(row["iso3"], str(row["year"])): row
                  for row in sources.tables["country_annual_overview"].to_dict("records")}
    compare(len(observed_y), len(national), "Phase 1B country-year rows")
    for key, row in benchmark.items():
        compare(observed_y[key], {metric: row[metric] for metric in set(observed_y[key]) & (PERFORMANCE | WORKFORCE).keys()},
                f"Phase 1B country-year {key}")
    return national, country_quarter


def _acute_wait_checks(national, country_quarter, perf):
    phases = {row["pandemic_phase"]: row for row in _summaries(country_quarter, ("pandemic_phase",), (ICU, RESP))}
    pre, acute = phases[BASELINE][ICU], phases["Acute Pandemic"][ICU]
    quarterly = _summaries(country_quarter, ("year_quarter", "pandemic_phase"), (ICU, ED, RESP, WAIT))
    icu_peak = max(quarterly, key=lambda row: row[ICU])
    ed_trough = min(quarterly, key=lambda row: row[ED])
    wait_peak = max(quarterly, key=lambda row: row[WAIT])
    base_ed = fmean(row[ED] for row in quarterly if row["pandemic_phase"] == BASELINE)
    resp_baseline = phases[BASELINE][RESP]
    first_resp = min((r["year_quarter"] for r in quarterly if r["pandemic_phase"] in ("Recovery", "Post-Pandemic")
                     and r[RESP] <= resp_baseline), default=None)
    waits = _key(national, ("iso3", "year"))
    iso = {row["iso3"] for row in national}
    years = ("2019", "2021", "2024")
    wait_average = {year: fmean(waits[(code, year)][WAIT] for code in iso) for year in years}
    rises = [waits[(code, "2021")][WAIT] - waits[(code, "2019")][WAIT] for code in iso]
    midpoint = median(rises)
    acute_values = [r[ICU] for r in perf if r["pandemic_phase"] == "Acute Pandemic"]
    surge_count = sum(value > SURGE_THRESHOLD for value in acute_values)
    expected = {
        "F-02": {"pre_pct": pre, "acute_pct": acute, "change_pp": acute-pre},
        "F-03": {"quarter": ed_trough["year_quarter"], "pct": ed_trough[ED], "delta_to_pre_pp": ed_trough[ED]-base_ed},
        "F-04": {"first_return_quarter": first_resp, "phase_means_pct": {phase: row[RESP] for phase, row in phases.items()}},
        "F-05": {**{f"{year}_weeks": amount for year, amount in wait_average.items()},
                 "change_2019_2021_weeks": wait_average["2021"] - wait_average["2019"],
                 "above_2019_in_2024": sum(waits[(code, "2024")][WAIT] > waits[(code, "2019")][WAIT] for code in iso)},
        "F-06": {"median_change_weeks": midpoint, "countries_within_tolerance_weeks": {
            str(tol): sum(abs(change-midpoint) <= tol for change in rises) for tol in (0.5, 1, 2)
        }},
        "F-31": {"acute_count": surge_count, "acute_n": len(acute_values), "acute_share": surge_count/len(acute_values)},
    }
    for code in ("SWE", "NOR", "DNK", "FIN", "DEU"):
        recovery = {r["year_quarter"]: r[WAIT] for r in country_quarter if r["iso3"] == code}
        expected.setdefault("F-07", {})[code] = {
            "2022_Q1_weeks": recovery["2022 Q1"], "2024_Q4_weeks": recovery["2024 Q4"],
        }
    return expected, (icu_peak, ed_trough, wait_peak)


def _workforce_and_peers(national, staff, years, extrema):
    survey_by_year = _summaries(national, ("year",), (BURNOUT, VACANCY))
    burnout = max(survey_by_year, key=lambda row: row[BURNOUT])
    vacancy = max(survey_by_year, key=lambda row: row[VACANCY])
    icu, ed, wait = extrema
    ordinal = lambda label: 4*int(label[:4]) + int(label[-1])
    peak_label = icu["year_quarter"]
    timeline = [
        ("ICU occupancy peak", peak_label),
        ("ED four-hour trough", ed["year_quarter"]),
        ("Burnout survey peak", f"{burnout['year']} Q4"),
        ("Vacancy survey peak", f"{vacancy['year']} Q4"),
        ("Elective wait peak", wait["year_quarter"]),
    ]
    timing = [{"signal": label, "period": period, "quarters_from_icu_peak": ordinal(period)-ordinal(peak_label)}
              for label, period in timeline]
    vacancies, burnout_raw = [row[VACANCY] for row in staff], [row[BURNOUT] for row in staff]
    latest_stays = [row for row in years if row["year"] == "2024"]
    latest_countries = [row for row in national if row["year"] == "2024"]
    income = {row["iso3"]: row["income_group"] for row in latest_countries}
    above_stay = above_both = 0
    for row in latest_stays:
        peers = [p for p in latest_countries if p["iso3"] != row["iso3"] and p["income_group"] == income[row["iso3"]]]
        longer = row[STAY] > fmean(p[STAY] for p in peers)
        above_stay += longer
        above_both += longer and row[READMIT] > fmean(p[READMIT] for p in peers)
    return {
        "F-12": {"peak_year": int(burnout["year"]), "points": burnout[BURNOUT]},
        "F-13": {"Pearson": correlation(vacancies, burnout_raw),
                 "Spearman": correlation(_scalar_rank(vacancies), _scalar_rank(burnout_raw))},
        "PB-07": {"vacancy_peak_pct": vacancy[VACANCY], "vacancy_peak_year": int(vacancy["year"])},
        "PB-08": {"year": 2024, "above_length_of_stay": above_stay, "above_both": above_both, "regions": len(latest_stays)},
        "PB-09": {"peak_wait_weeks": wait[WAIT], "timing": timing},
    }


def _spending_and_disease(national, countries):
    info = {row["iso3"]: row for row in countries.values()}
    uk = [row for row in national if row["iso3"] == "GBR"]
    eu = [row for row in national if info[row["iso3"]]["is_eu_member"] == "TRUE"]
    uk_spend, eu_spend = fmean(row[SPEND] for row in uk), fmean(row[SPEND] for row in eu)
    results = {"F-10": {"uk_spend_usd": uk_spend, "eu_spend_usd": eu_spend, "spend_gap_usd": uk_spend-eu_spend}}
    high = [row for row in national if row["iso3"] != "GBR" and info[row["iso3"]]["income_group"] == "High income"]
    def burnout_change(rows):
        return fmean(row[BURNOUT] for row in rows if row["year"] == "2024") - fmean(
            row[BURNOUT] for row in rows if row["year"] == "2022"
        )
    results["F-15"] = {"change_2022_to_2024_points": {
        "United Kingdom": burnout_change(uk), "Other high-income countries": burnout_change(high),
    }}
    cuts = (("F-16", "who_region", "cardiovascular_prevalence_pct"),
            ("F-17", "who_region", "diabetes_prevalence_pct"),
            ("F-18", "income_group", "cancer_incidence_per_100k"))
    for key, group, metric in cuts:
        rows = [dict(row, peer=info[row["iso3"]][group]) for row in national]
        if key == "F-18":
            rows = [row for row in rows if row["peer"] in ("High income", "Low income")]
        by_peer = _key(_summaries(rows, ("peer", "year"), (metric,)), ("peer", "year"))
        results[key] = {peer: by_peer[(peer, "2024")][metric] - by_peer[(peer, "2018")][metric]
                        for peer in {row["peer"] for row in rows}}
    return results


def _other_measured_claims(perf, staff, national, country_quarter, countries, sources, established):
    expected = {"F-01": EXPECTED_SOURCE_ROWS, "F-32": established["PB-09"]["timing"][:4]}
    idx = _key(national, ("iso3", "year"))
    eu = [row["iso3"] for row in countries.values() if row["is_eu_member"] == "TRUE"]
    series = {key: [] for key in ("F-08", "F-09", "F-11", "F-14")}
    for year in sorted({row["year"] for row in national}):
        uk = idx["GBR", year]
        peers = {metric: fmean(idx[code, year][metric] for code in eu) for metric in (WAIT, SPEND, VACANCY)}
        series["F-08"].append(dict(year=int(year), uk_wait_weeks=uk[WAIT],
                                   uk_wait_vs_2019_weeks=uk[WAIT] - idx["GBR", "2019"][WAIT]))
        for key, metric, label, gap in (("F-09", WAIT, "wait_weeks", "wait_gap_weeks"),
                                        ("F-11", SPEND, "spend_usd", "spend_gap_usd"),
                                        ("F-14", VACANCY, "vacancy_pct", "vacancy_gap_pp")):
            series[key].append({"year": int(year), f"uk_{label}": uk[metric], f"eu_{label}": peers[metric],
                                gap: uk[metric]-peers[metric]})
    expected.update(series)
    current = [row for row in national if row["year"] == "2024"]
    expected["F-36"] = {"bed_days_per_100_stays_proxy": 100*fmean(row[STAY] for row in current),
                        "readmission_pct": fmean(row[READMIT] for row in current)}
    spending = _summaries(national, ("iso3", "income_group"), (SPEND,))
    country_names = {row["iso3"]: row["country_name"] for row in countries.values()}
    for row in spending:
        row.update(country_name=country_names[row["iso3"]], spend_latest_annualized_usd=idx[row["iso3"], "2024"][SPEND])
    expected["PB-06"] = {"lowest": min(spending, key=lambda row: row[SPEND]),
                        "highest": max(spending, key=lambda row: row[SPEND])}
    established["PB-07"]["staffing_change_per_1000"] = {
        metric: fmean(row[metric] for row in current) - fmean(row[metric] for row in national if row["year"] == "2018")
        for metric in ("doctors_per_1000", "nurses_per_1000")
    }

    phase = _key(_summaries(country_quarter, ("iso3", "pandemic_phase"), (ICU,)), ("iso3", "pandemic_phase"))
    phase.update({("ALL", row["pandemic_phase"]): row for row in _summaries(country_quarter, ("pandemic_phase",), (ICU,))})
    icu_recovery, recovery_ranking = {}, {}
    for code in (*country_names, "ALL"):
        pre, acute, post = [phase[code, name][ICU] for name in (BASELINE, "Acute Pandemic", "Post-Pandemic")]
        icu_recovery[code] = {"iso3": code, "pre_icu_pct": pre, "acute_icu_pct": acute, "post_icu_pct": post,
                              "acute_increase_pp": acute-pre, "acute_to_post_reduction_pp": acute-post,
                              "post_gap_to_pre_pp": post-pre,
                              "acute_increase_closed_pct": 100*(acute-post)/(acute-pre) if acute > pre else None}
        if code == "ALL":
            continue
        baseline, peak, final = [idx[code, year][WAIT] for year in ("2019", "2021", "2024")]
        gap = final-baseline
        if final <= baseline:
            status = "Full recovery"
        elif peak <= baseline or final >= peak:
            status = "No recovery"
        else:
            status = "Near recovery" if gap <= 1 else "Partial recovery"
        recovery_ranking[code] = {"iso3": code, "country_name": country_names[code], "recovery_gap_weeks": gap,
                                  "increase_reversed_pct": 100*(peak-final)/(peak-baseline) if peak > baseline else None,
                                  "recovery_status": status}
    steepest = max(country_names, key=lambda code: icu_recovery[code]["acute_increase_pp"])
    expected["PB-03"] = {"mean": icu_recovery["ALL"], "largest_country_increase": icu_recovery[steepest]}
    ranks = sorted((row for row in recovery_ranking.values() if row["increase_reversed_pct"] is not None),
                   key=lambda row: row["increase_reversed_pct"])
    expected["PB-04"] = {"status_counts": dict(Counter(r["recovery_status"] for r in recovery_ranking.values())),
                         "strongest": ranks[-1], "weakest": ranks[0]}
    for row in sources.tables["elective_recovery_rank"].to_dict("records"):
        compare(row, recovery_ranking[row["iso3"]], f"Elective recovery classification {row['iso3']}")
    acute_values = [row[ICU] for row in perf if row["pandemic_phase"] == "Acute Pandemic"]
    expected["PB-05"] = [{"threshold_pct": threshold, "pandemic_phase": "Acute Pandemic",
                          "surge_observations": sum(value > threshold for value in acute_values),
                          "valid_observations": len(acute_values),
                          "surge_proportion": sum(value > threshold for value in acute_values)/len(acute_values)}
                         for threshold in sorted(SURGE_SENSITIVITY)]

    flags = Counter()
    for rows, period, metrics in ((perf, "year_quarter", PERFORMANCE), (staff, "year", WORKFORCE)):
        groups = defaultdict(list)
        for row in rows:
            groups[row["income_group"], row[period]].append(row)
        for peers in groups.values():
            for metric in metrics:
                values = [row[metric] for row in peers]
                if len(values) >= 4:
                    lower, _, upper = quantiles(values, n=4, method="inclusive")
                    if upper > lower:
                        flags[metric] += sum(v < lower-1.5*(upper-lower) or v > upper+1.5*(upper-lower) for v in values)
    metric, count = flags.most_common(1)[0]
    compare(dict(flags), sources.phase1a.receipt["outliers"]["by_metric"], "All outlier metric counts")
    expected["PB-01"] = {"flags": sum(flags.values()), "largest_metric": metric, "largest_metric_flags": count,
                         "rows_removed": 0}
    surveys = {(row["system_id"], int(row["year"])) for row in staff}
    quarters = {(row["system_id"], int(row["year"])*4+int(row["quarter"])) for row in perf}
    eligible = [row for row in perf if (row["system_id"], int(row["year"])-1) in surveys and
                all((row["system_id"], int(row["year"])*4+int(row["quarter"])-lag) in quarters for lag in range(1, 5))]
    expected["PB-02"] = {"eligible": len(eligible), "excluded": len(perf)-len(eligible),
                         "first_quarter": min(row["year_quarter"] for row in eligible),
                         "last_quarter": max(row["year_quarter"] for row in eligible)}
    return expected


def _verify_correlation_intervals(staff, sources):
    regions = defaultdict(list)
    for row in sorted(staff, key=lambda row: (int(row["system_id"]), row["year"])):
        regions[row["system_id"]].append((row[VACANCY], row[BURNOUT]))
    blocks = list(regions.values())
    draws = np.random.default_rng(SEED).integers(len(blocks), size=(499, len(blocks)))
    estimates = []
    for draw in draws:
        x, y = np.concatenate([blocks[key] for key in draw]).T
        estimates.append((correlation(x, y), correlation(rankdata(x), rankdata(y))))
    bounds = np.quantile(estimates, [.025, .975], axis=0).T.tolist()
    for method, interval in zip(("Pearson", "Spearman"), bounds, strict=True):
        compare(sources.provisional["F-13"]["confidence_interval"][method], interval, f"F-13 {method} bootstrap")


def _verify_model_claims(sources, supported_lags):
    claims, tables = sources.provisional, sources.tables
    primary = tables["controlled_estimates"].query(
        "income_group == 'All countries' and specification == 'Full adjustment' and cluster == 'system_id'"
    ).to_dict("records")
    lookup = {(row["outcome"], row["term"]): row for row in primary}
    subset_fields = ("outcome", "term", "coefficient", "ci_low", "ci_high", "n")
    null = [{key: row[key] for key in subset_fields} for row in primary if
            row["term"] in {"log2_spend", "beds_per_1000", VACANCY, BURNOUT} and row["ci_low"] <= 0 <= row["ci_high"]]
    basic, = tables["controlled_estimates"].query(
        "income_group == 'All countries' and specification == 'Basic adjustment' and outcome == @STAY and term == 'log2_spend'"
    ).to_dict("records")
    full = lookup[STAY, "log2_spend"]
    lags = tables["lagged_operational_associations"]
    lag, = lags[(lags["outcome"] == ED) & (lags["lag"] == 1)].to_dict("records")
    diagnostics = tables["null_diagnostics"]
    area = diagnostics[diagnostics["question"] == "Area type"]
    stable = diagnostics[(diagnostics["question"] == "Calendar quarter") & (diagnostics["cut"] != "All quarters")]
    repeated = stable[stable["p_holm"] < .05].groupby("outcome")["cut"].nunique().ge(2).sum()
    bed, doctor = diagnostics.iloc[-2:].to_dict("records")
    payloads = {
        "F-28": [{key: row[key] for key in (*subset_fields, "clusters")} for row in primary],
        "F-29": null,
        "F-37": {"basic_days": basic["coefficient"], "full_days": full["coefficient"],
                 "change_days": full["coefficient"]-basic["coefficient"]},
        "PB-10": {"spending_ed": lookup[ED, "log2_spend"], "beds_stay": lookup[STAY, "beds_per_1000"]},
        "PB-11": lookup[ED, RESP],
        "PB-12": {"primary": lag, "adjusted_p_below_0_05": supported_lags, "lag_tests": len(lags)},
        "PB-13": {"area_signals": int((area["p_holm"] < .05).sum()), "area_outcomes": len(area),
                  "repeatable_calendar_signals": int(repeated), "stable_period_outcomes": stable["outcome"].nunique(),
                  "beds_readmissions": {k: v for k, v in bed.items() if isinstance(v, str) or np.isfinite(v)},
                  "doctors_burnout": {k: v for k, v in doctor.items() if isinstance(v, str) or np.isfinite(v)}},
    }
    interval = lambda row: [row["ci_low"], row["ci_high"]]
    intervals = {"F-28": interval(lookup[WAIT, VACANCY]), "F-29": interval(null[0]) if null else None,
                 "F-37": {"basic": interval(basic), "full": interval(full)},
                 "PB-10": {"ED per spending doubling": interval(lookup[ED, "log2_spend"]),
                           "stay per bed": interval(lookup[STAY, "beds_per_1000"])},
                 "PB-11": interval(lookup[ED, RESP]), "PB-12": interval(lag),
                 "PB-13": {"beds": interval(bed), "doctors": interval(doctor)}}
    for key, values in payloads.items():
        compare(claims[key]["calculated_value"], values, key)
        compare(claims[key]["confidence_interval"], intervals[key], f"{key} confidence interval")
    return sorted(payloads)


def reconcile(raw: Path, processed: Path, sources: EvidenceSources) -> dict:
    perf, staff, countries = _raw_panels(raw, sources.phase1a.receipt)
    years = _roundtrip(perf, staff, processed, sources)
    national, country_quarter = _country_checks(years, perf, staff, sources)
    expected, extrema = _acute_wait_checks(national, country_quarter, perf)
    expected.update(_workforce_and_peers(national, staff, years, extrema))
    expected.update(_spending_and_disease(national, countries))
    expected.update(_other_measured_claims(perf, staff, national, country_quarter, countries, sources, expected))
    for key, calculated in expected.items():
        compare(sources.provisional[key]["calculated_value"], calculated, key)

    _verify_correlation_intervals(staff, sources)
    model_checks = verify_models(perf, years, staff, sources)
    refitted = _verify_model_claims(sources, model_checks["holm_supported_lags"])
    compare(sorted([*expected, *refitted]), sorted(sources.provisional), "Complete independent claim coverage")
    for claim_id, claim in sources.provisional.items():
        label = UNWEIGHTED_COUNTS if claim_id in {"PB-01", "PB-02"} else weighting_label(claim["aggregation_method"])
        compare(claim["weighting_label"], label, f"{claim_id} weighting")
    correlation_table = _key(sources.tables["vacancy_burnout_correlations"].to_dict("records"), ("method",))
    for method, row in sources.provisional["F-13"]["confidence_interval"].items():
        compare(row, [correlation_table[(method,)]["ci_low"], correlation_table[(method,)]["ci_high"]],
                f"F-13 {method} interval")

    return {
        "status": "Passed", "tolerance": {"relative": 1e-11, "absolute": 1e-11},
        "raw_performance_rows_compared": len(perf), "raw_workforce_rows_compared": len(staff),
        "region_years_compared": len(years), "country_years_compared": len(national),
        "country_quarters_compared": len(country_quarter),
        "independently_recomputed_claims": sorted(expected),
        "independently_refitted_claims": refitted,
        "model_rows_checked": model_checks,
        "model_tolerance": {"relative": MODEL_RTOL, "absolute": MODEL_ATOL},
        "model_records_cross_checked": [*refitted, "F-13 confidence intervals"],
    }
