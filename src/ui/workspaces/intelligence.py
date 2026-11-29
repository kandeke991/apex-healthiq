import pandas as pd
import plotly.express as px
import streamlit as st

from src.aggregation_labels import WITHIN_COUNTRY
from src.intelligence.indices import ADVERSE

from ..charts import METRICS, SERIES, chart_block, metric_label
from ..components import card_grid, end_page, heading
from ..data import evidence, model_table, table
from .common import download, empty, optional_filter, panel, reference


def _scope(sources, key):
    years = sorted(sources["year"].unique(), reverse=True)
    left, right = st.columns(2)
    with left:
        year = st.selectbox("Calendar year", years, key=f"{key}_year")
    with right:
        grain = st.selectbox("Ranking level", ("Country", "Region"), key=f"{key}_grain")
    return sources[sources["year"].eq(year) & sources["grain"].eq(grain)], grain


def capacity_index(store):
    st.subheader("Capacity Strain Index")
    if not store.has_models:
        empty("Generate the Phase 4 publication to view validated indices.")
        return
    source = model_table(store, "csi_scores")
    rows, grain = _scope(source, "csi")
    weights = st.selectbox("Weighting configuration", rows["weights"].unique(), key="csi_weights")
    rows = rows[rows["weights"].eq(weights)].dropna(subset=["score"]).sort_values("rank")
    if rows.empty:
        empty("No complete observations have a score here.")
        return
    labels = "country_name" if grain == "Country" else "system_name"
    ranking = rows[["rank", labels, "country_name", "score", "classification"] if grain == "Region"
                   else ["rank", labels, "score", "classification"]]
    st.caption("Higher CSI indicates greater pressure on the fixed 2018–2019 reference scale. The classes use project-defined thresholds.")
    st.dataframe(ranking, hide_index=True, width="stretch")
    first = rows.iloc[0]
    options = rows.set_index("iso3" if grain == "Country" else "system_id")[labels].to_dict()
    selected = st.selectbox("Inspect indicator contributions", list(options), format_func=options.__getitem__, key="csi_selected")
    chosen = rows.loc[rows["iso3" if grain == "Country" else "system_id"].eq(selected)].iloc[0]
    card_grid([(f"{first.score:.1f}", "Highest score in this ranking", first[labels]),
               (f"{chosen.score:.1f}", chosen[labels], chosen.classification)], columns=2)
    frame = pd.DataFrame({"Indicator": [METRICS[name] for name in ADVERSE],
                          "Contribution (index points)": [chosen[f"{name}_contribution"] for name in ADVERSE]})
    figure = px.bar(frame, y="Indicator", x="Contribution (index points)", orientation="h", color_discrete_sequence=SERIES)
    chart_block(figure, WITHIN_COUNTRY if grain == "Country" else "Single healthcare region", "phase4_contributions")
    download(rows, "phase4-csi")
    reference(store, ("P4-CSI",), label="Published CSI finding and formula")


