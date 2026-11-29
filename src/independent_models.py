from collections import defaultdict
from math import log2
import re

import numpy as np
import pandas as pd
from scipy.stats import f, t

from .config import MEASUREMENT_UNITS


FIELDS = ("coefficient", "std_error", "ci_low", "ci_high", "p_value", "n", "clusters")
MODEL_RTOL = 1e-7
MODEL_ATOL = 1e-8


def close(actual, expected, label):
    if not np.allclose(actual, expected, rtol=MODEL_RTOL, atol=MODEL_ATOL):
        raise ValueError(f"Independent model refit differs for {label}: {actual!r} versus {expected!r}")


def _fit(frame, formula, cluster):
    outcome, rhs = map(str.strip, formula.split("~"))
    terms = [term.strip() for term in rhs.split("+")]
    dependencies = [re.fullmatch(r"C\((\w+)\)", term) for term in terms]
    columns = [match[1] if match else term for term, match in zip(terms, dependencies, strict=True)]
    sample = frame[list(dict.fromkeys([outcome, cluster, *columns]))].dropna()
    design = {"Intercept": np.ones(len(sample))}
    for term, column, categorical in zip(terms, columns, dependencies, strict=True):
        values = sample[column].to_numpy()
        if categorical:
            for level in sorted(set(values))[1:]:
                design[f"{term}[T.{level}]"] = (values == level).astype(float)
        else:
            design[term] = values.astype(float)
    x = np.column_stack(list(design.values()))
    y = sample[outcome].to_numpy(dtype=float)
    inv = np.linalg.pinv(x)
    beta = inv @ y
    residual = y - x @ beta
    groups = sample[cluster].to_numpy()
    unique = np.unique(groups)
    scores = np.vstack([x[groups == key].T @ residual[groups == key] for key in unique])
    adjusted = inv @ inv.T @ scores.T
    n, k = x.shape
    g = len(unique)
    cov = adjusted @ adjusted.T * (g / (g - 1)) * ((n - 1) / (n - k))
    error = np.sqrt(np.diag(cov))
    q = t.ppf(.975, g - 1)
    estimates = {
        term: {"coefficient": beta[i], "std_error": error[i], "ci_low": beta[i]-q*error[i],
               "ci_high": beta[i]+q*error[i], "p_value": 2*t.sf(abs(beta[i]/error[i]), g-1),
               "n": n, "clusters": g}
        for i, term in enumerate(design)
    }
    r2 = 1 - residual @ residual / ((y - y.mean()) @ (y - y.mean()))
    return estimates, beta, cov, list(design), r2


def _check_row(row, expected, label, fields=FIELDS):
    close([row[key] for key in fields], [expected[key] for key in fields], label)


def _outcome_unit(metric):
    return "percentage points" if metric.endswith("_pct") else MEASUREMENT_UNITS[metric]


def _holm(probabilities):
    indices = sorted(range(len(probabilities)), key=probabilities.__getitem__)
    result, maximum = [0.] * len(indices), 0.
    for i, index in enumerate(indices):
        maximum = min(1., max(maximum, probabilities[index] * (len(indices)-i)))
        result[index] = maximum
    return result


def _frames(perf, years, staff):
    workforce = {(row["system_id"], row["year"]): row for row in staff}
    quarter = pd.DataFrame(perf)
    quarter[["year", "system_id", "country_id", "date_id", "quarter"]] = quarter[
        ["year", "system_id", "country_id", "date_id", "quarter"]].astype(int)
    quarter["year_phase"] = quarter["year"].astype(str) + " " + quarter["pandemic_phase"]
    annual = []
    for row in years:
        survey = workforce[(row["system_id"], row["year"])]
        annual.append({**survey, **row, "year": int(row["year"]), "country_id": int(survey["country_id"]),
                       "system_id": int(row["system_id"]),
                       "log2_spend": log2(row["health_spend_per_capita_usd"])})
    return quarter, pd.DataFrame(annual)


def _controlled(annual, sources):
    table = sources.tables["controlled_estimates"]
    result = {}
    for (income, formula, cluster), rows in table.groupby(["income_group", "formula", "cluster"], sort=False):
        sample = annual if income == "All countries" else annual[annual["income_group"] == income]
        estimates, _, _, _, r2 = _fit(sample, formula, cluster)
        for row in rows.to_dict("records"):
            term = row["term"]
            stat = estimates[term]
            key = (income, row["outcome"], row["specification"], cluster, term)
            predictor_unit = ("doubling of annualized USD per person" if term == "log2_spend"
                              else "percentage point" if term.endswith("_pct") else MEASUREMENT_UNITS[term])
            if row["period"] != f"{sample['year'].min()}–{sample['year'].max()}" or (
                row["predictor_unit"], row["outcome_unit"]
            ) != (predictor_unit, _outcome_unit(row["outcome"])):
                raise ValueError(f"Model units or measurement period differ for {key}")
            _check_row(row, stat, key)
            close(row["r_squared"], r2, f"{key} R²")
            result[key] = stat
    return result


