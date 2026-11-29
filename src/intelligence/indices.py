import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.analysis import ED, ICU, SPEND, WAIT
from src.config import BASELINE, BRIEF_ANNUAL_BASELINE_YEAR
from src.indices import _score


VACANCY = "vacancy_rate_pct"
BURNOUT = "burnout_index"
BASELINE_YEARS = (2018, 2019)
CSI_WEIGHTS = {
    "Primary": {ICU: .25, WAIT: .25, ED: .20, VACANCY: .15, BURNOUT: .15},
    "Equal": {ICU: .20, WAIT: .20, ED: .20, VACANCY: .20, BURNOUT: .20},
    "Access focused": {ICU: .20, WAIT: .35, ED: .25, VACANCY: .10, BURNOUT: .10},
    "Workforce focused": {ICU: .20, WAIT: .20, ED: .10, VACANCY: .25, BURNOUT: .25},
}
TOLERANCE = {ICU: 1.0, WAIT: .5, ED: 1.0, VACANCY: .5, BURNOUT: 2.0}
ADVERSE = {ICU: 1, WAIT: 1, ED: -1, VACANCY: 1, BURNOUT: 1}
CSI_CLASSES = ("Lower", "Moderate", "Elevated", "High")
REI_WEIGHTS = {ED: .25, WAIT: -.25, "avg_length_of_stay_days": -.25, "readmission_30d_pct": -.25}
REI_INPUTS = (
    "log2_spending", "doctors_per_1000", "nurses_per_1000", "beds_per_1000",
    "respiratory_illness_pct", "diabetes_prevalence_pct", "cardiovascular_prevalence_pct",
    "cancer_incidence_per_100k",
)
COUNTRY = ["iso3", "country_name", "income_group"]
REGION = [*COUNTRY, "system_id", "system_code", "system_name", "population_thousands"]
REI_ALPHA = 10.0


def population_mean(rows, keys, measures):
    """Use the available positive population independently for each requested measure."""
    population = rows["population_thousands"].where(rows["population_thousands"].gt(0))
    values = rows[measures]
    groups = [rows[key] for key in keys]
    numerator = values.mul(population, axis=0).groupby(groups).sum(min_count=1)
    weights = values.notna().mul(population, axis=0).groupby(groups).sum(min_count=1)
    return numerator.div(weights.where(weights.gt(0))).reset_index()


def annual_csi(annual):
    if not annual["year"].eq(annual["survey_year"]).all() or annual.duplicated(["system_id", "year"]).any():
        raise ValueError("CSI requires one correctly aligned workforce survey per region-year.")
    metrics = list(ADVERSE)
    baseline = annual.loc[annual["year"].isin(BASELINE_YEARS), metrics]
    center = baseline.mean()
    scale = baseline.std(ddof=0)
    z = (annual[metrics] - center).div(scale.where(scale.gt(0))).mul(pd.Series(ADVERSE))
    normalized = (50 + (50 / 3) * z.clip(-3, 3))
    ref = pd.DataFrame({"indicator": metrics, "reference_mean": center[metrics].to_numpy(),
                        "reference_sd": scale[metrics].to_numpy(), "direction": list(ADVERSE.values()),
                        "reference_n": baseline[metrics].count().to_numpy()})
    levels = []
    for name, weights in CSI_WEIGHTS.items():
        contributions = normalized.mul(pd.Series(weights))
        columns = [f"{metric}_contribution" for metric in metrics]
        detail = contributions.set_axis(columns, axis=1)
        region = pd.concat([annual[[*REGION, "year"]], detail], axis=1).assign(
            score=_score(normalized, weights), weights=name, grain="Region"
        )
        country = population_mean(region.dropna(subset=["score"]), [*COUNTRY, "year"], [*columns, "score"])
        levels.extend([region, country.assign(weights=name, grain="Country")])
    scores = pd.concat(levels, ignore_index=True)
    scores["classification"] = pd.cut(scores["score"], [-np.inf, 35, 55, 70, np.inf],
                                      labels=CSI_CLASSES, right=False)
    scores["rank"] = scores.groupby(["grain", "year", "weights"])["score"].rank(method="min", ascending=False)
    return scores, ref, ranking_stability(scores)


