import numpy as np
import pandas as pd

from .config import BASELINE, PHASES, SURGE_SENSITIVITY, SURGE_THRESHOLD
from .data import PERFORMANCE, PreparedData, weighted_means
from .evidence import COUNTRY_AGG, PERIOD, PERF_SOURCE, REGION_AGG, STAFF_SOURCE, Study


WAIT = "elective_wait_weeks"
ICU = "icu_occupancy_pct"
ED = "ed_4hr_pct"
RESP = "respiratory_illness_pct"
SPEND = "health_spend_per_capita_usd"
BURNOUT = "burnout_index"
VACANCY = "vacancy_rate_pct"
COUNTRY = ["iso3", "country_name", "income_group", "who_region", "is_eu_member"]
NORDICS_AND_GERMANY = ["SWE", "NOR", "DNK", "FIN", "DEU"]


def _averages(frame, keys, metrics):
    return frame.groupby(keys, as_index=False, sort=True)[list(metrics)].mean()


def _acute(data, study, country_quarter):
    func = "src.analysis._acute"
    phase_icu = _averages(country_quarter, ["iso3", "country_name", "pandemic_phase"], [ICU])
    icu = phase_icu.pivot(index=["iso3", "country_name"], columns="pandemic_phase", values=ICU)
    icu = icu.rename(columns={BASELINE: "pre_icu_pct", "Acute Pandemic": "acute_icu_pct"})
    icu["change_pp"] = icu["acute_icu_pct"] - icu["pre_icu_pct"]
    study.save_table("acute_icu_by_country", icu[["pre_icu_pct", "acute_icu_pct", "change_pp"]].reset_index())
    pre, acute = icu["pre_icu_pct"].mean(), icu["acute_icu_pct"].mean()
    study.add("F-02", "BR-02",
              f"Average ICU occupancy rose from {pre:.1f}% before the pandemic to {acute:.1f}% during the acute phase.",
              {"pre_pct": pre, "acute_pct": acute, "change_pp": acute - pre}, "% and percentage points",
              formula="Mean country phase occupancy, then acute mean minus pre-pandemic mean",
              source=PERF_SOURCE, period="2018 Q1–2021 Q3", filters="Pre-Pandemic and Acute Pandemic",
              aggregation=COUNTRY_AGG, n=len(icu), function=func,
              limitations="Regional populations substitute for missing ICU bed denominators.")

    quarterly = _averages(country_quarter, ["year_quarter", "pandemic_phase", "year", "quarter"], [ICU, ED, RESP])
    study.save_table("quarterly_signals", quarterly)
    worst = quarterly.loc[quarterly[ED].idxmin()]
    ed_baseline = quarterly.loc[quarterly["pandemic_phase"] == BASELINE, ED].mean()
    study.add("F-03", "BR-03",
              f"Four-hour ED performance bottomed at {worst[ED]:.1f}% in {worst['year_quarter']}.",
              {"quarter": worst["year_quarter"], "pct": worst[ED], "delta_to_pre_pp": worst[ED] - ed_baseline},
              "% and percentage points", formula="Minimum quarterly equal-country mean and change from pre-phase mean",
              source=PERF_SOURCE, period=PERIOD, filters="All 28 quarters",
              aggregation=COUNTRY_AGG, n=len(quarterly), function=func,
              limitations="Visit counts are unavailable for visit-weighted aggregation.")

    resp = _averages(quarterly, ["pandemic_phase"], [RESP]).set_index("pandemic_phase").reindex(list(PHASES))
    resp_base = resp.at[BASELINE, RESP]
    resp["change_to_pre_pp"] = resp[RESP] - resp_base
    study.save_table("respiratory_phases", resp.reset_index())
    after = quarterly[quarterly["pandemic_phase"].isin(["Recovery", "Post-Pandemic"])]
    returned = after[after[RESP] <= resp_base]
    first = None if returned.empty else returned.iloc[0]["year_quarter"]
    description = (f"Recorded respiratory illness first returned to its pre-pandemic mean by {first}."
                   if first else "Recorded respiratory illness stayed above its pre-pandemic mean through 2024 Q4.")
    study.add("F-04", "BR-04", description,
              {"phase_means_pct": resp[RESP].to_dict(), "first_return_quarter": first},
              "% and quarter", formula="Average country quarterly rates by phase. Find first post-acute quarter at or below pre-phase mean.",
              source=PERF_SOURCE, period=PERIOD, filters="Return evaluated from 2021 Q4 onward",
              aggregation=COUNTRY_AGG, n=len(quarterly), function=func,
              limitations="Recorded consultation rates are not direct infection incidence measurements.")

    records = []
    raw = pd.DataFrame(data.quarterly).dropna(subset=[ICU])
    for threshold in SURGE_SENSITIVITY:
        valid = raw.assign(surge=raw[ICU] > threshold)
        counts = valid.groupby(["iso3", "country_name", "pandemic_phase"], as_index=False).agg(
            surge_observations=("surge", "sum"), valid_observations=("surge", "size"),
        )
        counts["threshold_pct"] = threshold
        counts["surge_proportion"] = counts["surge_observations"] / counts["valid_observations"]
        records.append(counts)
    surges = study.save_table("icu_surge", pd.concat(records, ignore_index=True))
    principal = surges.loc[surges["threshold_pct"].eq(SURGE_THRESHOLD)].groupby("pandemic_phase")[
        ["surge_observations", "valid_observations"]
    ].sum()
    acute_count, acute_n = map(int, principal.loc["Acute Pandemic"])
    study.add("F-31", "AP-SURGE",
              f"{acute_count:,} of {acute_n:,} region-quarter observations exceeded {SURGE_THRESHOLD}% ICU occupancy during the acute phase.",
              {"acute_count": acute_count, "acute_n": acute_n, "acute_share": acute_count / acute_n,
               "sensitivity_thresholds_pct": list(SURGE_SENSITIVITY)},
              "region-quarters and proportion", formula="Count occupancy > threshold and divide by valid observations",
              source=PERF_SOURCE, period=PERIOD, filters="Country × phase × threshold of 80%, 85% or 90%",
              aggregation=REGION_AGG, n=acute_n, function=func,
              assumptions="85% is a chosen analytical threshold. Values exactly at each threshold are excluded from its numerator.")
    return quarterly