def _lags(quarter, annual, sources):
    table = sources.tables["lagged_operational_associations"]
    recalculated = defaultdict(list)
    for row in table.to_dict("records"):
        frame = (quarter if row["lag_unit"] == "quarters" else annual).copy()
        if row["lag_unit"] == "quarters":
            frame["ordinal"] = frame["year"] * 4 + frame["quarter"]
        else:
            frame["ordinal"] = frame["year"]
        observed = dict(zip(zip(frame["system_id"], frame["ordinal"], strict=True),
                            frame["icu_occupancy_pct"], strict=True))
        frame["lagged_icu_per_10pp"] = [
            observed.get((region, ordinal - row["lag"]), np.nan) / 10
            for region, ordinal in zip(frame["system_id"], frame["ordinal"], strict=True)
        ]
        sample = frame[frame["lagged_icu_per_10pp"].notna()]
        if row["lag_unit"] == "quarters":
            lo, hi = sample["year_quarter"].min(), sample["year_quarter"].max()
        else:
            lo, hi = sample["year"].min(), sample["year"].max()
        if row["target_period"] != f"{lo}–{hi}":
            raise ValueError(f"Lag target period differs for {row['outcome']} at lag {row['lag']}")
        if row["outcome_unit"] != _outcome_unit(row["outcome"]) or row["predictor_unit"] != "10 percentage points of earlier ICU occupancy":
            raise ValueError(f"Lag units differ for {row['outcome']} at lag {row['lag']}")
        result, _, _, _, r2 = _fit(frame, row["formula"], row["cluster"])
        candidate = result["lagged_icu_per_10pp"]
        _check_row(row, candidate, (row["outcome"], row["lag"]))
        close(row["r_squared"], r2, "Lag R²")
        recalculated[row["grain"]].append((row, candidate))
    supported = 0
    for group in recalculated.values():
        adjusted = _holm([stat["p_value"] for _, stat in group])
        close([row["p_holm_within_grain"] for row, _ in group], adjusted, "Lag Holm adjustment")
        supported += sum(p < .05 for p in adjusted)
    return supported


def _nulls(quarter, annual, sources):
    rows = sources.tables["null_diagnostics"].to_dict("records")
    contrasts = sources.tables["null_category_contrasts"].to_dict("records")
    indexed = {(row["question"], row["outcome"], row["cut"], row["term"]): row for row in contrasts}
    samples = {
        "All region-years": annual,
        "All quarters": quarter,
        "Complete pre-pandemic years": quarter[quarter["year"] < 2020],
        "Post-pandemic years": quarter[quarter["pandemic_phase"] == "Post-Pandemic"],
    }
    probabilities = []
    for row in rows:
        sample = samples[row["cut"]]
        period = "year_quarter" if row["question"] == "Calendar quarter" else "year"
        if row["period"] != f"{sample[period].min()}–{sample[period].max()}":
            raise ValueError(f"Measurement period differs for {row['question']}")
        estimates, beta, cov, names, _ = _fit(sample, row["formula"], row["cluster"])
        if row["test"] == "Cluster-robust joint F":
            category = "area_type" if row["question"] == "Area type" else "quarter"
            subset = [index for index, name in enumerate(names) if name.startswith(f"C({category})[")]
            effects = beta[subset]
            statistic = effects @ np.linalg.solve(cov[np.ix_(subset, subset)], effects) / len(subset)
            df = sample[row["cluster"]].nunique() - 1
            p = f.sf(statistic, len(subset), df)
            close([row["df_num"], row["df_denom"]], [len(subset), df], "Joint diagnostic degrees of freedom")
            close(row["n"], len(sample), "Joint diagnostic sample size")
            close(row["clusters"], df+1, "Joint diagnostic cluster count")
            if str(row["reference"]) != str(min(sample[category])):
                raise ValueError(f"Reference level differs for {row['question']}")
            for i in subset:
                key = (row["question"], row["outcome"], row["cut"], names[i])
                _check_row(indexed.pop(key), estimates[names[i]], key, tuple(key for key in FIELDS if key != "p_value"))
        else:
            estimate = estimates[row["term"]]
            statistic, p = estimate["coefficient"]/estimate["std_error"], estimate["p_value"]
            _check_row(row, estimate, row["question"])
        close([row["statistic"], row["p_value"]], [statistic, p], row["question"])
        probabilities.append(p)
    if indexed:
        raise ValueError("Unchecked category contrasts remain.")
    close([row["p_holm"] for row in rows], _holm(probabilities), "Null diagnostic Holm adjustment")


def verify_models(perf, years, staff, sources):
    quarter, annual = _frames(perf, years, staff)
    effects = _controlled(annual, sources)
    _nulls(quarter, annual, sources)
    supported_lags = _lags(quarter, annual, sources)
    return {
        "controlled_estimates": len(effects),
        "lag_estimates": len(sources.tables["lagged_operational_associations"]),
        "null_diagnostics": len(sources.tables["null_diagnostics"]),
        "null_category_contrasts": len(sources.tables["null_category_contrasts"]),
        "holm_supported_lags": supported_lags,
    }
