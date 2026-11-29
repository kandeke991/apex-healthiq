import plotly.express as px
import streamlit as st

from .intelligence import capacity_index, recovery_index

from src import config
from src.aggregation_labels import EQUAL_COUNTRY, EQUAL_REGION, WITHIN_COUNTRY

from ..charts import METRICS, SERIES, chart_block, metric_picker
from ..components import card_grid, end_page, heading
from ..data import evidence, table
from .common import (
    country_picker, download, empty, line_chart, optional_filter, panel, peer_trend,
    phase_chart, reference, reset_button, select_codes,
)


CAPACITY_METRICS = ("icu_occupancy_pct", "ed_4hr_pct", "elective_wait_weeks", "beds_per_1000")
STATUS = ("Full recovery", "Near recovery", "Partial recovery", "No recovery")


def surge_intensity(rows, threshold):
    return rows.loc[rows["icu_occupancy_pct"].gt(threshold)].copy().assign(
        excess_pp=lambda frame: frame["icu_occupancy_pct"] - threshold
    )


def _trend(store, quarters, selected):
    metric = metric_picker("Quarterly capacity measure", CAPACITY_METRICS, "capacity_filter_metric")
    phase = optional_filter("Phase for trend", config.PHASES, "capacity_filter_phase", "All phases")
    rows = select_codes(quarters, selected) if selected else quarters
    if not selected:
        # The Phase 1B headline series take precedence where present.
        if metric in ("icu_occupancy_pct", "ed_4hr_pct"):
            rows = table(store, "quarterly_signals")
        else:
            rows = rows.groupby(["year_quarter", "pandemic_phase"], as_index=False)[metric].mean()
    if phase:
        rows = rows[rows["pandemic_phase"].eq(phase)]
    line_chart(rows, "year_quarter", metric, "capacity_trend",
               WITHIN_COUNTRY if selected else EQUAL_COUNTRY, color="country_name" if selected else None)
    if not rows.empty:
        download(rows, "capacity-trend")


def _phases(store, quarters, selected):
    st.subheader("Pandemic phase comparison")
    metric = metric_picker("Phase comparison measure", CAPACITY_METRICS, "capacity_filter_phase_metric")
    if metric in ("icu_occupancy_pct", "ed_4hr_pct"):
        published = table(store, "acute_phase_comparison")
        rows = select_codes(published, selected) if selected else published[published["iso3"].eq("ALL")]
    else:
        rows = select_codes(quarters, selected) if selected else quarters
        groups = ["pandemic_phase", "country_name"] if selected else ["pandemic_phase"]
        rows = rows.groupby(groups, as_index=False)[metric].mean()
    phase_chart(rows, metric, "capacity_phases", WITHIN_COUNTRY if selected else EQUAL_COUNTRY,
                color="country_name" if selected else None)
    reference(store, ("F-02", "F-03", "PB-03") if not selected else (),
              ("acute_phase_comparison", "country_quarter"))


def _surges(store, selected):
    st.subheader("ICU surge frequency and intensity")
    first, second = st.columns(2)
    with first:
        threshold = st.selectbox("ICU occupancy threshold", config.SURGE_SENSITIVITY,
                                 index=config.SURGE_SENSITIVITY.index(config.SURGE_THRESHOLD),
                                 format_func=lambda value: f"{value}%", key="capacity_filter_threshold")
    with second:
        phase = st.selectbox("Surge phase", list(config.PHASES), index=1, key="capacity_filter_surge_phase")
    name = "icu_surge" if selected else "icu_surge_sensitivity"
    counts = table(store, name)
    counts = counts[counts["threshold_pct"].eq(threshold) & counts["pandemic_phase"].eq(phase)]
    if selected:
        counts = select_codes(counts, selected)
    region_quarters = panel(store, "quarterly_performance")
    region_quarters = region_quarters[region_quarters["pandemic_phase"].eq(phase)]
    if selected:
        region_quarters = select_codes(region_quarters, selected)
    events = surge_intensity(region_quarters, threshold)
    surge_count = int(counts["surge_observations"].sum())
    valid = int(counts["valid_observations"].sum())
    card_grid([
        (f"{surge_count:,} / {valid:,}", "Region-quarters above threshold", phase),
        (f"{surge_count / valid:.1%}" if valid else "—", "Share above threshold"),
        (f"{events['excess_pp'].mean():.1f} pp" if not events.empty else "—", "Mean excess above threshold"),
    ], columns=3)
    if events.empty:
        empty(f"No region-quarter occupancy exceeded {threshold}% in this view.")
    else:
        figure = px.box(events, x="excess_pp", y="country_name", orientation="h", points="outliers",
                        color_discrete_sequence=SERIES, hover_data=["year_quarter"],
                        labels={"excess_pp": "Occupancy above threshold (percentage points)", "country_name": "Country"})
        chart_block(figure, EQUAL_REGION, "capacity_surge", height=max(300, 100 + 16 * events["iso3"].nunique()))
        download(events[["iso3", "country_name", "system_code", "year_quarter", "pandemic_phase",
                         "icu_occupancy_pct", "excess_pp"]].assign(threshold_pct=threshold), "capacity-surge")
    st.caption("Frequency divides exceedances by valid region-quarters. Intensity measures excess percentage points among exceedances.")
    reference(store, ("F-31", "PB-05") if not selected and phase == "Acute Pandemic" else (), (name,))