def recovery_index(store):
    st.subheader("Healthcare Recovery Index")
    if not store.has_models:
        empty("Generate the Phase 4 publication to view validated indices.")
        return
    summary = model_table(store, "hri_summary")
    frame = model_table(store, "hri_indicators")
    name = st.selectbox("Recovery country", sorted(summary["country_name"].unique()), key="hri_country")
    rows = summary[summary["country_name"].eq(name)].sort_values("year")
    details = frame[frame["country_name"].eq(name)].copy()
    latest = rows.iloc[-1]
    card_grid([(f"{latest.hri_pct:.1f}%" if pd.notna(latest.hri_pct) else "—", "Disruption reversed", str(latest.year)),
               (latest.recovery_status, "Elective waits · official classification",
                f"{latest.recovery_gap_weeks:+.1f} weeks vs 2019"),
               (latest.archetype, "Recovery archetype", f"{int(latest.scored_indicators)} of 5 indicators scored")], columns=3)
    st.caption("100% marks baseline return for the indicator. The historical trajectory uses the worst disruption observed by the end of the study.")
    details["Measure"] = details["indicator"].map(METRICS)
    path = px.line(details[details["year"].ge(2020)], x="year", y="recovery_pct", color="Measure", markers=True,
                   color_discrete_sequence=SERIES,
                   labels={"year": "Calendar year", "recovery_pct": "Disruption reversed (%)"})
    path.add_hline(y=100, line_dash="dot", line_color="#64748B")
    path.update_xaxes(dtick=1)
    chart_block(path, WITHIN_COUNTRY, "phase4_recovery_path", height=380)
    current = details[details["year"].eq(latest.year)].copy()
    current["Unit"] = current["indicator"].map(lambda name: "percentage points" if name.endswith("_pct")
                                              else "weeks" if name.endswith("_weeks") else "index points")
    st.dataframe(current[["Measure", "baseline", "observed", "adverse_gap", "worst_gap", "Unit",
                          "meaningful_disruption", "baseline_attained", "recovery_pct"]], hide_index=True, width="stretch")
    with st.expander("Country recovery archetypes"):
        table = summary[summary["year"].eq(2024)].sort_values("hri_pct", ascending=False)
        st.dataframe(table[["country_name", "hri_pct", "archetype", "recovery_status"]], hide_index=True)
    download(details, "phase4-hri")
    reference(store, ("P4-HRI",), label="Published HRI finding and formula")


def resource_index(store):
    st.subheader("Resource Efficiency Index")
    if not store.has_models:
        empty("Generate the Phase 4 publication to view validated indices.")
        return
    source = model_table(store, "rei_scores")
    rows, grain = _scope(source, "rei")
    peer = st.selectbox("Income peer group", sorted(rows["income_group"].unique()), key="rei_group")
    rows = rows[rows["income_group"].eq(peer)].sort_values("rank")
    year = rows["year"].iat[0]
    diagnostics = model_table(store, "rei_diagnostics")
    evaluation = diagnostics.loc[diagnostics["income_group"].eq(peer) & diagnostics["year"].eq(year)].iloc[0]
    card_grid([(f"{evaluation.mae:.2f}", "Resource model MAE", f"{evaluation.n} region-years · {year}"),
               (f"{evaluation.peer_mean_mae:.2f}", "Training peer-mean MAE", "Lower error is better"),
               (f"{evaluation.r2:.2f}", "Out-of-time R²", "Service composite")], columns=3)
    st.caption("REI measures observed minus expected service performance within the selected peer group. Use it as an exploratory operational proxy.")
    if evaluation.mae >= evaluation.peer_mean_mae or evaluation.r2 <= 0:
        st.info("Weak model performance in this group and year. The view below uses descriptive peer comparisons.")
        source = panel(store, "country_benchmark") if grain == "Country" else table(store, "resource_pressure_by_region")
        view = source[source["year"].eq(year) & source["income_group"].eq(peer)]
        name = "country_name" if grain == "Country" else "system_code"
        measures = [name, "avg_length_of_stay_days", "readmission_30d_pct", "beds_per_1000"]
        descriptive = view[measures].sort_values(name)
        st.dataframe(descriptive, hide_index=True, width="stretch")
        download(descriptive, "phase6-resource-descriptive", "Download descriptive comparison")
        reference(store, ("P4-REI",), label="Published resource benchmark and formula")
        return
    label = "country_name" if grain == "Country" else "system_name"
    chart = px.scatter(rows, x="expected", y="observed", hover_name=label, hover_data=["rei", "rank"],
                       color_discrete_sequence=SERIES, labels={"expected": "Expected service score",
                                                                "observed": "Observed service score"})
    bounds = [rows[["expected", "observed"]].min().min(), rows[["expected", "observed"]].max().max()]
    chart.add_shape(type="line", x0=bounds[0], y0=bounds[0], x1=bounds[1], y1=bounds[1], line=dict(dash="dot", color="#64748B"))
    chart_block(chart, WITHIN_COUNTRY if grain == "Country" else "Individual region-year observations", "phase4_rei")
    st.dataframe(rows[["rank", label, "observed", "expected", "rei"]], hide_index=True, width="stretch")
    download(rows, "phase4-rei")
    reference(store, ("P4-REI",), label="Published resource benchmark and formula")


