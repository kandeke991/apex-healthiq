import plotly.express as px
import streamlit as st

from src.aggregation_labels import EQUAL_COUNTRY, EQUAL_REGION, WITHIN_COUNTRY
from src.config import WORKFORCE

from ..charts import METRICS, SERIES, chart_block, metric_label, metric_picker
from ..components import card_grid, end_page, heading
from ..data import evidence, table
from .common import (
    country_picker, download, empty, filter_rows, format_value, line_chart, model_estimates,
    optional_filter, panel, peer_trend, reference, reset_button, select_codes, select_years, year_range,
)


def _surveys(store, annual, countries, years, income):
    metric = metric_picker("Workforce measure", WORKFORCE, "workforce_filter_metric")
    if not countries and income is None and metric != "international_recruit_pct":
        rows = select_years(table(store, "staffing_annual_trends"), years)
    elif countries:
        rows = select_years(select_codes(annual, countries), years)
    else:
        rows = select_years(filter_rows(annual, income_group=income), years).groupby("year", as_index=False)[metric].mean()
    if rows.empty or rows[metric].isna().all():
        empty()
    else:
        latest = rows[rows["year"].eq(rows["year"].max())]
        card_grid([
            (format_value(getattr(row, metric), metric), row.country_name if countries else income or "All countries",
             f"{METRICS[metric]} · {row.year} Q4") for row in latest.itertuples()
        ], columns=3 if len(latest) == 3 else 2)
        line_chart(rows, "year", metric, "workforce_observed",
                   WITHIN_COUNTRY if countries else EQUAL_COUNTRY, color="country_name" if countries else None)
        download(rows, "workforce-trend")
    st.caption("Each value uses the annual Q4 survey. Density measures use rates per 1,000 population.")
    reference(store, ("F-12", "PB-07") if not countries and not income and years == (
        int(annual["year"].min()), int(annual["year"].max())
    ) else (), ("staffing_annual_trends",))


def _vacancy_vs_burnout(store, years, income, countries, full_period):
    st.subheader("Vacancy and burnout")
    points = select_years(filter_rows(table(store, "vacancy_burnout_points"), income_group=income), years)
    if countries:
        points = select_codes(points, countries)
    if points.empty:
        empty()
    else:
        figure = px.scatter(points, x="vacancy_rate_pct", y="burnout_index", color="income_group",
                            color_discrete_sequence=SERIES, opacity=.60, hover_data=["iso3", "year", "system_id"],
                            labels={"vacancy_rate_pct": metric_label("vacancy_rate_pct"),
                                    "burnout_index": metric_label("burnout_index"), "income_group": "Income group",
                                    "year": "Survey year", "iso3": "Country code", "system_id": "Region ID"})
        chart_block(figure, EQUAL_REGION, "workforce_scatter", height=390)
        st.caption(f"{len(points):,} regional survey pairs in this view. Each point represents one Q4 survey.")
        download(points, "workforce-surveys")
    if full_period and income is None and not countries:
        coefficients = table(store, "vacancy_burnout_correlations")
        card_grid([(f"{row.coefficient:.2f}", f"{row.method} correlation",
                    f"95% CI {row.ci_low:.2f} to {row.ci_high:.2f} · n = {row.n:,}")
                   for row in coefficients.itertuples()], columns=2)
        st.caption("The published correlations use complete pairs and region-block bootstrap intervals.")
        reference(store, ("F-13",), ("vacancy_burnout_correlations",))
    else:
        st.caption("Reset filters to see the published full-study Pearson and Spearman results.")


def _uk_peers(store, years):
    st.caption("These published comparisons use fixed peer groups and the selected calendar years.")
    st.subheader("United Kingdom and EU vacancy")
    uk = select_years(table(store, "uk_eu_annual"), years)
    peer_trend(uk, {"uk_vacancy_pct": "United Kingdom", "eu_vacancy_pct": "EU member countries"},
               "vacancy_rate_pct", EQUAL_COUNTRY, "workforce_uk_vacancy")
    download(uk[["year", "uk_vacancy_pct", "eu_vacancy_pct", "vacancy_gap_pp"]], "workforce-uk-eu")
    reference(store, ("F-14",) if years[1] == 2024 else (), ("uk_eu_annual",))
    st.subheader("Burnout in the UK and other high-income countries")
    rows = select_years(table(store, "burnout_high_income"), years)
    line_chart(rows, "year", "burnout_index", "workforce_uk_burnout", EQUAL_COUNTRY, color="peer")
    download(rows, "workforce-uk-burnout")
    reference(store, ("F-15",) if years[0] <= 2022 and years[1] == 2024 else (), ("burnout_high_income",))


def render():
    store = evidence()
    heading("Workforce Intelligence", "Compare staffing availability, vacancy and burnout in annual workforce surveys.",
            "Healthcare analytics")
    annual = panel(store, "country_benchmark")
    with st.container(border=True, key="panel_workforce_filters"):
        a, b, c = st.columns(3)
        with a:
            years = year_range(annual, "workforce")
        with b:
            income = optional_filter("Income group", annual["income_group"], "workforce_filter_income")
        with c:
            countries = country_picker(filter_rows(annual, income_group=income).drop_duplicates("iso3"), "workforce")
        reset_button("workforce")
    full_period = years == (int(annual["year"].min()), int(annual["year"].max()))
    trends, peers, models = st.tabs(["Survey trends", "Published UK peer comparisons", "Performance relationships"])
    with trends:
        with st.container(border=True, key="panel_workforce_trend"):
            st.subheader("Annual staffing and pressure")
            _surveys(store, annual, countries, years, income)
        with st.container(border=True, key="panel_workforce_scatter"):
            _vacancy_vs_burnout(store, years, income, countries, full_period)
    with peers:
        _uk_peers(store, years)
    with models:
        model_estimates(store, "controlled_estimates", "workforce", relationship="Workforce", income=income,
                        claim_ids=("F-28",) if income is None else ())
    end_page()
