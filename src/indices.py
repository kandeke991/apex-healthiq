import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from .analysis import ED, ICU, SPEND, WAIT
from .config import BASELINE
from .data import PreparedData, weighted_means
from .evidence import LINKED_SOURCE, MODEL, PERF_SOURCE, Study


STRAIN_WEIGHT_SETS = {
    "Primary": {ICU: .40, ED: -.30, WAIT: .30},
    "Balanced": {ICU: 1 / 3, ED: -1 / 3, WAIT: 1 / 3},
    "Access focused": {ICU: .25, ED: -.35, WAIT: .40},
}
EFFICIENCY_WEIGHT_SETS = {
    "Primary": {ED: .25, WAIT: -.30, "avg_length_of_stay_days": -.20, "readmission_30d_pct": -.25},
    "Balanced": {ED: .25, WAIT: -.25, "avg_length_of_stay_days": -.25, "readmission_30d_pct": -.25},
    "Readmissions focused": {ED: .20, WAIT: -.25, "avg_length_of_stay_days": -.15, "readmission_30d_pct": -.40},
}
RESOURCES = ["log2_spend", "doctors_per_1000", "nurses_per_1000"]
MINIMUM_SHOCK = .10
COUNTRY_KEYS = ["iso3", "country_name", "income_group"]


def _standardize(values, reference):
    scale = reference.std(ddof=0)
    return (values - reference.mean()) / scale.where(scale > 0)


def _score(values, weights):
    return values.mul(pd.Series(weights)).sum(axis=1, min_count=len(weights))


def _country_average(frame, dimensions, column):
    keys = COUNTRY_KEYS + dimensions
    trimmed = frame.dropna(subset=[column])
    rows = trimmed[keys + ["population_thousands", column]].to_dict("records")
    return pd.DataFrame(weighted_means(rows, keys, [column]), columns=keys + [column])


def _strain_and_recovery(quarterly, weights):
    columns = list(weights)
    baseline = quarterly.loc[quarterly["pandemic_phase"].eq(BASELINE), columns]
    values = _standardize(quarterly[columns], baseline)
    frame = quarterly.assign(strain=_score(values, weights))
    country = _country_average(frame, ["year"], "strain")
    current = country[country["year"] == 2024].drop(columns="year")
    phases = _country_average(frame, ["pandemic_phase"], "strain").pivot(
        index=COUNTRY_KEYS, columns="pandemic_phase", values="strain",
    )
    shock = phases["Acute Pandemic"] - phases[BASELINE]
    recovery = (100 * (phases["Acute Pandemic"] - phases["Post-Pandemic"]) / shock.where(shock > MINIMUM_SHOCK))
    phase_scores = pd.DataFrame({"recovery": recovery, "acute_shock": shock,
                                 "post_gap_to_baseline": phases["Post-Pandemic"] - phases[BASELINE]})
    return current.merge(phase_scores.reset_index(), on=COUNTRY_KEYS, how="outer", validate="one_to_one")


def _efficiency(annual, weights):
    frames = []
    outcome_cols = list(weights)
    for _, peer in annual.groupby("income_group"):
        reference = peer[peer["year"].isin([2018, 2019])]
        resource = _standardize(peer[RESOURCES], reference[RESOURCES])
        outcome = _score(_standardize(peer[outcome_cols], reference[outcome_cols]), weights)
        complete = resource.notna().all(axis=1) & outcome.notna()
        train = complete & peer["year"].isin([2018, 2019])
        target = complete & peer["year"].eq(2024)
        training = resource.loc[train].to_numpy()
        if len(training) < len(RESOURCES) + 2:
            continue
        design = np.column_stack([np.ones(len(training)), training])
        coefficients = np.linalg.lstsq(design, outcome.loc[train].to_numpy(), rcond=None)[0]
        testing = resource.loc[target].to_numpy()
        expected = np.column_stack([np.ones(len(testing)), testing]) @ coefficients
        frames.append(peer.loc[target].assign(efficiency=outcome.loc[target].to_numpy() - expected))
    if not frames:
        return pd.DataFrame(columns=COUNTRY_KEYS + ["efficiency"])
    return _country_average(pd.concat(frames), [], "efficiency")


