import numpy as np
import pandas as pd

from .config import PERFORMANCE, STUDY_END, STUDY_START, WORKFORCE
from .data_quality import OUTLIER_METHOD
from .evidence import LINKED_SOURCE, REGION_AGG, Study
from .phase1b_inputs import Phase1AInputs


def validation_claim(inputs: Phase1AInputs, study: Study) -> None:
    counts = {name: source["observed_rows"] for name, source in inputs.receipt["sources"].items()}
    quarterly, workforce = counts["fact_health_performance.csv"], counts["workforce.csv"]
    study.add("F-01", "BR-01", f"The validated inputs contain {quarterly:,} unique region-quarter observations "
              f"and {workforce:,} region-year staff surveys.", counts, "records by source table",
              formula="Count original records after primary-key and relationship validation",
              source=", ".join(counts), period=f"{STUDY_START}–{STUDY_END}", filters="All original challenge rows",
              aggregation="Count at each input table's declared grain", n=sum(counts.values()),
              function="src.phase1b_quality.validation_claim",
              assumptions="Each source row represents its documented table grain.",
              limitations="Source performance, workforce, and spending values describe a synthetic scenario.")


def quality_review(inputs: Phase1AInputs, study: Study) -> None:
    validation_claim(inputs, study)
    dates = {row["year_quarter"]: row["pandemic_phase"] for row in inputs.data.dates}
    panels = [
        ("fact_health_performance.csv", pd.DataFrame(inputs.data.quarterly), "perf_id", "year_quarter", list(PERFORMANCE)),
        ("workforce.csv", pd.DataFrame(inputs.data.workforce), "workforce_id", "survey_year", list(WORKFORCE)),
    ]
    dimensions = ["metric", "country_name", "income_group", "pandemic_phase"]
    summaries, matches = [], []
    for dataset, raw, record, period, metrics in panels:
        raw = raw.rename(columns={record: "record_id"})
        labels = raw[period] if period == "year_quarter" else raw[period].astype(str) + " Q4"
        raw = raw.assign(pandemic_phase=labels.map(dates))
        values = raw.melt(id_vars=["record_id", "system_id", "country_name", "income_group", "pandemic_phase"],
                          value_vars=metrics, var_name="metric", value_name="source_value")
        values = values.dropna(subset=["source_value"])
        flags = inputs.outliers[inputs.outliers["dataset"].eq(dataset)]
        matched = flags.merge(values, on=["record_id", "metric", "system_id", "income_group"],
                              validate="one_to_one", how="left")
        if matched["source_value"].isna().any() or not np.allclose(matched["value"], matched["source_value"]):
            raise ValueError("An outlier flag does not match its retained Phase 1A observation.")
        if matched["value"].between(matched["lower_fence"], matched["upper_fence"]).any():
            raise ValueError("An outlier flag falls inside its recorded reference fences.")
        matches.append(matched)
        for dimension in dimensions:
            eligible = values.groupby(dimension).size()
            flagged = matched.groupby(dimension).size().reindex(eligible.index, fill_value=0)
            summary = pd.DataFrame({"valid_metric_values": eligible, "flagged_metric_values": flagged})
            summary["flagged_percent"] = 100 * summary["flagged_metric_values"] / summary["valid_metric_values"]
            summary.index.name = "category"
            summaries.append(summary.reset_index().assign(dataset=dataset, dimension=dimension))

    if sum(len(part) for part in matches) != len(inputs.outliers):
        raise ValueError("The outlier file contains an unknown source table.")
    breakdown = study.save_table("outlier_summary", pd.concat(summaries, ignore_index=True))
    by_metric = breakdown[breakdown["dimension"].eq("metric")].sort_values("flagged_metric_values", ascending=False)
    largest = by_metric.iloc[0]
    total = len(inputs.outliers)
    study.add("PB-01", "AP-OUTLIERS", f"Phase 1A flagged {total:,} metric values. The largest metric count was "
              f"{int(largest['flagged_metric_values']):,} for {largest['category'].replace('_', ' ')}. Every flag matched "
              "a retained source observation.", {"flags": total, "largest_metric": largest["category"],
              "largest_metric_flags": int(largest["flagged_metric_values"]), "rows_removed": 0},
              "metric values", formula=OUTLIER_METHOD, source=LINKED_SOURCE, period="2018–2024",
              filters="All valid metric values; workforce pandemic phase is attached using its Q4 survey date",
              aggregation=REGION_AGG, n=int(by_metric["valid_metric_values"].sum()),
              function="src.phase1b_quality.quality_review",
              limitations="Tail values relative to a peer cut are review leads. Different metrics can flag the same row.")

    panel = pd.DataFrame(inputs.data.quarterly)[["system_id", "year", "year_quarter"]]
    targets = inputs.forecast_features[["system_id", "year_quarter"]]
    eligibility = panel.merge(targets.assign(eligible=1), on=["system_id", "year_quarter"],
                              how="left", validate="one_to_one").assign(eligible=lambda x: x["eligible"].fillna(0))
    summary = eligibility.groupby("year").agg(source_region_quarters=("eligible", "size"),
                                               eligible_region_quarters=("eligible", "sum")).astype(int)
    summary["excluded_region_quarters"] = summary["source_region_quarters"] - summary["eligible_region_quarters"]
    study.save_table("feature_eligibility", summary.reset_index())
    first, last = targets["year_quarter"].agg(["min", "max"])
    excluded = int(summary["excluded_region_quarters"].sum())
    initial_year = int(summary.index.min())
    study.add("PB-02", "AP-FEATURES", f"The forecast-ready panel has {len(targets):,} observations from "
              f"{first} through {last}. The {excluded:,} exclusions are the {initial_year} region-quarters "
              "without four prior quarters and a previous-year Q4 survey.",
              {"eligible": len(targets), "excluded": excluded, "first_quarter": first, "last_quarter": last},
              "region-quarters", formula="Count exported targets joined one-to-one to source region-quarters",
              source=LINKED_SOURCE, period="2018–2024", filters="Phase 1A history and survey-availability requirements",
              aggregation=REGION_AGG, n=len(panel), function="src.phase1b_quality.quality_review",
              limitations="Feature accounting describes historical eligibility.")
