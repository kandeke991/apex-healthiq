import numpy as np
import pandas as pd

from .aggregation_labels import EQUAL_COUNTRY, WITHIN_COUNTRY
from .analysis import BURNOUT, ED, ICU, RESP, SPEND, VACANCY, WAIT
from .config import BASELINE, BRIEF_ANNUAL_BASELINE_YEAR, PHASES, STUDY_END, SURGE_THRESHOLD
from .evidence import COUNTRY_AGG, LINKED_SOURCE, PERIOD, PERF_SOURCE, REGION_AGG, STAFF_SOURCE, Study
from .models import BEDS, LENGTH
from .phase1b_inputs import Phase1AInputs


READMIT = "readmission_30d_pct"
DOCTORS = "doctors_per_1000"
NURSES = "nurses_per_1000"
NEAR_RECOVERY_WEEKS = 1.0
LATEST_YEAR = int(STUDY_END[:4])


def acute_recovery(study: Study) -> None:
    country = study.tables["country_quarter"]
    indicators = (ICU, ED, RESP)
    keys = ["iso3", "country_name", "pandemic_phase"]
    national = country.groupby(keys, as_index=False)[list(indicators)].mean()
    global_phase = national.groupby("pandemic_phase", as_index=False)[list(indicators)].mean()
    global_phase["iso3"], global_phase["country_name"] = "ALL", "Equal-country mean"
    phases = pd.concat([national, global_phase], ignore_index=True)
    phases["weighting_label"] = np.where(phases["iso3"].eq("ALL"), EQUAL_COUNTRY, WITHIN_COUNTRY)
    baseline = phases[phases["pandemic_phase"].eq(BASELINE)].set_index("iso3")
    for metric in indicators:
        ref = phases["iso3"].map(baseline[metric])
        prefix = metric.removesuffix("_pct")
        phases[f"{prefix}_change_pp"] = phases[metric] - ref
        phases[f"{prefix}_relative_change_pct"] = 100 * (phases[metric] - ref) / ref.where(ref > 0)
    phases["pandemic_phase"] = pd.Categorical(phases["pandemic_phase"], categories=list(PHASES), ordered=True)
    phases = phases.sort_values(["iso3", "pandemic_phase"]).reset_index(drop=True)
    study.save_table("acute_phase_comparison", phases)

    piv = phases.pivot(index=["iso3", "country_name"], columns="pandemic_phase", values=ICU)
    acute, post, pre = piv["Acute Pandemic"], piv["Post-Pandemic"], piv[BASELINE]
    recovery = pd.DataFrame({"pre_icu_pct": pre, "acute_icu_pct": acute, "post_icu_pct": post,
                             "acute_increase_pp": acute-pre, "acute_to_post_reduction_pp": acute-post,
                             "post_gap_to_pre_pp": post-pre})
    recovery["acute_increase_closed_pct"] = 100 * (acute-post) / (acute-pre).where(acute > pre)
    recovery = recovery.reset_index()
    recovery["weighting_label"] = np.where(recovery["iso3"].eq("ALL"), EQUAL_COUNTRY, WITHIN_COUNTRY)
    study.save_table("icu_occupancy_recovery", recovery)
    global_row = recovery.loc[recovery["iso3"].eq("ALL")].iloc[0]
    steepest = recovery.loc[recovery["iso3"].ne("ALL")].nlargest(1, "acute_increase_pp").iloc[0]
    study.add("PB-03", "BR-02",
              f"ICU occupancy fell back to {global_row.post_icu_pct:.1f}% in the post-pandemic phase, "
              f"{global_row.post_gap_to_pre_pp:+.1f} percentage points from baseline. {steepest.country_name} had "
              f"the largest acute increase at {steepest.acute_increase_pp:.1f} points.",
              {"mean": global_row.to_dict(), "largest_country_increase": steepest.to_dict()},
              "% and percentage points", formula="Compare four phase means with the pre-pandemic phase; "
              "acute increase closed = 100 × (acute − post) / (acute − pre) if acute > pre",
              source=PERF_SOURCE, period=PERIOD, filters="All countries and four phases",
              aggregation=COUNTRY_AGG, n=int(country["iso3"].nunique()), function="src.phase1b_descriptive.acute_recovery",
              limitations="Region population substitutes for ICU bed counts. Occupancy recovery describes the ICU indicator only.")

    surges = study.tables["icu_surge"]
    totals = surges.groupby(["threshold_pct", "pandemic_phase"], as_index=False)[
        ["surge_observations", "valid_observations"]
    ].sum()
    totals["surge_proportion"] = totals["surge_observations"] / totals["valid_observations"]
    study.save_table("icu_surge_sensitivity", totals)
    acu = totals[totals["pandemic_phase"].eq("Acute Pandemic")].set_index("threshold_pct")
    rates = acu["surge_proportion"]
    low, high = rates.index.min(), rates.index.max()
    study.add("PB-05", "AP-SURGE", f"During the acute phase, {rates[low]:.1%} of region-quarters exceeded {low}% ICU "
              f"occupancy, {rates[SURGE_THRESHOLD]:.1%} exceeded {SURGE_THRESHOLD}%, and {rates[high]:.1%} exceeded {high}%.",
              acu.reset_index().to_dict("records"), "proportion of region-quarters",
              formula="Strict occupancy > threshold divided by all valid region-quarters in each phase",
              source=PERF_SOURCE, period=PERIOD, filters=f"Acute phase headline, thresholds {list(rates.index)}",
              aggregation=REGION_AGG, n=int(acu.loc[SURGE_THRESHOLD, "valid_observations"]),
              function="src.phase1b_descriptive.acute_recovery",
              limitations="Surge thresholds are project-defined and do not measure staffed ICU capacity.")


