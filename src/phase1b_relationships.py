import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests

from .analysis import BURNOUT, ED, ICU, RESP, VACANCY, WAIT
from .config import MEASUREMENT_UNITS, STUDY_END, STUDY_START
from .evidence import LINKED_SOURCE, MODEL, PERIOD, PERF_SOURCE, REGION_AGG, Study
from .models import BEDS, LENGTH, SPENDING, _ols, fit_clustered, statistical_models
from .phase1b_descriptive import DOCTORS, NURSES, READMIT
from .phase1b_inputs import Phase1AInputs


OUTCOMES = (WAIT, ED, READMIT, LENGTH)
DISEASE = ("cardiovascular_prevalence_pct", "diabetes_prevalence_pct", "cancer_incidence_per_100k", RESP)
STAFFING = (VACANCY, BURNOUT, DOCTORS, NURSES)
YEAR_SPAN = f"{STUDY_START[:4]}–{STUDY_END[:4]}"
SEASONAL_LIMIT = (
    "The data dictionary specifies no designed seasonality. Post-pandemic calendar-quarter effects are consistent "
    "with continuing recovery trends. The observed effects do not establish a recurring seasonal pattern."
)


def _predictor_unit(term):
    if term == SPENDING:
        return "doubling of annualized USD per person"
    if term.endswith("_pct"):
        return "percentage point"
    return MEASUREMENT_UNITS[term]


def _outcome_unit(outcome):
    return "percentage points" if outcome.endswith("_pct") else MEASUREMENT_UNITS[outcome]


def associations(inputs: Phase1AInputs, study: Study) -> None:
    statistical_models(inputs.data, study, outcomes=OUTCOMES,
                       extra_controls=("cardiovascular_prevalence_pct", "cancer_incidence_per_100k"))
    estimates = study.tables["controlled_estimates"].copy()
    estimates["predictor_unit"] = estimates["term"].map(_predictor_unit)
    estimates["outcome_unit"] = estimates["outcome"].map(_outcome_unit)
    estimates["period"] = YEAR_SPAN
    estimates["relationship"] = np.select([estimates["term"].isin(STAFFING), estimates["term"].isin(DISEASE)],
                                            ["Workforce", "Recorded disease"], default="Spending and beds")
    study.save_table("controlled_estimates", estimates)
    pooled = estimates.query("income_group == 'All countries' and specification == 'Full adjustment' and cluster == 'system_id'")
    selected = pooled.loc[pooled["term"].eq(SPENDING) & pooled["outcome"].eq(ED)].iloc[0]
    beds = pooled.loc[pooled["term"].eq(BEDS) & pooled["outcome"].eq(LENGTH)].iloc[0]
    study.add("PB-10", "BR-28",
              f"After country, year and case-indicator adjustment, a doubling of spending corresponded to "
              f"{selected.coefficient:+.2f} percentage points in four-hour ED performance "
              f"(95% CI {selected.ci_low:+.2f} to {selected.ci_high:+.2f}). An additional bed per 1,000 "
              f"corresponded to {beds.coefficient:+.2f} days in length of stay.",
              {"spending_ed": selected.to_dict(), "beds_stay": beds.to_dict()},
              "percentage points per doubling; days per bed per 1,000 population", tier=MODEL,
              formula=selected.formula, source=LINKED_SOURCE, period=YEAR_SPAN,
              filters="Pooled complete-case region-years. See controlled_estimates for income strata and all outcomes.",
              aggregation=REGION_AGG, n=selected.n, function="src.phase1b_relationships.associations",
              interval={"ED per spending doubling": [selected.ci_low, selected.ci_high],
                        "stay per bed": [beds.ci_low, beds.ci_high]},
              limitations="Pointwise 95% region-clustered intervals. Recorded disease, age and unobserved case mix may confound comparisons.")

    disease_table = estimates.loc[estimates["relationship"].eq("Recorded disease")]
    study.save_table("disease_operational_associations", disease_table)
    pressure = pooled.loc[pooled["term"].eq(RESP) & pooled["outcome"].eq(ED)].iloc[0]
    study.add("PB-11", "BR-28", f"A one-point increase in recorded respiratory illness corresponded to "
              f"{pressure.coefficient:+.2f} percentage points in four-hour ED performance "
              f"(95% CI {pressure.ci_low:+.2f} to {pressure.ci_high:+.2f}).",
              pressure.to_dict(), "ED percentage points per respiratory percentage point", tier=MODEL,
              formula=pressure.formula, source=LINKED_SOURCE, period=YEAR_SPAN, filters="All income groups pooled, annual region-years",
              aggregation=REGION_AGG, n=pressure.n, function="src.phase1b_relationships.associations",
              interval=[pressure.ci_low, pressure.ci_high],
              limitations="Recorded consultations are influenced by diagnosis, access and recording. This is an adjusted association.")


