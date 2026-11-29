import streamlit as st

from src.aggregation_labels import EQUAL_COUNTRY, WITHIN_COUNTRY

from ..charts import METRICS, metric_label, metric_picker
from ..components import card_grid, end_page, heading
from ..data import evidence, table
from .common import (
    country_picker, download, empty, filter_rows, format_value, line_chart, model_estimates,
    optional_filter, panel, phase_chart, reference, reset_button, select_codes, select_years, year_range,
)


PREVALENCE = ("cardiovascular_prevalence_pct", "diabetes_prevalence_pct")
CANCER = "cancer_incidence_per_100k"
RESPIRATORY = "respiratory_illness_pct"
LIMITATIONS = {
    PREVALENCE[0]: "Recorded cardiovascular prevalence is a crude rate. Differences in age structure, detection and access can affect comparisons.",
    PREVALENCE[1]: "Diabetes prevalence is age-adjusted for adults aged 20–79. Detection and reporting can still affect comparisons.",
    CANCER: "Recorded diagnoses per 100,000 people are annualized and not age-standardized. Differences can reflect age structure, access, screening or reporting.",
    RESPIRATORY: "Recorded respiratory consultations include COVID-19. Consultation and reporting patterns affect this indicator.",
}


def disease_peers(store, annual, years, region, income):
    st.subheader("Prevalence by WHO region", help="Country estimates are averaged equally within each WHO region. Use the measurement notes for comparability.")
    metric = metric_picker("Prevalence measure", PREVALENCE, "disease_filter_metric")
    scoped = filter_rows(annual, who_region=region, income_group=income)
    if income:
        rows = scoped.groupby(["who_region", "year"], as_index=False)[metric].mean()
    else:
        rows = filter_rows(table(store, "disease_by_who_region"), who_region=region)
    rows = select_years(rows, years)
    st.caption(LIMITATIONS[metric])
    line_chart(rows, "year", metric, "disease_prevalence", EQUAL_COUNTRY, color="who_region")
    if not rows.empty:
        download(rows, "disease-prevalence")
    reference(store, ("F-16", "F-17") if not income and not region and years == (
        int(annual["year"].min()), int(annual["year"].max())
    ) else (), ("disease_by_who_region",))

    st.subheader("Recorded cancer incidence by income group", help=LIMITATIONS[CANCER])
    if region:
        rows = scoped.groupby(["income_group", "year"], as_index=False)[CANCER].mean()
    else:
        rows = filter_rows(table(store, "cancer_by_income"), income_group=income)
    rows = select_years(rows, years)
    line_chart(rows, "year", CANCER, "disease_cancer_incidence", EQUAL_COUNTRY, color="income_group")
    if not rows.empty:
        download(rows, "disease-cancer")
    reference(store, ("F-18",) if not income and not region and years == (
        int(annual["year"].min()), int(annual["year"].max())
    ) else (), ("cancer_by_income",))


def _respiratory(store, quarters, cohort, years, all_period):
    st.subheader("Respiratory illness across pandemic phases", help=LIMITATIONS[RESPIRATORY])
    if all_period:
        rows = table(store, "respiratory_phases")
    else:
        rows = select_years(select_codes(quarters, cohort["iso3"]), years)
        rows = rows.groupby(["year_quarter", "pandemic_phase"], as_index=False)[RESPIRATORY].mean()
        rows = rows.groupby("pandemic_phase", as_index=False)[RESPIRATORY].mean()
    if rows.empty:
        empty()
    else:
        phase_chart(rows, RESPIRATORY, "disease_respiratory")
        download(rows, "disease-respiratory")
    st.caption(LIMITATIONS[RESPIRATORY])
    reference(store, ("F-04",) if all_period else (), ("respiratory_phases", "country_quarter"))


def _profiles(store, annual, cohort, years):
    st.subheader("Country disease profiles")
    countries = country_picker(cohort, "disease", label="Profile countries")
    if cohort.empty:
        empty("No countries match these WHO region and income group filters.")
        return
    if not countries:
        st.caption("Select up to three countries to compare their disease indicators.")
        return
    columns = (*PREVALENCE, CANCER, RESPIRATORY)
    metric = metric_picker("Country disease measure", columns, "disease_filter_profile_metric")
    rows = select_years(select_codes(annual, countries), years)
    if rows.empty:
        empty()
        return
    latest = rows[rows["year"].eq(rows["year"].max())]
    card_grid([(format_value(getattr(row, metric), metric), row.country_name, f"{METRICS[metric]} · {row.year}")
               for row in latest.itertuples()], columns=3 if len(latest) == 3 else 2)
    st.caption(LIMITATIONS[metric])
    line_chart(rows, "year", metric, "disease_profiles", WITHIN_COUNTRY, color="country_name")
    shown = rows[["iso3", "country_name", "year", *columns]]
    st.dataframe(shown.drop(columns="iso3").rename(columns={key: metric_label(key) for key in columns}),
                 hide_index=True, width="stretch")
    download(shown, "disease-profile")
    reference(store, tables=("country_quarter",), label="Country measures and methodology")


def render():
    store = evidence()
    heading("Disease Intelligence", "Explore recorded disease burden and its relationship to service pressure.",
            "Healthcare analytics")
    annual = panel(store, "country_benchmark")
    quarters = table(store, "country_quarter")
    identities = annual[["iso3", "country_name", "who_region", "income_group"]].drop_duplicates("iso3")
    with st.container(border=True, key="panel_disease_controls"):
        a, b, c = st.columns(3)
        with a:
            years = year_range(annual, "disease")
        with b:
            region = optional_filter("WHO region", identities["who_region"], "disease_filter_region")
        with c:
            income = optional_filter("Income group", identities["income_group"], "disease_filter_income")
        reset_button("disease")
    cohort = filter_rows(identities, who_region=region, income_group=income)
    full = not region and not income and years == (int(annual["year"].min()), int(annual["year"].max()))
    peers, phases, profiles, models = st.tabs(
        ["Regional and income trends", "Respiratory illness", "Country profiles", "Operational relationships"]
    )
    with peers, st.container(border=True, key="panel_disease_peers"):
        disease_peers(store, annual, years, region, income)
    with phases, st.container(border=True, key="panel_disease_respiratory"):
        _respiratory(store, quarters, cohort, years, full)
    with profiles, st.container(border=True, key="panel_disease_profiles"):
        _profiles(store, annual, cohort, years)
    with models:
        model_estimates(store, "disease_operational_associations", "disease", income=income,
                        claim_ids=("PB-11",) if income is None else ())
    end_page()