def elective_recovery(study: Study) -> None:
    waits = study.tables["elective_wait_by_country"].copy()
    start, shock, last = (waits[f"wait_{year}_weeks"] for year in (BRIEF_ANNUAL_BASELINE_YEAR, 2021, LATEST_YEAR))
    waits["recovery_gap_weeks"] = last - start
    waits["acute_increase_weeks"] = shock - start
    waits["wait_change_vs_2019_relative_pct"] = 100 * (last-start) / start.where(start > 0)
    waits["increase_reversed_pct"] = 100 * (shock-last) / (shock-start).where(shock > start)
    waits["recovery_status"] = np.select([
        last <= start,
        (shock <= start) | (last >= shock),
        (last-start) <= NEAR_RECOVERY_WEEKS,
    ], ["Full recovery", "No recovery", "Near recovery"], default="Partial recovery")
    waits = study.save_table("elective_recovery_rank", waits.sort_values("increase_reversed_pct", ascending=False))
    counts = waits["recovery_status"].value_counts().to_dict()
    ranked = waits.dropna(subset=["increase_reversed_pct"])
    best, weakest = ranked.iloc[0], ranked.iloc[-1]
    weakest_name = "the UK" if weakest.iso3 == "GBR" else weakest.country_name
    study.add("PB-04", "BR-05",
              f"{best.country_name} reversed the largest share of its 2019–2021 increase "
              f"({best.increase_reversed_pct:.1f}%). The weakest recovery was in {weakest_name} "
              f"({weakest.increase_reversed_pct:.1f}% reversed, still {weakest.recovery_gap_weeks:.1f} weeks above baseline).",
              {"status_counts": counts, "strongest": best.to_dict(), "weakest": weakest.to_dict()},
              "weeks and percent of increase reversed",
              formula="Gap = 2024 − 2019; increase reversed = 100 × (2021 − 2024) / (2021 − 2019) if 2021 > 2019",
              source=PERF_SOURCE, period="2019, 2021 and 2024", filters="All 32 countries",
              aggregation=WITHIN_COUNTRY, n=len(waits), function="src.phase1b_descriptive.elective_recovery",
              assumptions="Full recovery requires 2024 ≤ 2019. Near recovery requires improvement from 2021 and "
              "a gap of at most one week. Partial recovery requires improvement with a larger gap. "
              "No recovery applies to the remaining above-baseline cases.",
              limitations="Country measures are population-weighted aggregates of regional median waits.")