def _rank_stability(scores):
    records = []
    for metric in ("strain", "recovery", "efficiency"):
        keys = ["iso3", "income_group"]
        primary = scores.loc[scores["weights"].eq("Primary"), keys + [metric]]
        for name, alternate in scores[~scores["weights"].eq("Primary")].groupby("weights"):
            paired = primary.merge(alternate[keys + [metric]], on=keys, suffixes=("_main", "_alt"),
                                   validate="one_to_one").dropna()
            comparisons = paired.groupby("income_group") if metric == "efficiency" else [("All countries", paired)]
            for peer, rows in comparisons:
                pair = rows[[f"{metric}_main", f"{metric}_alt"]]
                rho = None if len(pair) < 2 or pair.nunique().min() < 2 else spearmanr(pair.iloc[:, 0], pair.iloc[:, 1]).statistic
                records.append({"index": metric, "peer": peer, "alternate_weights": name,
                                "spearman_rho": rho, "n": len(rows)})
    return pd.DataFrame(records)


def indices(data: PreparedData, study: Study) -> None:
    quarterly = pd.DataFrame(data.quarterly)
    annual = pd.DataFrame(data.region_year)
    annual["log2_spend"] = np.log2(annual[SPEND].where(annual[SPEND] > 0))
    alternative_names = {"Primary": "Primary", "Balanced": "Balanced", "Access focused": "Readmissions focused"}
    frames = []
    for name, strain_weights in STRAIN_WEIGHT_SETS.items():
        resource_config = alternative_names[name]
        efficiency = _efficiency(annual, EFFICIENCY_WEIGHT_SETS[resource_config])
        scores = _strain_and_recovery(quarterly, strain_weights)
        frames.append(scores.merge(efficiency, on=COUNTRY_KEYS, how="left", validate="one_to_one").assign(
            weights=name, efficiency_weights=resource_config,
        ))
    all_scores = study.save_table("index_scores", pd.concat(frames, ignore_index=True))
    primary = all_scores[all_scores["weights"] == "Primary"]
    stability = study.save_table("index_rank_stability", _rank_stability(all_scores))
    highest = primary.loc[primary["strain"].idxmax()]
    most_recovered = primary.loc[primary["recovery"].idxmax()]
    study.add("F-27", "BR-27", f"{highest.country_name} ranked highest on 2024 capacity strain and "
              f"{most_recovered.country_name} recovered the largest share of its acute increase in strain.",
              {"highest_2024_strain": {"iso3": highest.iso3, "score": highest.strain},
               "highest_recovery": {"iso3": most_recovered.iso3, "score_pct": most_recovered.recovery},
               "rank_stability_minimum_rho": stability["spearman_rho"].min(),
               "countries_scored_for_recovery": int(primary["recovery"].count())},
              "standardized score and % of acute shock",
              formula="Strain is a weighted signed z-score. Recovery is 100 × (acute − post) / (acute − pre).",
              source=PERF_SOURCE, period="Pre-pandemic reference, acute, 2023–24 post phase and 2024 strain",
              filters="Complete composite inputs and a positive acute shock greater than 0.10 for recovery",
              aggregation="Equal-region-quarter reference and population-weighted country scores",
              n=len(primary), function="src.indices.indices",
              assumptions=f"Strain weights by specification: {STRAIN_WEIGHT_SETS}",
              limitations="Both indices are project-developed. Recovery can exceed 100% or fall below zero.")

    eligible = primary.dropna(subset=["efficiency"])
    best = eligible.loc[eligible.groupby("income_group")["efficiency"].idxmax()]
    efficiency_rank = stability[stability["index"] == "efficiency"]
    study.add("F-35", "BR-27", "The Resource Efficiency Index identifies higher service-performance scores relative "
              "to recorded spending and staffing within each income group.",
              {"highest_within_peer": best.set_index("income_group")[["iso3", "efficiency"]].to_dict("index"),
               "minimum_within_peer_rank_rho": efficiency_rank["spearman_rho"].min()},
              "standardized service-score residual", tier=MODEL,
              formula="2024 service-score composite minus the prediction of the 2018–2019 within-peer resource regression",
              source=LINKED_SOURCE, period="2018–2019 normalization and model fit. 2024 scored.",
              filters="Complete outcomes and inputs with positive spending. National comparisons stay within income group.",
              aggregation="Equal-region-year peer reference and population-weighted country scores",
              n=int(primary["efficiency"].count()), function="src.indices.indices",
              assumptions=f"Service weights by specification: {EFFICIENCY_WEIGHT_SETS}. Inputs are log2 spending and doctors and nurses per 1,000.",
              limitations="Project-developed residual benchmark. Volumes, case mix and PPP costs are absent. Shorter stays alone are not evidence of efficiency or avoided waste.")
