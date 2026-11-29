import plotly.graph_objects as go
import streamlit as st

from src.aggregation_labels import WITHIN_COUNTRY
from src.intelligence.prediction import TARGETS

from ..charts import SERIES, chart_block, metric_label, metric_picker
from ..components import card_grid, end_page, heading
from ..data import evidence, model_table, table
from .common import download, empty, reference
from .intelligence import accuracy


def render():
    store = evidence()
    heading("Predictive Intelligence", "Compare one-quarter-ahead estimates with observed outcomes and persistence.",
            "Decision intelligence")
    if not store.has_models:
        empty("Generate the Phase 4 publication to view the backtest and forward estimate.")
        end_page()
        return
    with st.container(border=True, key="panel_predictive_controls"):
        a, b, c = st.columns(3)
        with a:
            metric = metric_picker("Forecast measure", TARGETS, "phase4_forecast_metric")
        with b:
            forecast = model_table(store, "forecast_country")
            country = st.selectbox("Forecast country", sorted(forecast["country_name"].unique()), key="phase4_forecast_country")
        with c:
            st.selectbox("Forecast horizon", ("One quarter ahead",), key="phase4_horizon")
    summary = model_table(store, "forecast_summary")
    published = summary[summary["metric"].eq(metric)].iloc[0]
    rows = forecast[forecast["metric"].eq(metric) & forecast["country_name"].eq(country)].sort_values("year_quarter")
    actuals = table(store, "country_quarter")
    actuals = actuals[actuals["country_name"].eq(country)].sort_values("year_quarter")
    if rows.empty:
        empty("No forecast is published for this country and measure.")
        end_page()
        return
    forward = rows[rows["stage"].eq("Forward estimate")].iloc[0]
    units = "weeks" if metric.endswith("_weeks") else "pp"
    with st.container(border=True, key="panel_predictive_history"):
        st.subheader(f"{country} · historical and predicted")
        card_grid([
            (f"{forward.prediction:.1f}{'%' if units == 'pp' else ' weeks'}", "Forward estimate",
             forward.year_quarter, f"{forward.prediction}{'%' if units == 'pp' else ' weeks'}"),
            (f"{published.test_mae:.2f} {units}", "Held-out regional MAE", published.model, f"{published.test_mae} {units}"),
            (f"{published.baseline_mae:.2f} {units}", "Persistence MAE", "All regions · 2024",
             f"{published.baseline_mae} {units}"),
        ], columns=3)
        held = rows[rows["stage"].eq("Held-out 2024")]
        chart = go.Figure()
        chart.add_scatter(x=actuals["year_quarter"], y=actuals[metric], name="Observed",
                          line=dict(color=SERIES[1], width=2.6), mode="lines")
        chart.add_scatter(x=held["year_quarter"], y=held["prediction"], name="Held-out 2024 predictions",
                          line=dict(color=SERIES[0], width=2.5, dash="dash"), mode="lines+markers")
        chart.add_scatter(x=held["year_quarter"], y=held["baseline"], name="Last observation",
                          line=dict(color=SERIES[5], dash="dot"), mode="lines")
        chart.add_scatter(x=[forward.year_quarter], y=[forward.prediction], name="Forward estimate",
                          marker=dict(color=SERIES[0], size=12, symbol="diamond"), mode="markers")
        chart.update_yaxes(title=metric_label(metric))
        quarters = [*actuals["year_quarter"], forward.year_quarter]
        chart.update_xaxes(type="category", categoryorder="array", categoryarray=quarters,
                           tickmode="array", tickvals=quarters[::4])
        chart_block(chart, WITHIN_COUNTRY, "phase4_forecast_series", height=405)
        st.caption("The open quarter has no observed outcome in the dataset. Country lines show population-weighted regional point estimates.")
        gap = published.baseline_mae - published.test_mae
        if gap == 0:
            comparison = "2024 held-out regional MAE matched the persistence baseline (0.0% improvement)."
        elif published.baseline_mae == 0:
            comparison = "The persistence baseline had zero held-out regional MAE. A relative change is undefined."
        else:
            change = 100 * abs(gap) / published.baseline_mae
            direction = "lower" if gap > 0 else "higher"
            comparison = f"2024 held-out regional MAE was {change:.1f}% {direction} than the persistence baseline."
        st.caption(f"{comparison} The backtest uses the synthetic panel.")
        download(rows, "phase4-country-forecast")
    with st.expander("Regional prediction uncertainty"):
        region = model_table(store, "forecast_region")
        cut = region[region["metric"].eq(metric) & region["country_name"].eq(country)]
        st.caption(f"Empirical 90% region-level intervals covered {published.interval_coverage:.1%} of actuals in the 2024 holdout across all regions.")
        st.dataframe(cut[["system_id", "year_quarter", "forecast_origin", "survey_year", "stage",
                          "actual", "prediction", "lower", "upper"]], hide_index=True, width="stretch")
        download(cut, "phase4-regional-forecast")
    st.subheader("Model and baseline comparison")
    accuracy(store, "predictive", metric)
    claim = {"elective_wait_weeks": "P4-FC-WAIT", "ed_4hr_pct": "P4-FC-ED", "icu_occupancy_pct": "P4-FC-ICU"}[metric]
    reference(store, (claim,), label="Published model evidence, selection rule and limits")
    end_page()
