import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.config import SEED
from src.features import ED, ICU, WAIT, FEATURES, IDENTIFIERS, PROVENANCE, STAFF_FEATURES
from src.forecast import MINIMUM_GAIN, RIDGE_ALPHA, TEST_YEAR, TRAIN_END, VALIDATION_YEAR

from .indices import COUNTRY, population_mean


TARGETS = {WAIT: "wait_last", ED: "ed_last", ICU: "icu_last"}
BASELINE_MODEL = "Last observation"
COMPLEXITY = [BASELINE_MODEL, "Ridge", "Random forest", "Gradient boosting"]
NOMINAL_COVERAGE = .90
SIMPLE_TOLERANCE = .02


def _models():
    return {
        "Ridge": make_pipeline(StandardScaler(), Ridge(alpha=RIDGE_ALPHA)),
        "Random forest": RandomForestRegressor(n_estimators=120, max_depth=9, min_samples_leaf=8,
                                               max_features=.8, n_jobs=1, random_state=SEED),
        "Gradient boosting": GradientBoostingRegressor(n_estimators=120, max_depth=2, min_samples_leaf=12,
                                                       learning_rate=.05, random_state=SEED),
    }


def forecast_inputs(receipt_panel, quarterly):
    cols = ["system_id", "year_quarter", "country_name", "income_group", "population_thousands", ED, ICU]
    panel = receipt_panel.merge(quarterly[cols], on=["system_id", "year_quarter"], validate="one_to_one")
    bounds = pd.to_datetime(panel["forecast_origin_end_date"])
    survey = pd.to_datetime(panel["survey_quarter_end_date"])
    forecast_quarter = pd.PeriodIndex(panel["year_quarter"].str.replace(" ", ""), freq="Q")
    origins = pd.PeriodIndex(panel["forecast_origin"].str.replace(" ", ""), freq="Q")
    if not (((origins + 1) == forecast_quarter).all() and
            bounds.dt.to_period("Q").eq(origins).all() and
            survey.le(bounds).all() and panel["survey_year"].eq(panel["year"] - 1).all()):
        raise ValueError("Forecast features contain invalid origin or workforce dates.")
    return panel.dropna(subset=[*TARGETS, *FEATURES]).reset_index(drop=True)


def forward_inputs(panel, quarters, annual):
    """Use finalized Q4 history and the matching previous-year workforce snapshot."""
    last_year = int(panel["year"].max())
    latest = quarters[quarters["year"].eq(last_year)]
    history = latest.groupby("system_id")[WAIT].agg(wait_trailing4="mean", quarters="count").reset_index()
    end = latest[latest["quarter"].eq(4)][
        ["system_id", "country_id", *COUNTRY, "population_thousands", "year_quarter", "quarter_end_date", *TARGETS]
    ].rename(columns={"year_quarter": "forecast_origin", "quarter_end_date": "forecast_origin_end_date", **TARGETS})
    staff = annual[annual["survey_year"].eq(last_year)][
        ["system_id", "survey_year", "survey_quarter_end_date", *STAFF_FEATURES]
    ].rename(columns=STAFF_FEATURES)
    future = end.merge(history, on="system_id", validate="one_to_one").merge(staff, on="system_id", validate="one_to_one")
    future = future.loc[future["quarters"].eq(4) & pd.to_datetime(future["survey_quarter_end_date"]).le(
        pd.to_datetime(future["forecast_origin_end_date"]))].dropna(subset=FEATURES)
    return future.assign(year=last_year + 1, quarter=1, year_quarter=f"{last_year + 1} Q1")


def target_bounds(metric, values):
    return np.clip(values, 0, None if metric == WAIT else 100)


def error_metrics(actual, predicted):
    error = np.asarray(actual) - np.asarray(predicted)
    return {"n": len(error), "mae": np.abs(error).mean(), "rmse": np.sqrt(np.square(error).mean()),
            "bias_actual_minus_prediction": error.mean()}