def spending_and_staffing(inputs: Phase1AInputs, study: Study) -> None:
    country = inputs.country_year
    metrics = [SPEND, BEDS, ED, WAIT, READMIT, LENGTH, BURNOUT, VACANCY, DOCTORS, NURSES]
    country_fields = ["iso3", "country_name", "income_group", "healthcare_model", "year", *metrics]
    study.save_table("country_annual_overview", country[country_fields])
    comparisons = []
    for grouping in ("income_group", "healthcare_model"):
        peers = country.groupby([grouping, "year"])
        summary = peers[metrics].mean()
        summary["countries"] = peers["iso3"].nunique()
        comparisons.append(summary.reset_index().rename(columns={grouping: "peer"}).assign(grouping=grouping))
    study.save_table("spending_peer_groups", pd.concat(comparisons, ignore_index=True))
    spending = country.groupby(["iso3", "country_name", "income_group"], as_index=False)[SPEND].mean()
    current = country.loc[country["year"].eq(LATEST_YEAR), ["iso3", SPEND]].rename(columns={SPEND: "spend_latest_annualized_usd"})
    spending = study.save_table("spending_by_country", spending.merge(current, on="iso3", validate="one_to_one"))
    lowest, highest = (spending.loc[spending[SPEND].idxmin()], spending.loc[spending[SPEND].idxmax()])
    study.add("PB-06", "BR-10", f"Full-period annualized spending ranged from {lowest[SPEND]:,.0f} USD per person "
              f"in {lowest.country_name} to {highest[SPEND]:,.0f} in {highest.country_name}.",
              {"lowest": lowest.to_dict(), "highest": highest.to_dict()}, "annualized USD per person",
              formula="Mean over the seven annual country benchmarks; report observed range",
              source=PERF_SOURCE, period="2018–2024", filters="All countries",
              aggregation="Population-weighted regional means per country, equal-year mean thereafter",
              n=len(spending), function="src.phase1b_descriptive.spending_and_staffing",
              limitations="Nominal USD. Financing groups are editorial labels, and one group has only one country. "
              "Spending does not establish efficiency.")

    staffing = country.groupby("year", as_index=False)[[BURNOUT, VACANCY, DOCTORS, NURSES]].mean()
    study.save_table("staffing_annual_trends", staffing)
    peak = staffing.loc[staffing[VACANCY].idxmax()]
    change = staffing.iloc[-1][[DOCTORS, NURSES]] - staffing.iloc[0][[DOCTORS, NURSES]]
    study.add("PB-07", "BR-12", f"The vacancy rate peaked at {peak[VACANCY]:.1f}% in the {int(peak.year)} Q4 survey. "
              f"From {int(staffing.iloc[0].year)} to {int(staffing.iloc[-1].year)}, doctor availability changed by "
              f"{change[DOCTORS]:+.2f} and nurse availability by {change[NURSES]:+.2f} per 1,000 people.",
              {"vacancy_peak_pct": peak[VACANCY], "vacancy_peak_year": int(peak.year),
               "staffing_change_per_1000": change.to_dict()},
              "% and staff per 1,000 population", formula="Equal-country annual average and its observed peak; latest minus first staff rates",
              source=STAFF_SOURCE, period="2018–2024", filters="Annual Q4 surveys, all countries",
              aggregation=COUNTRY_AGG, n=len(country), function="src.phase1b_descriptive.spending_and_staffing")


