import plotly.express as px
import streamlit as st

from .intelligence import resource_index

from src.aggregation_labels import EQUAL_COUNTRY, PEER_COUNTS, WITHIN_COUNTRY

from ..charts import SERIES, chart_block, metric_label, metric_picker
from ..components import card_grid, end_page, heading
from ..data import evidence, table
from .common import (
    country_picker, download, empty, filter_rows, format_value, line_chart, model_estimates,
    optional_filter, panel, peer_trend, reference, reset_button, select_codes, select_years, year_range,
)


SPENDING = "health_spend_per_capita_usd"
PAIRINGS = {
    "Spending and emergency department access": (SPENDING, "ed_4hr_pct"),
    "Spending and elective waits": (SPENDING, "elective_wait_weeks"),
    "Beds and inpatient length of stay": ("beds_per_1000", "avg_length_of_stay_days"),
}


def _spending(store, rows):
    st.subheader("Healthcare spending per person")
    latest = rows[rows["year"].eq(rows["year"].max())]
    if latest.empty or latest[SPENDING].isna().all():
        empty()
        return
    highest = latest.sort_values(SPENDING, ascending=False).iloc[0]
    card_grid([
        (f"{len(latest):,}", "Countries in the latest year", str(int(highest["year"]))),
        (format_value(highest[SPENDING], SPENDING), "Highest observed spending per person", highest["country_name"]),
    ], columns=2)
    figure = px.bar(latest.sort_values(SPENDING), x=SPENDING, y="country_name", color="income_group",
                    orientation="h", color_discrete_sequence=SERIES,
                    labels={SPENDING: metric_label(SPENDING), "country_name": "Country", "income_group": "Income group"})
    chart_block(figure, WITHIN_COUNTRY, "resource_spending", height=max(300, 100 + 16 * len(latest)))
    download(rows, "resource-spending")
    reference(store, tables=("spending_by_country",))


def _relationships(store, rows):
    st.subheader("Resources and service performance")
    pairing = st.selectbox("Compare measures", list(PAIRINGS), key="resource_filter_pair")
    x, y = PAIRINGS[pairing]
    selected = rows.dropna(subset=[x, y])
    if selected.empty:
        empty()
        return
    figure = px.scatter(selected, x=x, y=y, hover_name="country_name", hover_data=["year"],
                        color="income_group", color_discrete_sequence=SERIES, opacity=.72,
                        labels={x: metric_label(x), y: metric_label(y), "income_group": "Income group", "year": "Year"})
    chart_block(figure, WITHIN_COUNTRY, "resource_relationships", height=390)
    st.caption("Each point represents a country and year. Spending is in nominal annualized US dollars. See Model evidence for adjusted estimates.")
    download(selected[["iso3", "country_name", "year", "income_group", x, y]], "resource-relationship")
    reference(store, tables=("country_annual_overview",))


def _benchmarks(store, years, income):
    st.caption("Published benchmarks retain their full country coverage within each selected peer group.")
    st.subheader("Income and healthcare financing benchmarks")
    names = {"Income group": "income_group", "Healthcare financing model": "healthcare_model"}
    group = names[st.selectbox("Benchmark grouping", list(names), key="resource_filter_peer_group")]
    metric = metric_picker("Benchmark measure", (SPENDING, "beds_per_1000", "ed_4hr_pct", "elective_wait_weeks",
                                                   "avg_length_of_stay_days", "readmission_30d_pct"),
                           "resource_filter_peer_metric")
    rows = select_years(filter_rows(table(store, "spending_peer_groups"), grouping=group), years)
    if income and group == "income_group":
        rows = rows[rows["peer"].eq(income)]
    line_chart(rows, "year", metric, "resource_peers", EQUAL_COUNTRY, color="peer")
    download(rows, "resource-peers")
    reference(store, tables=("spending_peer_groups",))

    st.subheader("United Kingdom and EU spending")
    st.caption("The annual comparison uses the selected years. The cards summarize the published full-period comparison.")
    uk_eu = select_years(table(store, "uk_eu_annual"), years)
    claim = store.get_claim("F-10")
    card_grid([
        (format_value(claim["calculated_value"][column], SPENDING), label, claim["period"])
        for column, label in (("uk_spend_usd", "UK annualized USD per person"), ("eu_spend_usd", "EU annualized USD per person"))
    ], columns=2)
    peer_trend(uk_eu, {"uk_spend_usd": "United Kingdom", "eu_spend_usd": "EU member countries"},
               SPENDING, EQUAL_COUNTRY, "resource_uk_eu")
    download(uk_eu[["year", "uk_spend_usd", "eu_spend_usd", "spend_gap_usd"]], "resource-uk-eu")
    reference(store, ("F-10", "F-11") if years[1] == 2024 else ("F-10",), ("uk_eu_annual",))


