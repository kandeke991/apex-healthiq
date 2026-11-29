import plotly.express as px
import streamlit as st

from src import config

from .components import PALETTE
from .data import table


SERIES = [PALETTE["orange"], "#235AC8", "#087F72", "#7C48A6", "#865B30", "#53647D"]
METRICS = {
    "icu_occupancy_pct": "ICU occupancy",
    "ed_4hr_pct": "ED patients seen within four hours",
    "elective_wait_weeks": "Elective waiting time",
    "respiratory_illness_pct": "Respiratory illness",
    "vacancy_rate_pct": "Staff vacancy rate",
    "burnout_index": "Burnout index",
    "doctors_per_1000": "Doctor density",
    "nurses_per_1000": "Nurse and midwife density",
    "international_recruit_pct": "Doctors trained abroad",
    "avg_length_of_stay_days": "Average length of stay",
    "readmission_30d_pct": "30-day readmission rate",
    "health_spend_per_capita_usd": "Healthcare spending",
    "beds_per_1000": "Hospital bed density",
    "cardiovascular_prevalence_pct": "Cardiovascular prevalence",
    "diabetes_prevalence_pct": "Diabetes prevalence",
    "cancer_incidence_per_100k": "Cancer incidence",
}
def metric_picker(label, fields, key):
    return st.selectbox(label, fields, format_func=METRICS.__getitem__, key=key)


def metric_label(column):
    return f"{METRICS[column]} ({config.MEASUREMENT_UNITS[column]})"


def country_names(store):
    return sorted(table(store, "country_annual_overview")["country_name"].unique())


def choose_countries(store, key):
    return st.multiselect("Compare countries", country_names(store), max_selections=5,
                          placeholder="All-country comparison", key=key,
                          help="Select up to five countries. Clear the selection for the published all-country series.")


def comparison(store, selection, pooled, countries):
    if selection:
        return table(store, countries).loc[lambda rows: rows["country_name"].isin(selection)], countries
    return table(store, pooled), pooled


def chart_block(figure, weighting, key, height=305, *, on_select="ignore", source=config.CHART_CAPTION):
    figure.update_layout(
        template="plotly_white", height=height, margin=dict(l=2, r=13, t=15, b=4),
        font=dict(family="Aptos, Segoe UI, system-ui, sans-serif", size=12, color=PALETTE["charcoal"]),
        paper_bgcolor=PALETTE["white"], plot_bgcolor=PALETTE["white"],
        legend=dict(title_text="", orientation="h", x=0, y=-.23),
        hoverlabel=dict(bgcolor=PALETTE["white"], font_color=PALETTE["charcoal"]),
    )
    figure.update_xaxes(automargin=True, gridcolor=PALETTE["slate"])
    figure.update_yaxes(automargin=True, gridcolor=PALETTE["slate"])
    st.plotly_chart(figure, theme=None, width="stretch", key=key, on_select=on_select, selection_mode="points",
                    config={"displaylogo": False, "displayModeBar": False, "scrollZoom": False})
    with st.container(gap=None):
        st.caption(source)
        if weighting:
            st.caption(weighting)


def trend(frame, x, y, *, color=None, labels=None, ticks=None):
    sequence = frame.sort_values(x, kind="stable")
    figure = px.line(sequence, x=x, y=y, color=color, markers=True,
                     labels=labels or {}, color_discrete_sequence=SERIES)
    figure.update_traces(line_width=2.6, marker_size=5)
    if ticks:
        figure.update_xaxes(type="category", categoryorder="array", categoryarray=list(ticks),
                            tickmode="array", tickvals=list(ticks)[::4])
    else:
        figure.update_xaxes(dtick=1)
    figure.update_yaxes(tickformat=".1f")
    return figure


def performance_trend(store, selection, key):
    column = metric_picker("Quarterly measure", (
        "icu_occupancy_pct", "ed_4hr_pct", "respiratory_illness_pct",
    ), f"{key}_metric")
    frame, source = comparison(store, selection, "quarterly_signals", "country_quarter")
    quarters = sorted(frame["year_quarter"].unique())
    figure = trend(frame, "year_quarter", column, color="country_name" if selection else None,
                   labels={"year_quarter": "Calendar quarter", column: metric_label(column),
                           "country_name": "Country"}, ticks=quarters)
    if not selection:
        start, end = config.PHASES["Acute Pandemic"]
        figure.add_vrect(x0=start, x1=end, fillcolor=PALETTE["orange"], opacity=.095, line_width=0,
                         layer="below")
    chart_block(figure, store.table_metadata(source)["weighting_label"], key)


def phase_comparison(store, selection, key):
    metrics = {
        "ICU occupancy": "icu_occupancy_pct", "ED within four hours": "ed_4hr_pct",
        "Respiratory illness": "respiratory_illness_pct",
    }
    choice = st.selectbox("Phase measure", list(metrics), key=f"{key}_metric")
    column = metrics[choice]
    frame = table(store, "acute_phase_comparison")
    frame = frame[frame["country_name"].isin(selection)] if selection else frame[frame["iso3"].eq("ALL")]
    figure = px.bar(frame, x="pandemic_phase", y=column, color="country_name" if selection else None,
                    barmode="group", color_discrete_sequence=SERIES,
                    category_orders={"pandemic_phase": list(config.PHASES)},
                    labels={"pandemic_phase": "Pandemic phase", column: metric_label(column), "country_name": "Country"})
    figure.update_traces(marker_line_width=0)
    figure.update_xaxes(tickmode="array", tickvals=list(config.PHASES),
                        ticktext=["Pre-pandemic", "Acute", "Recovery", "Post-pandemic"])
    chart_block(figure, frame["weighting_label"].iloc[0], key)


def elective_recovery(store, selection, key):
    fields = {"2019": "wait_2019_weeks", "2021": "wait_2021_weeks", "2024": "wait_2024_weeks"}
    if selection:
        source = "elective_recovery_rank"
        frame = table(store, source).loc[lambda rows: rows["country_name"].isin(selection)]
        series = frame.melt(id_vars="country_name", value_vars=list(fields.values()),
                            var_name="marker_year", value_name="elective_wait_weeks")
        series["year"] = series["marker_year"].map({field: int(year) for year, field in fields.items()})
        weighting = store.table_metadata(source)["weighting_label"]
    else:
        claim = store.get_claim("F-05")
        series = {"year": [int(year) for year in fields],
                  "elective_wait_weeks": [claim["calculated_value"][f"{year}_weeks"] for year in fields]}
        weighting = claim["weighting_label"]
    figure = px.line(series, x="year", y="elective_wait_weeks", color="country_name" if selection else None,
                     color_discrete_sequence=SERIES, markers=True,
                     labels={"year": "Benchmark year", "elective_wait_weeks": "Elective waiting time (weeks)",
                             "country_name": "Country"})
    figure.update_traces(line_width=2.6, marker_size=8)
    figure.update_xaxes(tickmode="array", tickvals=[int(year) for year in fields])
    chart_block(figure, weighting, key)


def workforce_trend(store, selection, key):
    column = metric_picker("Annual survey measure", (
        "vacancy_rate_pct", "burnout_index", "doctors_per_1000", "nurses_per_1000",
    ), f"{key}_metric")
    frame, source = comparison(store, selection, "staffing_annual_trends", "country_annual_overview")
    figure = trend(frame, "year", column, color="country_name" if selection else None,
                   labels={"year": "Survey year (Q4)", column: metric_label(column), "country_name": "Country"})
    chart_block(figure, store.table_metadata(source)["weighting_label"], key)
