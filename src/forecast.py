import numpy as np
import pandas as pd

from .data import PreparedData
from .evidence import LINKED_SOURCE, MODEL, REGION_AGG, Study
from .features import FEATURES, WAIT, forecast_features


TRAIN_END, VALIDATION_YEAR, TEST_YEAR = 2022, 2023, 2024
MINIMUM_GAIN = 0.05
RIDGE_ALPHA = 10.0
def _ridge(train):
    x = train[FEATURES].to_numpy(dtype=float)
    y = train[WAIT].to_numpy(dtype=float)
    location = x.mean(axis=0)
    scale = x.std(axis=0)
    scale[scale == 0] = 1.0
    standardized = (x - location) / scale
    intercept = y.mean()
    matrix = standardized.T @ standardized + RIDGE_ALPHA * np.eye(len(FEATURES))
    weights = np.linalg.solve(matrix, standardized.T @ (y - intercept))
    return lambda rows: np.maximum(0.0, intercept + (rows[FEATURES].to_numpy(dtype=float) - location) / scale @ weights)


def _metrics(actual, predicted):
    error = actual - predicted
    return {"mae_weeks": float(np.abs(error).mean()), "rmse_weeks": float(np.sqrt(np.square(error).mean())),
            "bias_actual_minus_forecast_weeks": float(error.mean()), "n": len(error)}


def forecast(data: PreparedData, study: Study) -> None:
    panel = forecast_features(data)
    train = panel.loc[panel["year"] <= TRAIN_END]
    val = panel.loc[panel["year"] == VALIDATION_YEAR].copy()
    test = panel.loc[panel["year"] == TEST_YEAR].copy()
    model = _ridge(train)
    fields = {"Last observed quarter": "wait_last", "Trailing four-quarter mean": "wait_trailing4",
              "Ridge with lagged signals": "ridge"}
    for frame in (val, test):
        frame["ridge"] = model(frame)
    scores = {(split, label): _metrics(frame[WAIT], frame[field]) for split, frame in [("Validation", val), ("Test", test)]
              for label, field in fields.items()}
    baseline = min(list(fields)[:2], key=lambda label: scores["Validation", label]["mae_weeks"])
    advanced = "Ridge with lagged signals"
    base_val, ridge_val = scores["Validation", baseline], scores["Validation", advanced]
    gain = 1 - ridge_val["mae_weeks"] / base_val["mae_weeks"] if base_val["mae_weeks"] > 0 else 0.0
    selected = advanced if gain >= MINIMUM_GAIN and ridge_val["rmse_weeks"] <= base_val["rmse_weeks"] else baseline
    limits = np.quantile(val[WAIT] - val[fields[selected]], [0.05, 0.95])
    backtest = test[["system_id", "iso3", "year_quarter", "forecast_origin", "survey_year", WAIT]].copy()
    backtest["forecast_weeks"] = test[fields[selected]]
    backtest["interval_low_weeks"] = (backtest["forecast_weeks"] + limits[0]).clip(lower=0)
    backtest["interval_high_weeks"] = (backtest["forecast_weeks"] + limits[1]).clip(lower=0)
    backtest["model"] = selected
    coverage = float(backtest[WAIT].between(backtest["interval_low_weeks"], backtest["interval_high_weeks"]).mean())
    study.save_table("forecast_backtest", backtest)
    study.save_table("forecast_metrics", pd.DataFrame([
        {"split": split, "model": label, **result, "selected_on_validation": label == selected}
        for (split, label), result in scores.items()
    ]))
    chosen = scores["Test", selected]
    study.add("F-34", "AP-FORECAST",
              f"The validation-selected {selected.lower()} forecast had a held-out 2024 MAE of {chosen['mae_weeks']:.2f} weeks.",
              {"selected_model": selected, "test": chosen, "training_n": len(train),
               "validation_n": len(val), "ridge_validation_mae_gain_share": gain,
               "empirical_90pct_interval_test_coverage": coverage, "calibration_error_quantiles_weeks": limits.tolist()},
              "weeks and proportion", tier=MODEL, formula="Train-only standardized ridge compared with two rolling baselines",
              source=LINKED_SOURCE, period="Training through 2022, validation 2023, test 2024",
              filters="One-quarter-ahead predictions with four prior observations and previous survey year available",
              aggregation=REGION_AGG, n=len(test), function="src.forecast.forecast",
              assumptions="Select ridge only if validation MAE falls by at least 5% and validation RMSE does not rise.",
              limitations="Observed quarters enter features only after they end. Residual quantiles are empirical uncertainty with held-out coverage, without a formal coverage guarantee.")