def _lag_models(frame, predictor, outcomes, lags, grain):
    key = "quarter_ordinal" if grain == "Quarterly" else "year"
    time_control = "date_id" if grain == "Quarterly" else "year"
    frame = frame.sort_values(["system_id", key])
    by_system = frame.groupby("system_id", sort=False)
    results = []
    for lag in lags:
        period_delta = frame[key] - by_system[key].shift(lag)
        # Estimate the contrast per ten percentage points of earlier ICU occupancy.
        exposure = by_system[predictor].shift(lag).div(10).where(period_delta.eq(lag))
        valid = frame.assign(lagged_icu_per_10pp=exposure)
        first, last = frame.loc[exposure.notna(), "date_label"].agg(["min", "max"])
        for outcome in outcomes:
            row, = _ols(valid, outcome, ["lagged_icu_per_10pp"], "All countries",
                        "Country and time adjustment", "system_id", controls=("country_id", time_control))
            results.append({**row, "lag": lag, "lag_unit": "quarters" if grain == "Quarterly" else "years",
                            "grain": grain, "outcome_unit": _outcome_unit(outcome),
                            "predictor_unit": "10 percentage points of earlier ICU occupancy",
                            "target_period": f"{first}–{last}"})
    return results


def lagged_associations(inputs: Phase1AInputs, study: Study) -> None:
    quarterly = pd.DataFrame(inputs.data.quarterly)
    quarterly["quarter_ordinal"] = quarterly["year"] * 4 + quarterly["quarter"]
    quarterly["date_label"] = quarterly["year_quarter"]
    annual = pd.DataFrame(inputs.data.region_year)
    annual["date_label"] = annual["year"].astype(str)
    quarterly_rows = _lag_models(quarterly, ICU, (ED, WAIT), (1, 2, 4), "Quarterly")
    annual_rows = _lag_models(annual, ICU, (BURNOUT, VACANCY), (1, 2), "Annual Q4 outcome")
    frame = pd.DataFrame(quarterly_rows + annual_rows)
    frame["p_holm_within_grain"] = frame.groupby("grain")["p_value"].transform(
        lambda p: multipletests(p, method="holm")[1],
    )
    study.save_table("lagged_operational_associations", frame)
    primary = frame.loc[frame["outcome"].eq(ED) & frame["lag"].eq(1)].iloc[0]
    supported = int(frame["p_holm_within_grain"].lt(.05).sum())
    study.add("PB-12", "AP-LAG", f"Ten points higher ICU occupancy in the prior quarter corresponded to "
              f"{primary.coefficient:+.2f} points in four-hour ED performance (95% CI "
              f"{primary.ci_low:+.2f} to {primary.ci_high:+.2f}). "
              f"{supported} of {len(frame)} lag estimates had Holm-adjusted p < 0.05 within their frequency.",
              {"primary": primary.to_dict(), "adjusted_p_below_0_05": supported, "lag_tests": len(frame)},
              "ED percentage points per 10 earlier ICU points", tier=MODEL,
              formula=primary.formula, source=LINKED_SOURCE, period=PERIOD,
              filters="Quarterly lags 1, 2 and 4; prior calendar-year ICU means for Q4 surveys at 1 and 2 years",
              aggregation=REGION_AGG, n=primary.n, function="src.phase1b_relationships.lagged_associations",
              interval=[primary.ci_low, primary.ci_high],
              limitations="These are lagged associations, with residual confounding and serial dynamics. "
              "The estimates do not establish that earlier ICU occupancy caused a later outcome.")


def _categorical_test(frame, metric, category, controls, comparison, label):
    result, sample = fit_clustered(frame, metric, [], "system_id", controls=controls, categorical=(category,))
    selector = result.params.index.str.startswith(f"C({category})[")
    names = result.params.index[selector]
    if not len(names):
        raise ValueError(f"No contrasts can be estimated for {category} in {comparison}")
    test = result.f_test(np.eye(len(result.params))[selector])
    bounds = result.conf_int()
    period_col = "year_quarter" if "year_quarter" in frame else "year"
    period = frame[period_col].agg(["min", "max"])
    reference = sorted(sample[category].unique())[0]
    main = {"question": label, "outcome": metric, "cut": comparison, "test": "Cluster-robust joint F",
            "cluster": "system_id", "statistic": float(test.fvalue), "p_value": float(test.pvalue),
            "df_num": float(test.df_num), "df_denom": float(test.df_denom),
            "n": int(result.nobs), "clusters": int(sample["system_id"].nunique()), "reference": str(reference),
            "period": f"{period['min']}–{period['max']}", "formula": result.model.formula}
    contrasts = [{"question": label, "outcome": metric, "cut": comparison, "term": name,
                  "reference": str(reference), "coefficient": result.params[name], "std_error": result.bse[name],
                  "ci_low": bounds.loc[name, 0],
                  "ci_high": bounds.loc[name, 1], "outcome_unit": _outcome_unit(metric), "n": main["n"],
                  "clusters": main["clusters"], "period": main["period"], "cluster": main["cluster"]}
                 for name in names]
    return main, contrasts


