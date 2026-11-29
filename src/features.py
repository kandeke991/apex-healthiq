import pandas as pd

from .config import PERFORMANCE, WORKFORCE
from .data import PreparedData


WAIT = "elective_wait_weeks"
ICU = "icu_occupancy_pct"
ED = "ed_4hr_pct"
HISTORY = {"wait_last": WAIT, "wait_trailing4": WAIT, "icu_last": ICU, "ed_last": ED}
STAFF_FEATURES = {"vacancy_rate_pct": "prev_vacancy", "burnout_index": "prev_burnout",
                  "doctors_per_1000": "prev_doctors", "nurses_per_1000": "prev_nurses"}
FEATURES = [*HISTORY, *STAFF_FEATURES.values()]
FEATURE_UNITS = {**{key: PERFORMANCE[value] for key, value in HISTORY.items()},
                 **{value: WORKFORCE[key] for key, value in STAFF_FEATURES.items()}}
IDENTIFIERS = ["system_id", "country_id", "iso3", "year", "quarter", "year_quarter"]
PROVENANCE = ["forecast_origin", "forecast_origin_end_date", "survey_year", "survey_quarter_end_date"]


def forecast_features(data: PreparedData) -> pd.DataFrame:
    """Build one-quarter-ahead rows with an explicit target and only lagged predictors."""
    columns = IDENTIFIERS + ["quarter_end_date", WAIT, ICU, ED]
    rows = pd.DataFrame(data.quarterly, columns=columns).sort_values(["system_id", "year", "quarter"])
    rows["quarter_number"] = rows["year"] * 4 + rows["quarter"]
    groups = rows.groupby("system_id", sort=False)
    for feature in ("wait_last", "icu_last", "ed_last"):
        rows[feature] = groups[HISTORY[feature]].shift()
    rows["wait_trailing4"] = groups[WAIT].transform(lambda values: values.shift().rolling(4, min_periods=4).mean())
    rows["forecast_origin"] = groups["year_quarter"].shift()
    rows["forecast_origin_end_date"] = groups["quarter_end_date"].shift()
    contiguous = rows["quarter_number"].sub(groups["quarter_number"].shift(4)).eq(4)

    workforce_columns = ["system_id", "country_id", "survey_year", "quarter_end_date", *STAFF_FEATURES]
    surveys = pd.DataFrame(data.workforce, columns=workforce_columns).rename(
        columns={"quarter_end_date": "survey_quarter_end_date", **STAFF_FEATURES},
    )
    surveys["year"] = surveys["survey_year"] + 1
    eligible = rows.loc[contiguous].merge(surveys, on=["system_id", "country_id", "year"],
                                          how="left", validate="many_to_one")
    eligible = eligible.dropna(subset=[WAIT, *FEATURES, *PROVENANCE])
    available = eligible["survey_quarter_end_date"].le(eligible["forecast_origin_end_date"])
    return eligible.loc[available, IDENTIFIERS + PROVENANCE + FEATURES + [WAIT]].reset_index(drop=True)