def _elective(study, country_quarter, country_year):
    func = "src.analysis._elective"
    waits = country_year.pivot(index=["iso3", "country_name"], columns="year", values=WAIT)
    pair = waits[[2019, 2021, 2024]].rename(columns={year: f"wait_{year}_weeks" for year in (2019, 2021, 2024)})
    pair["change_2019_2021_weeks"] = waits[2021] - waits[2019]
    pair["change_2019_2024_weeks"] = waits[2024] - waits[2019]
    study.save_table("elective_wait_by_country", pair.reset_index())
    values = waits[[2019, 2021, 2024]].mean()
    above = int((pair["change_2019_2024_weeks"] > 0).sum())
    study.add("F-05", "BR-05",
              f"Elective waits averaged {values[2019]:.1f} weeks in 2019 and {values[2021]:.1f} in 2021. "
              f"In 2024, {above} of {len(waits)} countries were still above their own 2019 level.",
              {"2019_weeks": values[2019], "2021_weeks": values[2021], "2024_weeks": values[2024],
               "change_2019_2021_weeks": values[2021] - values[2019], "above_2019_in_2024": above},
              "weeks and countries", formula="Equal-quarter annual country mean, then equal-country mean and paired count",
              source=PERF_SOURCE, period="2019, 2021 and 2024", filters="All 32 countries",
              aggregation=COUNTRY_AGG, n=len(waits), function=func,
              limitations="Each country value aggregates regional median elective waits.")

    changes = pair["change_2019_2021_weeks"]
    midpoint = changes.median()
    within = {str(tolerance): int(((changes - midpoint).abs() <= tolerance).sum())
              for tolerance in (0.5, 1, 2)}
    study.add("F-06", "BR-06",
              f"{within['1']} countries were within one week of the median country increase of {midpoint:.1f} weeks.",
              {"median_change_weeks": midpoint, "countries_within_tolerance_weeks": within},
              "weeks and countries", formula="Count absolute distances from the median country change at most tolerance",
              source=PERF_SOURCE, period="2019 and 2021", filters="All 32 countries",
              aggregation=COUNTRY_AGG, n=len(changes), function=func,
              assumptions="Similar means within ±1 week. Sensitivity also uses ±0.5 and ±2 weeks.")

    latest = country_quarter.loc[country_quarter["iso3"].isin(NORDICS_AND_GERMANY) & country_quarter["year"].gt(2021),
                                 ["iso3", "country_name", "year_quarter", WAIT]]
    study.save_table("elective_recovery_quarters", latest.sort_values(["iso3", "year_quarter"]))
    selected = latest.sort_values("year_quarter").groupby("iso3")[WAIT].agg(["first", "last"])
    study.add("F-07", "BR-07",
              f"Germany's elective wait changed from {selected.at['DEU', 'first']:.1f} weeks in 2022 Q1 "
              f"to {selected.at['DEU', 'last']:.1f} in 2024 Q4.",
              {code: {"2022_Q1_weeks": first, "2024_Q4_weeks": last}
               for code, (first, last) in selected.iterrows()}, "weeks",
              formula="Population-weighted region medians for each country and quarter",
              source=PERF_SOURCE, period="2022 Q1–2024 Q4",
              filters="Sweden, Norway, Denmark, Finland and Germany",
              aggregation="Population-weighted regions within each country", n=len(latest), function=func)