def ranking_stability(scores):
    """Compare rankings on identical complete observations within each year and grain."""
    records = []
    for (grain, year), rows in scores.groupby(["grain", "year"]):
        unit = "iso3" if grain == "Country" else "system_id"
        base = rows.loc[rows["weights"].eq("Primary")].set_index(unit)["score"]
        for name in list(CSI_WEIGHTS)[1:]:
            alternate = rows.loc[rows["weights"].eq(name)].set_index(unit)["score"]
            paired = pd.concat([base.rename("primary"), alternate.rename("alternate")], axis=1).dropna()
            rho = spearmanr(paired["primary"], paired["alternate"]).statistic if paired.nunique().min() > 1 else np.nan
            rank_move = paired.rank(method="min", ascending=False).diff(axis=1)["alternate"].abs()
            records.append({"grain": grain, "year": year, "weights": name, "n": len(paired), "rho": rho,
                            "median_rank_change": rank_move.median(), "largest_rank_change": rank_move.max()})
    return pd.DataFrame(records)


def recovery(annual_country, country_quarters, official_ranks):
    staffing = [VACANCY, BURNOUT]
    performance = [ICU, WAIT, ED]
    quarterly_reference = country_quarters[country_quarters["pandemic_phase"].eq(BASELINE)]
    phase_reference = quarterly_reference.groupby("iso3")[performance].mean()
    staff_reference = annual_country[annual_country["year"].isin(BASELINE_YEARS)].groupby("iso3")[staffing].mean()
    reference = phase_reference.join(staff_reference).melt(ignore_index=False, var_name="indicator",
                                                           value_name="baseline").reset_index()
    long = annual_country.melt(id_vars=[*COUNTRY, "year"], value_vars=list(ADVERSE),
                               var_name="indicator", value_name="observed")
    long = long.merge(reference, on=["iso3", "indicator"], how="left", validate="many_to_one")
    long["adverse_gap"] = (long["observed"] - long["baseline"]) * long["indicator"].map(ADVERSE)
    shocks = (long.loc[long["year"].ge(2020), ["iso3", "indicator", "adverse_gap"]]
              .groupby(["iso3", "indicator"], as_index=False)["adverse_gap"].max()
              .rename(columns={"adverse_gap": "worst_gap"}))
    long = long.merge(shocks, on=["iso3", "indicator"], how="left", validate="many_to_one")
    long["tolerance"] = long["indicator"].map(TOLERANCE)
    long["meaningful_disruption"] = long["worst_gap"].ge(long["tolerance"])
    valid = long["worst_gap"].where(long["meaningful_disruption"])
    long["recovery_pct"] = 100 * (1 - long["adverse_gap"].div(valid))
    long["baseline_attained"] = long["adverse_gap"].le(0).where(long["adverse_gap"].notna())
    post = long[long["year"].ge(2020)].copy()
    summary = post.groupby([*COUNTRY, "year"], as_index=False).agg(
        hri_pct=("recovery_pct", "mean"), scored_indicators=("recovery_pct", "count"),
        baseline_indicators=("baseline_attained", "sum"), observed_indicators=("adverse_gap", "count"),
    )
    summary["hri_pct"] = summary["hri_pct"].where(summary["scored_indicators"].ge(3))
    summary = summary.merge(official_ranks[["iso3", "recovery_status", "recovery_gap_weeks",
                                            "wait_2019_weeks", "wait_2024_weeks"]],
                            on="iso3", how="left", validate="many_to_one")
    summary.loc[summary["year"].ne(2024), ["recovery_status", "recovery_gap_weeks",
                                           "wait_2019_weeks", "wait_2024_weeks"]] = None
    flags = post.assign(baseline_return=post["baseline_attained"].eq(True)).pivot(
        index=["iso3", "year"], columns="indicator", values="baseline_return").reset_index()
    summary = summary.merge(flags, on=["iso3", "year"], validate="one_to_one")
    acute = summary[ICU] & summary[ED]
    staff = summary[VACANCY] & summary[BURNOUT]
    elective = summary[WAIT].where(summary["year"].ne(2024), summary["recovery_status"].eq("Full recovery"))
    courses = post.pivot(index=["iso3", "year"], columns="indicator", values="recovery_pct").reset_index()
    summary = summary.merge(courses.rename(columns={metric: f"course_{metric}" for metric in ADVERSE}),
                            on=["iso3", "year"], validate="one_to_one")
    acute_progress = summary[[f"course_{metric}" for metric in (ICU, ED)]].mean(axis=1)
    workforce_progress = summary[[f"course_{metric}" for metric in staffing]].mean(axis=1)
    wait_progress = summary[f"course_{WAIT}"]
    summary["archetype"] = np.select(
        [summary["observed_indicators"].lt(len(ADVERSE)), acute & staff & elective,
         summary["hri_pct"].isna(), summary["hri_pct"].lt(50),
         acute_progress.sub(wait_progress).ge(20), workforce_progress.sub(acute_progress).ge(20)],
        ["Incomplete observations", "Broad baseline return", "Limited meaningful disruption",
         "Less than half reversed", "Acute care ahead of elective access", "Workforce ahead of acute care"],
        default="Mixed recovery",
    )
    return long, summary.drop(columns=[*ADVERSE, *(f"course_{metric}" for metric in ADVERSE)])