def _pressure(store, countries, income, years):
    st.subheader("Regional stay and readmission gaps")
    source = "resource_pressure_by_region"
    rows = select_years(filter_rows(table(store, source), income_group=income), years)
    if countries:
        rows = select_codes(rows, countries)
    if rows.empty:
        empty()
        return
    calendar = sorted(rows["year"].unique(), reverse=True)
    year = st.selectbox("Regional benchmark year", calendar, key="resource_filter_pressure_year")
    rows = rows[rows["year"].eq(year)].dropna(subset=["stay_gap_days", "readmission_gap_pp"])
    if rows.empty:
        empty("No regions in this view have both verified peer benchmarks.")
        return
    rows = rows.assign(above_both=rows["stay_gap_days"].gt(0) & rows["readmission_gap_pp"].gt(0))
    count = int(rows["above_both"].sum())
    card_grid([(count, "Regions above both benchmarks", str(year)),
               (len(rows), "Regions with both peer benchmarks", str(year))], columns=2)
    if st.checkbox("Show above-both regions only", key="resource_filter_above_both"):
        rows = rows[rows["above_both"]]
    if rows.empty:
        empty("No regions in this view are above both peer benchmarks.")
    else:
        figure = px.scatter(rows, x="stay_gap_days", y="readmission_gap_pp", color="income_group",
                            color_discrete_sequence=SERIES, hover_name="system_code", hover_data=["country_name"],
                            labels={"stay_gap_days": "Length-of-stay gap (days)", "readmission_gap_pp":
                                    "Readmission gap (percentage points)", "income_group": "Income group"})
        figure.add_hline(y=0, line_dash="dot", line_color="#64748B")
        figure.add_vline(x=0, line_dash="dot", line_color="#64748B")
        chart_block(figure, PEER_COUNTS, "resource_pressure", height=390)
        st.dataframe(rows[["system_code", "country_name", "stay_gap_days", "readmission_gap_pp"]]
                     .sort_values("stay_gap_days", ascending=False), hide_index=True, width="stretch")
        download(rows, "resource-pressure")
    st.caption("Each benchmark uses other countries in the same income group and year. Gaps measure operational pressure.")
    reference(store, ("PB-08",) if not countries and income is None and year == 2024 else (), (source,))


def render():
    store = evidence()
    heading("Resource Efficiency", "Compare spending, beds and service performance with published resource benchmarks.",
            "Healthcare analytics")
    annual = panel(store, "country_benchmark")
    with st.container(border=True, key="panel_resource_controls"):
        a, b, c = st.columns(3)
        with a:
            years = year_range(annual, "resource")
        with b:
            income = optional_filter("Income group", annual["income_group"], "resource_filter_income")
        with c:
            countries = country_picker(filter_rows(annual, income_group=income).drop_duplicates("iso3"), "resource")
        reset_button("resource")
    rows = select_years(filter_rows(annual, income_group=income), years)
    if countries:
        rows = select_codes(rows, countries)
    labels = ["Spending and performance", "Published peer benchmarks", "Regional gaps", "Model evidence"]
    tabs = st.tabs([*labels, "Resource Efficiency Index"] if store.has_models else labels)
    overview, peers, stays, models = tabs[:4]
    with overview:
        with st.container(border=True, key="panel_resource_spend"):
            _spending(store, rows)
        with st.container(border=True, key="panel_resource_relationships"):
            _relationships(store, rows)
    with peers:
        _benchmarks(store, years, income)
    with stays:
        with st.container(border=True, key="panel_resource_gaps"):
            _pressure(store, countries, income, years)
    with models:
        model_estimates(store, "controlled_estimates", "resource", relationship="Spending and beds", income=income,
                        claim_ids=("F-29", "F-37", "PB-10") if income is None else ())
        st.subheader("Null diagnostics")
        st.caption("Published full-study model checks. An inconclusive finding leaves a range of effects compatible with the data.")
        diagnostics = table(store, "null_diagnostics")
        st.dataframe(diagnostics[["question", "outcome", "cut", "diagnosis", "p_holm"]],
                     hide_index=True, width="stretch")
        download(diagnostics, "resource-null-diagnostics")
        reference(store, ("PB-13",), ("null_diagnostics",))
    if store.has_models:
        with tabs[4], st.container(border=True, key="panel_resource_index"):
            st.caption("The index uses the peer group and ranking selections below.")
            resource_index(store)
    end_page()