def _uk_eu(study, country_year, staff_country):
    func = "src.analysis._uk_eu"
    uk = country_year[country_year["iso3"] == "GBR"].set_index("year")
    eu = country_year[country_year["is_eu_member"]].groupby("year")[[WAIT, SPEND]].mean()
    staff_uk = staff_country[staff_country["iso3"] == "GBR"].set_index("year")[VACANCY]
    staff_eu = staff_country[staff_country["is_eu_member"]].groupby("year")[VACANCY].mean()
    result = pd.DataFrame({
        "uk_wait_weeks": uk[WAIT], "uk_wait_vs_2019_weeks": uk[WAIT] - uk.at[2019, WAIT],
        "eu_wait_weeks": eu[WAIT], "uk_spend_usd": uk[SPEND], "eu_spend_usd": eu[SPEND],
        "uk_vacancy_pct": staff_uk, "eu_vacancy_pct": staff_eu,
    })
    result["wait_gap_weeks"] = result["uk_wait_weeks"] - result["eu_wait_weeks"]
    result["spend_gap_usd"] = result["uk_spend_usd"] - result["eu_spend_usd"]
    result["vacancy_gap_pp"] = result["uk_vacancy_pct"] - result["eu_vacancy_pct"]
    study.save_table("uk_eu_annual", result.reset_index())
    final = result.loc[2024]
    filter_text = "United Kingdom and EU members in the dataset"
    n_country_years = len(uk) + int(country_year["is_eu_member"].sum())
    for claim_id, req, description, fields, unit, source, formula, filters, n in [
        ("F-08", "BR-08", f"The UK's 2024 elective wait was {final.uk_wait_weeks:.1f} weeks, "
         f"{final.uk_wait_vs_2019_weeks:.1f} weeks above its 2019 annual baseline.",
         ["uk_wait_weeks", "uk_wait_vs_2019_weeks"], "weeks", PERF_SOURCE,
         "Annual equal-quarter mean minus the 2019 mean", "United Kingdom", len(uk)),
        ("F-09", "BR-09", f"The 2024 UK–EU elective wait gap was {final.wait_gap_weeks:+.1f} weeks.",
         ["uk_wait_weeks", "eu_wait_weeks", "wait_gap_weeks"], "weeks", PERF_SOURCE,
         "Annual UK mean minus the equal-country annual EU mean", filter_text, n_country_years),
        ("F-11", "BR-11", f"The 2024 UK–EU spending gap was {final.spend_gap_usd:+,.0f} USD per person.",
         ["uk_spend_usd", "eu_spend_usd", "spend_gap_usd"], "annualized USD per person", PERF_SOURCE,
         "Annual UK mean minus the equal-country annual EU mean", filter_text, n_country_years),
        ("F-14", "BR-14", f"The 2024 UK–EU staff vacancy gap was {final.vacancy_gap_pp:+.1f} percentage points.",
         ["uk_vacancy_pct", "eu_vacancy_pct", "vacancy_gap_pp"], "% and percentage points", STAFF_SOURCE,
         "UK Q4 staff survey mean minus the equal-country EU Q4 survey mean", filter_text, n_country_years),
    ]:
        study.add(claim_id, req, description, result[fields].reset_index().to_dict("records"),
                  unit, formula=formula, source=source, period="2018–2024", filters=filters,
                  aggregation="Population-weighted regions within each country" if claim_id == "F-08" else COUNTRY_AGG,
                  n=n, function=func)
    spend = result[["uk_spend_usd", "eu_spend_usd", "spend_gap_usd"]].mean()
    study.add("F-10", "BR-10", f"Over 2018–2024, average UK and EU annualized spending was "
              f"{spend.uk_spend_usd:,.0f} and {spend.eu_spend_usd:,.0f} USD per person, respectively.",
              spend.to_dict(), "annualized USD per person",
              formula="Equal mean across the seven annual averages with EU members given equal weight",
              source=PERF_SOURCE, period="2018–2024", filters=filter_text, aggregation=COUNTRY_AGG,
              n=n_country_years, function=func,
              limitations="USD series are supplied. They are not PPP-adjusted in this study.")


