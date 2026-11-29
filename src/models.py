import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr
import statsmodels.formula.api as smf

from .analysis import BURNOUT, RESP, SPEND, VACANCY, WAIT
from .config import SEED
from .data import PreparedData
from .evidence import LINKED_SOURCE, MODEL, REGION_AGG, STAFF_SOURCE, Study


LENGTH = "avg_length_of_stay_days"
BEDS = "beds_per_1000"
SPENDING = "log2_spend"
BASE = [SPENDING, BEDS]
CONTROLLED = BASE + [VACANCY, BURNOUT, "doctors_per_1000", "nurses_per_1000", RESP, "diabetes_prevalence_pct"]
BOOTSTRAP_REPLICATES = 499


def _correlations(frame, x, y):
    sample = frame[["system_id", x, y]].dropna()
    blocks = [group[[x, y]].to_numpy() for _, group in sample.groupby("system_id")]
    if len(blocks) < 2 or sample[[x, y]].nunique().min() < 2:
        raise ValueError("Correlation requires variation and multiple sampled regions")
    rng = np.random.default_rng(SEED)
    estimates = np.empty((BOOTSTRAP_REPLICATES, 2))
    for index, selected in enumerate(rng.integers(len(blocks), size=(BOOTSTRAP_REPLICATES, len(blocks)))):
        values = np.concatenate([blocks[block] for block in selected])
        estimates[index, 0] = np.corrcoef(values, rowvar=False)[0, 1]
        estimates[index, 1] = spearmanr(values[:, 0], values[:, 1]).statistic
    bounds = np.nanquantile(estimates, [0.025, 0.975], axis=0).T
    pairs = [(name, result.statistic, lower, upper)
             for (name, result), (lower, upper) in zip(
                 [("Pearson", pearsonr(sample[x], sample[y])), ("Spearman", spearmanr(sample[x], sample[y]))],
                 bounds, strict=True,
             )]
    return [{"method": method, "coefficient": value, "ci_low": low, "ci_high": high,
             "n": len(sample), "clusters": len(blocks)} for method, value, low, high in pairs]


def fit_clustered(frame, outcome, terms, cluster, *, controls=("country_id", "year"), categorical=()):
    columns = list(dict.fromkeys([outcome, cluster, *terms, *controls, *categorical]))
    sample = frame[columns].dropna()
    formula = f"{outcome} ~ " + " + ".join([*terms, *(f"C({column})" for column in (*controls, *categorical))])
    result = smf.ols(formula, data=sample).fit(
        cov_type="cluster", cov_kwds={"groups": sample[cluster], "use_correction": True}, use_t=True,
    )
    if result.model.rank < len(result.params):
        raise ValueError(f"Cannot report coefficients from a rank-deficient model: {formula}")
    return result, sample


def _ols(frame, outcome, terms, comparison, label, cluster, *, controls=("country_id", "year")):
    result, sample = fit_clustered(frame, outcome, terms, cluster, controls=controls)
    formula = result.model.formula
    bounds = result.conf_int().loc[terms]
    return [{"outcome": outcome, "income_group": comparison, "specification": label, "cluster": cluster,
             "n": int(result.nobs), "clusters": int(sample[cluster].nunique()), "term": term,
             "coefficient": result.params[term], "std_error": result.bse[term],
             "ci_low": bounds.loc[term, 0], "ci_high": bounds.loc[term, 1],
             "p_value": result.pvalues[term], "r_squared": result.rsquared, "formula": formula}
            for term in terms]