def resource_pressure(inputs: Phase1AInputs, study: Study) -> None:
    country = inputs.country_year
    region = pd.DataFrame(inputs.data.annual)
    peers = country.groupby(["income_group", "year"])
    benchmark = country[["iso3", "year"]].copy()
    for outcome in (LENGTH, READMIT):
        benchmark[f"{outcome}_peer"] = (peers[outcome].transform("sum") - country[outcome]) / (peers[outcome].transform("count") - 1).where(
            peers[outcome].transform("count") > 1,
        )
    benchmark["peer_countries"] = peers[LENGTH].transform("size") - 1
    pressure = region[["system_id", "system_code", "iso3", "country_name", "income_group", "year",
                       LENGTH, READMIT, BEDS, SPEND]].merge(benchmark, on=["iso3", "year"], validate="many_to_one")
    pressure["stay_gap_days"] = pressure[LENGTH] - pressure[f"{LENGTH}_peer"]
    pressure["readmission_gap_pp"] = pressure[READMIT] - pressure[f"{READMIT}_peer"]
    pressure["bed_days_per_100_stays_proxy"] = 100 * pressure[LENGTH]
    quarterly = pd.DataFrame(inputs.data.quarterly).dropna(subset=[ICU])
    quarterly = quarterly.assign(surge=quarterly[ICU].gt(SURGE_THRESHOLD))
    frequency = quarterly.groupby(["system_id", "year"], as_index=False).agg(
        surge_quarters=("surge", "sum"), valid_quarters=("surge", "size"),
    )
    frequency["surge_proportion"] = frequency["surge_quarters"] / frequency["valid_quarters"]
    pressure = pressure.merge(frequency, on=["system_id", "year"], validate="one_to_one", how="left")
    study.save_table("resource_pressure_by_region", pressure)
    latest = pressure.loc[pressure["year"].eq(LATEST_YEAR)]
    above = int((latest["stay_gap_days"] > 0).sum())
    both = int(((latest["stay_gap_days"] > 0) & (latest["readmission_gap_pp"] > 0)).sum())
    study.add("PB-08", "BR-27", f"In {LATEST_YEAR}, {above} of {len(latest)} regions had longer stays than their "
              f"income-group peer benchmark, including {both} that also had higher readmissions.",
              {"year": LATEST_YEAR, "above_length_of_stay": above, "above_both": both, "regions": len(latest)},
              "regions", formula="Compare region-year outcomes with the equal-country mean of other same-income countries "
              "in that year after population-weighting regions within each peer country",
              source=PERF_SOURCE, period="2018–2024; 2024 headline", filters="Same-year income peer groups excluding own country",
              aggregation="Equal-region counts after country-weighted benchmarks", n=len(latest),
              function="src.phase1b_descriptive.resource_pressure",
              limitations="Case mix and discharge volumes are unavailable. Bed-days scaled to 100 stays describe pressure, "
              "not waste or released capacity. The table also carries beds per 1,000 and descriptive surge frequency.")


def peak_timing(study: Study) -> None:
    table = study.tables["signal_peak_timing"].copy()
    wait_curve = study.tables["country_quarter"].groupby("year_quarter", as_index=False)[WAIT].mean()
    wait_peak = wait_curve.loc[wait_curve[WAIT].idxmax()]
    ordinal = lambda period: int(period[:4]) * 4 + int(period[-1])
    icu_period = table.loc[table["signal"].eq("ICU occupancy peak"), "period"].iloc[0]
    wait_shift = ordinal(wait_peak.year_quarter) - ordinal(icu_period)
    table.loc[len(table)] = ["Elective wait peak", wait_peak.year_quarter, wait_shift, "Quarterly"]
    table = study.save_table("signal_peak_timing", table)
    ed_shift = int(table.loc[table["signal"].eq("ED four-hour trough"), "quarters_from_icu_peak"].iloc[0])
    study.add("PB-09", "AP-LAG", f"Elective waits peaked in {wait_peak.year_quarter} at {wait_peak[WAIT]:.1f} weeks, "
              f"{wait_shift} quarters after the ICU peak. The ED trough followed the ICU peak by {ed_shift} quarters.",
              {"peak_wait_weeks": wait_peak[WAIT], "timing": table.to_dict("records")},
              "weeks and quarter offsets", formula="Locate the maximum or minimum of each global time series, then subtract the ICU quarter ordinal",
              source=LINKED_SOURCE, period=PERIOD, filters="Quarterly performance and annual Q4 survey means",
              aggregation=COUNTRY_AGG, n=len(wait_curve), function="src.phase1b_descriptive.peak_timing",
              limitations="Q4 survey extrema mark observation times. The chronology does not identify causation.")
