import pandas as pd
import plotly.express as px
import streamlit as st

from src import config
from src.aggregation_labels import WITHIN_COUNTRY

from ..charts import METRICS, metric_label, metric_picker
from ..components import PALETTE, card_grid, end_page, heading
from ..data import evidence, table
from .common import (
    clear_excluded, country_picker, download, empty, filter_rows, format_value, line_chart,
    optional_filter, panel, reference, reset_button, select_codes,
)


MAP_METRICS = (
    "elective_wait_weeks", "icu_occupancy_pct", "ed_4hr_pct", "beds_per_1000",
    "health_spend_per_capita_usd", "doctors_per_1000", "nurses_per_1000", "vacancy_rate_pct",
    "burnout_index", "international_recruit_pct",
)
COHORT = ("who_region", "income_group", "healthcare_model")
FOCUS_KEY = "global_filter_focus"
MAP_REVISION = "global_map_revision"


def _clear_map_selection():
    st.session_state[MAP_REVISION] = st.session_state.get(MAP_REVISION, 0) + 1


def map_rows(annual, quarters, codes, metric, year=None, phase=None):
    """Return one value per country and the history at its observed frequency."""
    if metric in config.WORKFORCE:
        scoped = select_codes(annual, codes)
        if phase:
            survey_years = quarters.loc[
                quarters["pandemic_phase"].eq(phase) & quarters["quarter"].eq(4), "year"
            ].unique()
            scoped = scoped[scoped["year"].isin(survey_years)]
        axis = "year"
    else:
        scoped = filter_rows(select_codes(quarters, codes), pandemic_phase=phase)
        axis = "year_quarter"
    scoped = filter_rows(scoped, year=year)
    mapped = scoped.groupby(["iso3", "country_name"], as_index=False)[metric].mean().dropna(subset=[metric])
    return mapped, scoped, axis


def _map(rows, metric):
    valid_codes = set(rows["iso3"])
    revision = st.session_state.get(MAP_REVISION, 0)
    key = f"global_filter_map_{revision}"

    def select_country():
        if revision != st.session_state.get(MAP_REVISION, 0):
            return
        points = st.session_state.get(key, {}).get("selection", {}).get("points", [])
        if points:
            point = points[-1]
            code = point.get("location") or (point.get("customdata") or [None])[0]
            if code in valid_codes:
                st.session_state[FOCUS_KEY] = code

    figure = px.choropleth(
        rows, locations="iso3", color=metric, hover_name="country_name", custom_data=["iso3"],
        color_continuous_scale=["#fff1e4", "#ff9c55", PALETTE["orange"], "#922f00"],
        projection="natural earth",
        labels={metric: metric_label(metric)},
        hover_data={"iso3": False, metric: ":.2f"},
    )
    figure.update_geos(showland=True, landcolor="#e2e8f0", showcountries=True,
                       countrycolor="#fff", showcoastlines=False, showframe=False,
                       bgcolor=PALETTE["white"], lataxis_range=[-58, 86])
    figure.update_traces(marker_line_width=.55, marker_line_color="#fff", unselected_marker_opacity=1)
    figure.update_layout(
        margin=dict(t=0, b=42, l=1, r=1), height=385, paper_bgcolor=PALETTE["white"],
        dragmode="pan", clickmode="event+select", uirevision="world",
        coloraxis_colorbar=dict(title="", orientation="h", x=.5, xanchor="center", y=-.12, len=.55,
                                thickness=9, outlinewidth=0, tickfont=dict(size=11)),
    )
    with st.container(key="global_map_figure"):
        st.plotly_chart(figure, width="stretch", theme=None, key=key, on_select=select_country, selection_mode="points",
                        config={"displaylogo": False, "displayModeBar": False, "topojsonURL": "./app/static/"},
                        alt=f"World map of {METRICS[metric]}. Select a country to open its profile.")
    with st.container(gap=None):
        st.caption(config.CHART_CAPTION)
        st.caption(WITHIN_COUNTRY)