def _workforce(study, staff, staff_country, quarterly):
    func = "src.analysis._workforce"
    burnout = _averages(staff_country, ["year"], [BURNOUT, VACANCY])
    study.save_table("workforce_annual", burnout)
    peak = burnout.loc[burnout[BURNOUT].idxmax()]
    study.add("F-12", "BR-12", f"Staff burnout peaked in the Q4 {int(peak['year'])} survey at "
              f"{peak[BURNOUT]:.1f} points on the supplied 0–100 scale.",
              {"peak_year": int(peak["year"]), "points": peak[BURNOUT]}, "index points",
              formula="Maximum of the annual country means after equal-country aggregation",
              source=STAFF_SOURCE, period="2018–2024", filters="Annual Q4 surveys",
              aggregation=COUNTRY_AGG, n=len(staff_country), function=func)
    high_income = staff_country[staff_country["income_group"] == "High income"].assign(
        peer=lambda rows: np.where(rows["iso3"] == "GBR", "United Kingdom", "Other high-income countries"),
    )
    high = study.save_table("burnout_high_income", _averages(high_income, ["peer", "year"], [BURNOUT]))
    change = high.pivot(index="peer", columns="year", values=BURNOUT)
    delta = change[2024] - change[2022]
    study.add("F-15", "BR-15", f"From 2022 to 2024, burnout changed by {delta['United Kingdom']:+.1f} points "
              f"in the UK and {delta['Other high-income countries']:+.1f} in the other high-income countries.",
              {"change_2022_to_2024_points": delta.to_dict()}, "index points",
              formula="2024 value minus the 2022 value, after aggregating each peer group",
              source=STAFF_SOURCE, period="2022–2024", filters="United Kingdom and other high-income countries",
              aggregation=COUNTRY_AGG, n=int(high_income["year"].between(2022, 2024).sum()), function=func)

    icu_peak = quarterly.loc[quarterly[ICU].idxmax()]
    ed_worst = quarterly.loc[quarterly[ED].idxmin()]
    vacancy_peak = burnout.loc[burnout[VACANCY].idxmax()]
    base_ordinal = int(icu_peak["year"] * 4 + icu_peak["quarter"])
    offsets = [
        ("ICU occupancy peak", icu_peak["year_quarter"], 0, "Quarterly"),
        ("ED four-hour trough", ed_worst["year_quarter"],
         int(ed_worst["year"] * 4 + ed_worst["quarter"] - base_ordinal), "Quarterly"),
        ("Burnout survey peak", f"{int(peak['year'])} Q4", int(peak["year"] * 4 + 4 - base_ordinal), "Annual Q4"),
        ("Vacancy survey peak", f"{int(vacancy_peak['year'])} Q4",
         int(vacancy_peak["year"] * 4 + 4 - base_ordinal), "Annual Q4"),
    ]
    series = study.save_table("signal_peak_timing", pd.DataFrame(
        offsets, columns=["signal", "period", "quarters_from_icu_peak", "frequency"],
    ))
    study.add("F-32", "AP-LAG", f"ICU occupancy peaked in {icu_peak['year_quarter']}. Relative to that quarter, "
              f"the ED trough was {offsets[1][2]:+d} quarters, the observed burnout peak {offsets[2][2]:+d}, "
              f"and the observed vacancy peak {offsets[3][2]:+d}.",
              series.to_dict("records"), "quarters", formula="Signal observation quarter ordinal minus ICU peak ordinal",
              source=PERF_SOURCE + ", workforce.csv", period=PERIOD, filters="All country quarterly or survey-year means",
              aggregation=COUNTRY_AGG, n=len(quarterly) + len(burnout), function=func,
              limitations="Q4 survey timing marks when the workforce peak was observed. It does not establish its onset or cause.")
    study.save_table("vacancy_burnout_points", staff[["system_id", "iso3", "income_group", "year", VACANCY, BURNOUT]])