def _elective_ranking(store, selected):
    st.subheader("Elective waiting-time recovery")
    st.caption("Ranked by the 2024 gap to the 2019 annual baseline. Recovery categories use the published 2019, 2021 and 2024 comparison.")
    rows = table(store, "elective_recovery_rank")
    if selected:
        rows = select_codes(rows, selected)
    status = optional_filter("Recovery classification", STATUS, "capacity_filter_recovery_class")
    if status:
        rows = rows[rows["recovery_status"].eq(status)]
    status_counts = rows["recovery_status"].value_counts()
    card_grid([(int(status_counts.get(label, 0)), label) for label in ((status,) if status else STATUS)],
              columns=2 if status else 4)
    if rows.empty:
        empty("No countries in this selection have that recovery classification.")
    else:
        rows = rows.sort_values("recovery_gap_weeks").reset_index(drop=True)
        cols = {"country_name": "Country", "wait_2019_weeks": "2019 wait (weeks)",
                "wait_2021_weeks": "2021 wait (weeks)", "wait_2024_weeks": "2024 wait (weeks)",
                "recovery_gap_weeks": "Gap to 2019 (weeks)", "recovery_status": "Elective recovery"}
        figure = px.bar(rows, x="recovery_gap_weeks", y="country_name", color="recovery_status", orientation="h",
                        labels={k: v for k, v in cols.items()}, color_discrete_sequence=SERIES,
                        category_orders={"country_name": rows["country_name"].tolist(), "recovery_status": list(STATUS)})
        chart_block(figure, WITHIN_COUNTRY, "capacity_ranking", height=max(285, 110 + 16 * len(rows)))
        st.dataframe(rows[list(cols)].rename(columns=cols), hide_index=True, width="stretch")
        download(rows, "capacity-recovery")
    reference(store, ("F-05", "F-06", "PB-04") if not selected and status is None else (),
              ("elective_recovery_rank",))


def _comparisons(store):
    st.subheader("Nordic countries and Germany")
    trajectories = table(store, "elective_recovery_quarters")
    line_chart(trajectories, "year_quarter", "elective_wait_weeks", "capacity_nordics", WITHIN_COUNTRY,
               color="country_name")
    download(trajectories, "capacity-nordics")
    reference(store, ("F-07",), ("elective_recovery_quarters",))

    st.subheader("United Kingdom and EU elective access")
    uk_eu = table(store, "uk_eu_annual")
    baseline_year = config.BRIEF_ANNUAL_BASELINE_YEAR
    uk_eu = uk_eu.assign(
        uk_baseline_weeks=uk_eu.loc[uk_eu["year"].eq(baseline_year), "uk_wait_weeks"].iat[0]
    )
    peer_trend(uk_eu, {"uk_wait_weeks": "United Kingdom", "eu_wait_weeks": "EU member countries",
                             "uk_baseline_weeks": f"UK {baseline_year} baseline"},
               "elective_wait_weeks", EQUAL_COUNTRY, "capacity_uk_eu")
    download(uk_eu, "capacity-uk-eu")
    reference(store, ("F-08", "F-09"), ("uk_eu_annual",))


def _timing(store):
    st.subheader("Recovery Gap Intelligence")
    st.caption("Published all-country sequence. Vacancy and burnout peaks are based on annual Q4 surveys.")
    claim = store.get_claim("F-32")
    rows = table(store, "signal_peak_timing")
    landmarks = {row["signal"] for row in claim["calculated_value"]}
    rows = rows[rows["signal"].isin(landmarks)]
    card_grid([
        (row.period, row.signal, f"{row.quarters_from_icu_peak:+d} quarters from ICU peak")
        for row in rows.itertuples()
    ])
    st.markdown("The intervals describe when signals were observed. They do not establish whether one indicator caused another to change.")
    download(rows, "capacity-timing")
    reference(store, ("F-32", "PB-12"), ("signal_peak_timing",))


def render():
    store = evidence()
    heading("Capacity and Recovery", "Track the shock to acute care and the remaining gap in elective access.", "Healthcare analytics")
    quarters = table(store, "country_quarter")
    with st.container(border=True, key="panel_capacity_controls"):
        selected = country_picker(quarters[["iso3", "country_name"]].drop_duplicates(), "capacity")
        st.caption("Country filters apply to capacity, surge and elective recovery views.")
        reset_button("capacity")
    labels = ["Capacity and surge", "Elective recovery", "Published peer comparisons", "Recovery gap timing"]
    tabs = st.tabs([*labels, "Strain and recovery indices"] if store.has_models else labels)
    observed, elective, benchmarks, timing = tabs[:4]
    with observed:
        with st.container(border=True, key="panel_capacity_trend"):
            _trend(store, quarters, selected)
        with st.container(border=True, key="panel_capacity_phases"):
            _phases(store, quarters, selected)
        with st.container(border=True, key="panel_capacity_surge"):
            _surges(store, selected)
    with elective:
        with st.container(border=True, key="panel_capacity_rank"):
            _elective_ranking(store, selected)
    with benchmarks:
        st.caption("These published peer groups have a fixed country scope.")
        _comparisons(store)
    with timing:
        _timing(store)
    if store.has_models:
        with tabs[4]:
            st.caption("Index views use the ranking and recovery selections below.")
            with st.container(border=True, key="panel_capacity_indices"):
                capacity_index(store)
            with st.container(border=True, key="panel_recovery_index"):
                recovery_index(store)
    end_page()