def _profiles(identities, annual, quarters, focus, comparisons, year, phase):
    codes = list(dict.fromkeys([focus, *comparisons])) if focus else comparisons
    codes = codes[:3]
    if not codes:
        st.caption("Select a country on the map or search for a country to open its profile.")
        return
    lookup = identities.set_index("iso3")
    if year is None:
        available = filter_rows(quarters, pandemic_phase=phase)
        year = int(available["year"].max()) if not available.empty else int(annual["year"].max())
    metrics = ["elective_wait_weeks", "icu_occupancy_pct", "ed_4hr_pct", "beds_per_1000",
               "health_spend_per_capita_usd", "nurses_per_1000", "burnout_index"]
    st.subheader(f"Country profiles · {year}")
    st.caption("Profiles use the latest applicable year unless a year is selected. Staffing comes from Q4 surveys.")
    rows = {metric: map_rows(annual, quarters, codes, metric, year, phase)[0].set_index("iso3")[metric]
            for metric in metrics}
    display = {"Measure": [metric_label(metric) for metric in metrics]}
    for code in codes:
        display[lookup.at[code, "country_name"]] = [
            format_value(rows[metric].get(code), metric) for metric in metrics
        ]
    st.dataframe(display, hide_index=True, width="stretch")
    for code in codes:
        row = lookup.loc[code]
        st.caption(f"{row['country_name']} · {row['who_region']} · {row['income_group']} · {row['healthcare_model']}")
    values = pd.DataFrame(rows).reindex(codes).rename_axis("iso3").reset_index()
    values.insert(1, "country_name", values["iso3"].map(lookup["country_name"]))
    download(values.assign(year=year, pandemic_phase=phase or "All phases"), "global-profiles", "Download country profiles")


def render():
    store = evidence()
    heading("Global Intelligence", "Explore healthcare performance across countries, systems and pandemic phases.", "Overview")
    annual = panel(store, "country_benchmark")
    quarters = table(store, "country_quarter")
    identities = annual[["iso3", "country_name", *COHORT]].drop_duplicates("iso3")
    with st.container(border=True, key="panel_global_filters"):
        one, two, three = st.columns(3)
        with one:
            metric = metric_picker("Map measure", MAP_METRICS, "global_filter_metric")
            region = optional_filter("WHO region", identities["who_region"], "global_filter_region")
        with two:
            year = optional_filter("Calendar year", annual["year"], "global_filter_year", "All years")
            income = optional_filter("Income group", identities["income_group"], "global_filter_income")
        with three:
            phase = optional_filter("Pandemic phase", config.PHASES, "global_filter_phase")
            model = optional_filter("Healthcare model", identities["healthcare_model"], "global_filter_model")
        reset_button("global", after_reset=_clear_map_selection)

    cohort = filter_rows(identities, who_region=region, income_group=income, healthcare_model=model)
    mapped, history, axis = map_rows(annual, quarters, cohort["iso3"], metric, year, phase)
    with st.container(border=True, key="panel_global_map"):
        st.subheader("World map")
        st.caption(f"{metric_label(metric)} · {year or 'All years'} · {phase or 'All phases'}")
        if mapped.empty:
            empty("No countries have observations for this measure and filter combination. Annual workforce data is collected in Q4.")
            reference(store, tables=("country_quarter",), label="Coverage and methodology")
            end_page()
            return
        _map(mapped, metric)
        st.caption("Select a shaded country to inspect its profile. Gray identifies areas without values in this view.")
        eligible = cohort[cohort["iso3"].isin(mapped["iso3"])]
        names = eligible.sort_values("country_name").set_index("iso3")["country_name"].to_dict()
        clear_excluded(FOCUS_KEY, names)
        a, b = st.columns(2)
        with a:
            focus = st.selectbox("Country profile", [None, *names], key=FOCUS_KEY,
                                 format_func=lambda code: names[code] if code else "Search or select on the map")
        with b:
            others = eligible[eligible["iso3"].ne(focus)]
            comparisons = country_picker(others, "global", maximum=2 if focus else 3)
        card_grid([(len(mapped), "Countries with observations"), (len(history), "Country observations")], columns=2)

    _profiles(identities, annual, quarters, focus, comparisons, year, phase)
    with st.container(border=True, key="panel_global_history"):
        st.subheader("Historical performance")
        history_codes = [code for code in (focus, *comparisons) if code]
        if history_codes:
            line_chart(select_codes(history, history_codes), axis, metric, "global_history", WITHIN_COUNTRY,
                       color="country_name")
        else:
            st.caption("Select a country or a comparison group to display its historical series.")
    with st.container(border=True, key="panel_global_ranking"):
        st.subheader(f"Country ranking · {METRICS[metric]}")
        ranked = mapped.sort_values([metric, "country_name"], ascending=[False, True]).reset_index(drop=True)
        ranked.insert(0, "rank", ranked[metric].rank(method="min", ascending=False).astype(int))
        st.caption("Ranked by observed value, highest first. Rank describes the selected measure.")
        st.dataframe(ranked[["rank", "country_name", metric]].rename(columns={
            "rank": "Rank", "country_name": "Country", metric: metric_label(metric),
        }), hide_index=True, width="stretch")
        download(ranked, "global-ranking")
        download(select_codes(history, history_codes) if history_codes else history, "global-history",
                 "Download historical observations")
    reference(store, tables=("country_quarter",), label="Coverage and methodology")
    st.caption("Map values average eligible country quarters or annual Q4 surveys. Country estimates use regional population weights.")
    end_page()