def _disease(study, country_year):
    func = "src.analysis._disease"
    cv = "cardiovascular_prevalence_pct"
    diabetes = "diabetes_prevalence_pct"
    incidence = "cancer_incidence_per_100k"
    regional = study.save_table("disease_by_who_region", _averages(country_year, ["who_region", "year"], [cv, diabetes]))
    for claim, requirement, metric, label in [
        ("F-16", "BR-16", cv, "cardiovascular disease"), ("F-17", "BR-17", diabetes, "diabetes"),
    ]:
        pivot = regional.pivot(index="who_region", columns="year", values=metric)
        changes = pivot[2024] - pivot[2018]
        largest = changes.abs().idxmax()
        study.add(claim, requirement, f"The largest absolute 2018–2024 change in recorded {label} was "
                  f"{changes[largest]:+.2f} percentage points in the {largest}.",
                  changes.to_dict(), "percentage points",
                  formula="2024 regional equal-country prevalence minus the corresponding 2018 mean",
                  source=PERF_SOURCE, period="2018–2024", filters="All six WHO region labels in the dataset",
                  aggregation=COUNTRY_AGG, n=len(country_year), function=func,
                  limitations="Two regions contain one reference country. Cardiovascular prevalence is crude. Diabetes prevalence is age-adjusted.")
    cancer = country_year[country_year["income_group"].isin(["High income", "Low income"])]
    group_year = study.save_table("cancer_by_income", _averages(cancer, ["income_group", "year"], [incidence]))
    pivot = group_year.pivot(index="income_group", columns="year", values=incidence)
    delta = pivot[2024] - pivot[2018]
    study.add("F-18", "BR-18",
              f"Recorded cancer incidence changed by {delta['High income']:+.1f} in high-income countries and "
              f"{delta['Low income']:+.1f} in low-income countries per 100,000 people from 2018 to 2024.",
              delta.to_dict(), "annualized diagnoses per 100,000 population",
              formula="2024 equal-country group rate minus the 2018 rate",
              source=PERF_SOURCE, period="2018–2024", filters="High-income and low-income groups",
              aggregation=COUNTRY_AGG, n=len(cancer), function=func,
              limitations="Recorded diagnoses reflect detection and recording. The crude rates also reflect population age.")