def confidence():
    store = evidence()
    heading("Model Confidence and Robustness", "Inspect weight sensitivity, holdout errors and published limitations.",
            "Evidence and governance")
    if not store.has_models:
        empty("Generate the Phase 4 publication to view the model checks.")
        end_page()
        return
    strain, efficiency, forecasts, limitations = st.tabs(
        ["Index validation", "Resource residuals", "Forecast accuracy", "Limitations and null findings"]
    )
    with strain:
        st.subheader("Ranking sensitivity")
        stable = model_table(store, "csi_stability")
        year = st.selectbox("Stability year", sorted(stable["year"].unique(), reverse=True), key="p4_stability_year")
        cut = stable[stable["year"].eq(year)]
        st.dataframe(cut, hide_index=True, width="stretch")
        st.caption("Spearman rho checks overall rank agreement. Absolute rank changes show how far individual observations move.")
        csi_ref = model_table(store, "csi_reference")
        st.dataframe(csi_ref.assign(indicator=csi_ref["indicator"].map(METRICS)), hide_index=True, width="stretch")
        reference(store, ("P4-CSI", "P4-HRI"), label="Index formulas, weight choices and assumptions")
        from src.intelligence.indices import CSI_WEIGHTS
        weights = pd.DataFrame(CSI_WEIGHTS).rename(index=METRICS).mul(100).rename_axis("Indicator").reset_index()
        st.dataframe(weights, hide_index=True, width="stretch")
        st.caption("Weighting configurations in percent.")
        download(cut, "phase4-rank-stability")
    with efficiency:
        st.subheader("Out-of-time residual diagnostics")
        rows = model_table(store, "rei_diagnostics")
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption("Errors and mean residuals are in standardized service units. Negative R² means the estimates explain less variation than the observed sample mean.")
        download(rows, "phase4-rei-diagnostics")
        reference(store, ("P4-REI",))
    with forecasts:
        st.subheader("One-quarter forecast evaluation")
        accuracy(store, "confidence")
        reference(store, ("P4-FC-WAIT", "P4-FC-ED", "P4-FC-ICU"))
    with limitations:
        st.caption("All estimates describe the challenge’s synthetic panel. Operational and clinical decisions require validation on observed local data.")
        reference(store, ("F-29", "PB-10", "PB-11", "PB-13"), label="Relevant published null findings")
        st.markdown("The source omits patient-level case mix, purchasing-power-adjusted costs, and direct inventory or environmental measurements.")
    end_page()


def accuracy(store, key, metric=None):
    accuracy = model_table(store, "forecast_metrics")
    if metric:
        accuracy = accuracy[accuracy["metric"].eq(metric)]
    a, b = st.columns(2)
    with a:
        scope = st.selectbox("Evaluation scope", ("Overall", "Income group", "Country"), key=f"{key}_scope")
    with b:
        cut = accuracy[accuracy["scope"].eq(scope)]
        group = optional_filter("Evaluation group", cut["group"], f"{key}_group")
    if group:
        cut = cut[cut["group"].eq(group)]
    cut = cut.copy()
    cut["measure"] = cut["metric"].map(METRICS)
    cut["error_unit"] = cut["metric"].map(lambda name: "weeks" if name.endswith("_weeks") else "percentage points")
    st.dataframe(cut[["measure", "split", "model", "group", "mae", "rmse", "error_unit", "n"]],
                 hide_index=True, width="stretch")
    download(cut, f"phase4-{key}-accuracy", "Download evaluation")