def _numeric_test(row, question):
    return {"question": question, "outcome": row["outcome"], "cut": "All region-years", "test": "Cluster-robust t",
            "statistic": row["coefficient"] / row["std_error"] if row["std_error"] > 0 else np.nan,
            "p_value": row["p_value"], "reference": "Continuous predictor",
            "term": row["term"], "coefficient": row["coefficient"], "std_error": row["std_error"],
            "ci_low": row["ci_low"], "ci_high": row["ci_high"],
            "outcome_unit": _outcome_unit(row["outcome"]), "predictor_unit": _predictor_unit(row["term"]),
            "n": row["n"], "clusters": row["clusters"], "cluster": row["cluster"],
            "period": YEAR_SPAN, "formula": row["formula"]}


def null_diagnostics(inputs: Phase1AInputs, study: Study) -> None:
    annual, quarter = pd.DataFrame(inputs.data.region_year), pd.DataFrame(inputs.data.quarterly)
    annual[SPENDING] = np.log2(annual["health_spend_per_capita_usd"].where(annual["health_spend_per_capita_usd"] > 0))
    tests, contrasts = [], []
    for outcome in (ICU, ED, WAIT, READMIT, LENGTH):
        test, estimates = _categorical_test(annual, outcome, "area_type", ("country_id", "year"),
                                            "All region-years", "Area type")
        tests.append(test)
        contrasts.extend(estimates)
    # Joint year-phase labels avoid duplicating the post-pandemic year indicators.
    quarter["year_phase"] = quarter["year"].astype(str) + " " + quarter["pandemic_phase"]
    cuts = [
        ("All quarters", quarter, ("country_id", "year_phase")),
        ("Complete pre-pandemic years", quarter[quarter["year"] < 2020], ("country_id", "year")),
        ("Post-pandemic years", quarter[quarter["pandemic_phase"].eq("Post-Pandemic")], ("country_id", "year")),
    ]
    for cut, sample, controls in cuts:
        for outcome in (ICU, ED, WAIT, RESP):
            test, estimates = _categorical_test(sample, outcome, "quarter", controls, cut, "Calendar quarter")
            tests.append(test)
            contrasts.extend(estimates)

    effects = study.tables["controlled_estimates"]
    bed = effects.query("income_group == 'All countries' and specification == 'Full adjustment' and cluster == 'system_id'").loc[
        lambda rows: rows["term"].eq(BEDS) & rows["outcome"].eq(READMIT)
    ].iloc[0].to_dict()
    doctor, = [row for row in _ols(annual, BURNOUT, [DOCTORS, NURSES, VACANCY, SPENDING, BEDS, RESP],
                                  "All countries", "Full adjustment", "system_id") if row["term"] == DOCTORS]
    tests.extend([_numeric_test(bed, "Beds versus readmissions"), _numeric_test(doctor, "Doctors versus burnout")])
    results = pd.DataFrame(tests)
    results["p_holm"] = multipletests(results["p_value"], method="holm")[1]
    results["diagnosis"] = np.where(results["p_holm"].lt(.05), "Signal in this cut", "Inconclusive")
    study.save_table("null_diagnostics", results)
    study.save_table("null_category_contrasts", pd.DataFrame(contrasts))
    area = results[results["question"].eq("Area type")]
    season = results[results["question"].eq("Calendar quarter")]
    stable = season[season["cut"].ne("All quarters")]
    same_outcome_signals = stable[stable["p_holm"].lt(.05)].groupby("outcome")["cut"].nunique().ge(2).sum()
    doctor_row = results[results["question"].eq("Doctors versus burnout")].iloc[0]
    area_signals = int(area["p_holm"].lt(.05).sum())
    study.add("PB-13", "BR-29", f"Area type cleared the diagnostic threshold in {area_signals} of {len(area)} "
              f"outcomes. {same_outcome_signals} of {stable['outcome'].nunique()} metrics showed adjusted calendar-quarter "
              "signals in both stable periods.",
              {"area_signals": area_signals, "area_outcomes": len(area), "repeatable_calendar_signals": int(same_outcome_signals),
               "stable_period_outcomes": int(stable["outcome"].nunique()), "beds_readmissions": results.iloc[-2].to_dict(),
               "doctors_burnout": doctor_row.to_dict()},
              "diagnostic tests and regression units", tier=MODEL,
              formula="Country- and time-adjusted cluster-robust t or joint F tests; Holm p across all diagnostic cuts",
              source=LINKED_SOURCE, period=PERIOD, filters="All region-years and quarterly full, pre- and post-pandemic cuts",
              aggregation=REGION_AGG, n=len(annual), function="src.phase1b_relationships.null_diagnostics",
              interval={"beds": [bed["ci_low"], bed["ci_high"]], "doctors": [doctor["ci_low"], doctor["ci_high"]]},
              limitations=SEASONAL_LIMIT + " Inconclusive results do not establish equivalence.")