def _outliers(study, data):
    annual = pd.DataFrame(data.region_year)
    metrics = [WAIT, SPEND, ICU, "beds_per_1000", "avg_length_of_stay_days", "readmission_30d_pct"]
    keys = ["income_group", "year"]
    long = annual.melt(id_vars=keys + ["system_id", "system_name", "iso3"], value_vars=metrics,
                       var_name="metric", value_name="value").dropna(subset=["value"])
    grouped = long.groupby(keys + ["metric"])["value"]
    lower, upper = grouped.transform("quantile", q=.25), grouped.transform("quantile", q=.75)
    spread = upper - lower
    long["lower_fence"] = lower - 1.5 * spread
    long["upper_fence"] = upper + 1.5 * spread
    flagged = long[(spread > 0) & ~long["value"].between(long["lower_fence"], long["upper_fence"])]
    study.save_table("outlier_flags", flagged)
    study.add("F-33", "AP-OUTLIERS",
              f"The exploratory review flagged {len(flagged):,} metric observations for inspection. All remain in the analysis.",
              {"flagged_metric_observations": len(flagged)}, "metric observations",
              formula="Within income group and year, flag outside Q1 − 1.5 × IQR or Q3 + 1.5 × IQR when IQR is positive",
              source=PERF_SOURCE, period="2018–2024", filters=", ".join(metrics),
              aggregation=REGION_AGG, n=len(long), function="src.analysis._outliers")


def _resource_pressure(study, country_year):
    stay = "avg_length_of_stay_days"
    readmissions = "readmission_30d_pct"
    table = country_year[COUNTRY + ["year", stay, readmissions]].copy()
    table["bed_days_per_100_stays_proxy"] = 100 * table[stay]
    study.save_table("bed_day_pressure_proxy", table)
    recent = table[table["year"].eq(2024)]
    bed_days = recent["bed_days_per_100_stays_proxy"].mean()
    study.add("F-36", "BR-27", f"The 2024 mean length of stay scales to {bed_days:,.0f} bed-days per 100 stays "
              "as a standardized resource-pressure proxy.",
              {"bed_days_per_100_stays_proxy": bed_days, "readmission_pct": recent[readmissions].mean()},
              "bed-days per 100 stays and %", formula="Multiply mean length of stay in days by a reference volume of 100 stays",
              source=PERF_SOURCE, period="2024 headline, 2018–2024 table", filters="All 32 countries",
              aggregation=COUNTRY_AGG, n=len(recent), function="src.analysis._resource_pressure",
              limitations="The reference volume standardizes interpretation. Actual discharge volumes, avoidable days, "
              "energy and waste are unavailable. Readmissions provide a separate quality signal.")


def descriptive(data: PreparedData, study: Study, *, country_benchmark=None, include_outlier_review=True) -> None:
    quarter_keys = COUNTRY + ["year", "quarter", "year_quarter", "pandemic_phase"]
    country_q = study.save_table("country_quarter", pd.DataFrame(
        weighted_means(data.quarterly, quarter_keys, list(PERFORMANCE)),
    ))
    staff = pd.DataFrame(data.workforce)
    if country_benchmark is None:
        country_y = _averages(country_q, COUNTRY + ["year"], list(PERFORMANCE))
        staff_country = pd.DataFrame(weighted_means(data.workforce, COUNTRY + ["year"], [BURNOUT, VACANCY]))
    else:
        country_y = country_benchmark[COUNTRY + ["year", *PERFORMANCE]]
        staff_country = country_benchmark[COUNTRY + ["year", BURNOUT, VACANCY]]
    quarterly = _acute(data, study, country_q)
    _elective(study, country_q, country_y)
    _uk_eu(study, country_y, staff_country)
    _workforce(study, staff, staff_country, quarterly)
    _disease(study, country_y)
    if include_outlier_review:
        _outliers(study, data)
    _resource_pressure(study, country_y)