def select_model(validation):
    base = validation.loc[BASELINE_MODEL]
    candidates = validation.loc[COMPLEXITY[1:]]
    eligible = candidates.loc[candidates["mae"].le(base["mae"] * (1 - MINIMUM_GAIN)) &
                              candidates["rmse"].le(base["rmse"])]
    if eligible.empty:
        return BASELINE_MODEL
    close = eligible.loc[eligible["mae"].le(eligible["mae"].min() * (1 + SIMPLE_TOLERANCE))]
    return close.index[0]


def _details(split, metric, actual, candidates):
    records = []
    for label in COMPLEXITY:
        rows = actual.assign(prediction=candidates[label])
        for kind, by in (("Overall", None), ("Income group", "income_group"), ("Country", "iso3")):
            cuts = [("All", rows)] if by is None else rows.groupby(by)
            for group, frame in cuts:
                records.append({"metric": metric, "split": split, "model": label, "scope": kind,
                                "group": group, **error_metrics(frame[metric], frame["prediction"])})
    return records


def evaluate_forecasts(receipt_panel, quarters, annual):
    panel = forecast_inputs(receipt_panel, quarters)
    forward = forward_inputs(panel, quarters, annual)
    train = panel[panel["year"].le(TRAIN_END)]
    validation = panel[panel["year"].eq(VALIDATION_YEAR)]
    test = panel[panel["year"].eq(TEST_YEAR)]
    metrics, samples, summaries, nations = [], [], [], []
    for metric, lag in TARGETS.items():
        models = _models()
        for model in models.values():
            model.fit(train[FEATURES], train[metric])

        def predictions(frame):
            return {BASELINE_MODEL: frame[lag].to_numpy(),
                    **{label: target_bounds(metric, model.predict(frame[FEATURES])) for label, model in models.items()}}

        val_predictions = predictions(validation)
        comparison = pd.DataFrame.from_dict({
            label: error_metrics(validation[metric], values) for label, values in val_predictions.items()
        }, orient="index")
        selected = select_model(comparison)
        tail = (1 - NOMINAL_COVERAGE) / 2
        val_error = validation[metric].to_numpy() - val_predictions[selected]
        low, high = np.quantile(val_error, [tail, 1 - tail])
        test_predictions = predictions(test)
        metrics.extend(_details("Validation", metric, validation, val_predictions))
        metrics.extend(_details("Test", metric, test, test_predictions))
        chosen_frames = []
        for stage, frame, prediction in (("Held-out 2024", test, test_predictions),
                                         ("Forward estimate", forward, predictions(forward))):
            rows = frame[[*IDENTIFIERS, *COUNTRY[1:], "population_thousands", *PROVENANCE]].copy()
            rows["actual"] = frame[metric] if stage == "Held-out 2024" else np.nan
            rows["prediction"] = prediction[selected]
            rows["baseline"] = prediction[BASELINE_MODEL]
            rows["lower"] = target_bounds(metric, rows["prediction"] + low)
            rows["upper"] = target_bounds(metric, rows["prediction"] + high)
            rows = rows.assign(metric=metric, stage=stage, model=selected)
            chosen_frames.append(rows)
            samples.append(rows)
        held, future = chosen_frames
        coverage = held["actual"].between(held["lower"], held["upper"]).mean()
        evaluation = error_metrics(held["actual"], held["prediction"])
        baseline_eval = error_metrics(held["actual"], held["baseline"])
        summaries.append({"metric": metric, "model": selected, "train_n": len(train), "validation_n": len(validation),
                          "test_n": len(test), "forward_n": len(future), "test_mae": evaluation["mae"],
                          "test_rmse": evaluation["rmse"], "baseline_mae": baseline_eval["mae"],
                          "baseline_rmse": baseline_eval["rmse"], "interval_coverage": coverage,
                          "interval_nominal": NOMINAL_COVERAGE, "interval_mean_width": (held["upper"] - held["lower"]).mean(),
                          "calibration_error_p05": low, "calibration_error_p95": high})
        merged = pd.concat([held, future], ignore_index=True)
        country = population_mean(merged, [*COUNTRY, "year_quarter", "stage", "forecast_origin"],
                                  ["actual", "prediction", "baseline"])
        nations.append(country.assign(metric=metric, model=selected))
    return pd.DataFrame(summaries), pd.DataFrame(metrics), pd.concat(samples, ignore_index=True), pd.concat(nations, ignore_index=True)