def _regression_stats(y, predicted, baseline):
    residual = y - predicted
    centered = y - y.mean()
    squared_total = (centered ** 2).sum()
    return {"n": len(y), "mae": np.abs(residual).mean(), "rmse": np.sqrt((residual ** 2).mean()),
            "mean_residual": residual.mean(),
            "r2": 1 - (residual ** 2).sum() / squared_total if squared_total > 0 else np.nan,
            "peer_mean_mae": np.abs(y - baseline).mean(), "residual_prediction_r": residual.corr(predicted)}


def resource_efficiency(annual):
    source = annual.assign(log2_spending=np.log2(annual[SPEND].where(annual[SPEND].gt(0))))
    regional, diagnostics, reference = [], [], []
    outcomes = list(REI_WEIGHTS)
    for peer, group in source.groupby("income_group"):
        base = group[group["year"].isin(BASELINE_YEARS)]
        sd = base[outcomes].std(ddof=0)
        composite = _score((group[outcomes] - base[outcomes].mean()).div(sd.where(sd.gt(0))), REI_WEIGHTS)
        eligible = group.assign(observed=composite).dropna(subset=[*REI_INPUTS, "observed"])
        train = eligible[eligible["year"].le(2022)]
        if len(train) <= len(REI_INPUTS) + 1:
            continue
        estimator = make_pipeline(StandardScaler(), Ridge(alpha=REI_ALPHA))
        estimator.fit(train[list(REI_INPUTS)], train["observed"])
        for indicator in outcomes:
            reference.append({"income_group": peer, "indicator": indicator, "mean": base[indicator].mean(),
                              "sd": sd[indicator], "reference_n": base[indicator].count(), "weight": REI_WEIGHTS[indicator]})
        for year, subset in eligible[eligible["year"].ge(2023)].groupby("year"):
            cols = [*REGION, "year", *REI_INPUTS, *outcomes, "observed"]
            estimated = subset[cols].copy()
            estimated["expected"] = estimator.predict(subset[list(REI_INPUTS)])
            estimated["rei"] = estimated["observed"] - estimated["expected"]
            diagnostics.append({"income_group": peer, "year": year, "training_n": len(train),
                                **_regression_stats(estimated["observed"], estimated["expected"], train["observed"].mean())})
            regional.append(estimated)
    region = pd.concat(regional, ignore_index=True)
    country = population_mean(region, [*COUNTRY, "year"], ["observed", "expected", "rei"])
    scores = pd.concat([region.assign(grain="Region"), country.assign(grain="Country")], ignore_index=True)
    scores["rank"] = scores.groupby(["grain", "income_group", "year"])["rei"].rank(method="min", ascending=False)
    return scores, pd.DataFrame(diagnostics), pd.DataFrame(reference)