def statistical_models(data: PreparedData, study: Study, *, outcomes=(WAIT, LENGTH), extra_controls=()) -> None:
    staff = pd.DataFrame(data.workforce)
    correlations = study.save_table("vacancy_burnout_correlations", pd.DataFrame(
        _correlations(staff, VACANCY, BURNOUT),
    ))
    pearson, spearman = list(correlations.itertuples(index=False))
    study.add("F-13", "BR-13", f"Across {pearson.n:,} region-surveys, vacancy and burnout were positively associated "
              f"(Pearson {pearson.coefficient:.2f}, Spearman {spearman.coefficient:.2f}).",
              {row.method: row.coefficient for row in (pearson, spearman)}, "correlation",
              formula="Pearson on observed values and Spearman on ranks with paired region-block bootstrap intervals",
              source=STAFF_SOURCE, period="2018–2024", filters="All complete region-year vacancy/burnout pairs",
              aggregation=REGION_AGG, n=pearson.n, function="src.models.statistical_models",
              interval={row.method: [row.ci_low, row.ci_high] for row in (pearson, spearman)},
              assumptions=f"95% percentile intervals from {BOOTSTRAP_REPLICATES} region-block resamples with fixed seed {SEED}.",
              limitations="Pooled association includes between-region and time differences. It does not identify a causal effect.")

    annual = pd.DataFrame(data.region_year)
    annual[SPENDING] = np.log2(annual[SPEND].where(annual[SPEND] > 0))
    records = []
    controlled = [*CONTROLLED, *extra_controls]
    for outcome in outcomes:
        records.extend(_ols(annual, outcome, BASE, "All countries", "Basic adjustment", "system_id"))
        records.extend(_ols(annual, outcome, controlled, "All countries", "Full adjustment", "system_id"))
        records.extend(_ols(annual, outcome, controlled, "All countries", "Full adjustment", "country_id"))
        for income, subset in annual.groupby("income_group"):
            records.extend(_ols(subset, outcome, controlled, income, "Full adjustment", "system_id"))
    results = study.save_table("controlled_estimates", pd.DataFrame(records))
    primary = results[
        results["specification"].eq("Full adjustment") & results["income_group"].eq("All countries")
        & results["cluster"].eq("system_id")
    ]
    wait_vacancy = primary[primary["outcome"].eq(WAIT) & primary["term"].eq(VACANCY)].iloc[0]
    study.add("F-28", "BR-28",
              f"A one-percentage-point higher vacancy rate was associated with {wait_vacancy.coefficient:+.2f} weeks "
              f"of elective wait after adjustment (95% CI {wait_vacancy.ci_low:+.2f} to {wait_vacancy.ci_high:+.2f}).",
              primary[["outcome", "term", "coefficient", "ci_low", "ci_high", "clusters", "n"]].to_dict("records"),
              "outcome units per predictor unit", tier=MODEL,
              formula=f"Separate OLS for {', '.join(outcomes)}, with country and year fixed effects",
              source=LINKED_SOURCE, period="2018–2024", filters="Complete-case region-years with positive spending",
              aggregation=REGION_AGG, n=wait_vacancy.n, function="src.models.statistical_models",
              interval=[wait_vacancy.ci_low, wait_vacancy.ci_high],
              assumptions="Region-clustered 95% t intervals. Spend is log2 transformed, so its coefficient is per doubling.",
              limitations="Vacancy, burnout, staffing and illness are observational covariates. Unmeasured case mix, costs and local trends may confound associations.")

    spend_specs = results.loc[results["outcome"].eq(LENGTH) & results["term"].eq(SPENDING)
                               & results["income_group"].eq("All countries")
                               & results["cluster"].eq("system_id")].set_index("specification")
    basic, full = spend_specs.loc["Basic adjustment"], spend_specs.loc["Full adjustment"]
    study.add("F-37", "BR-28",
              f"The length-of-stay coefficient per doubling of spending changed from {basic.coefficient:+.2f} days "
              f"with basic adjustment to {full.coefficient:+.2f} days with workforce and illness covariates.",
              {"basic_days": basic.coefficient, "full_days": full.coefficient,
               "change_days": full.coefficient - basic.coefficient}, "days per doubling of spending", tier=MODEL,
              formula="Difference between the logged spending coefficients in the basic and full models",
              source=LINKED_SOURCE, period="2018–2024", filters="All countries with region clustering",
              aggregation=REGION_AGG, n=full.n, function="src.models.statistical_models",
              interval={"basic": [basic.ci_low, basic.ci_high], "full": [full.ci_low, full.ci_high]},
              limitations="Model sensitivity describes a change in association. It cannot establish causal confounding.")

    key_terms = primary[primary["term"].isin([SPENDING, BEDS, VACANCY, BURNOUT])]
    null = key_terms[(key_terms["ci_low"] <= 0) & (key_terms["ci_high"] >= 0)]
    if not null.empty:
        row = null.iloc[0]
        outcome_label = {WAIT: "elective waits", LENGTH: "length of stay", "ed_4hr_pct": "ED four-hour performance",
                         "readmission_30d_pct": "readmissions"}[row.outcome]
        term_label = {SPENDING: "A doubling of spending", BEDS: "One additional bed per 1,000 people",
                      VACANCY: "A percentage-point increase in vacancies",
                      BURNOUT: "A one-point increase in burnout"}[row.term]
        description = (f"{term_label} had an inconclusive adjusted association with {outcome_label} "
                       f"(95% CI {row.ci_low:+.2f} to {row.ci_high:+.2f}).")
        interval = [row.ci_low, row.ci_high]
    else:
        description = "The main adjusted spending, beds, vacancy and burnout coefficients had 95% intervals excluding zero."
        interval = None
    study.add("F-29", "BR-29", description, null[["outcome", "term", "coefficient", "ci_low", "ci_high", "n"]].to_dict("records"),
              "outcome units per predictor unit", tier=MODEL,
              formula="Identify main adjusted estimates whose region-clustered 95% interval includes zero",
              source=LINKED_SOURCE, period="2018–2024", filters="All countries, full adjustment, four prespecified predictors",
              aggregation=REGION_AGG, n=wait_vacancy.n, function="src.models.statistical_models",
              interval=interval, limitations="An interval including zero is compatible with several effect sizes. These are exploratory comparisons.")
