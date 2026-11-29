from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from src import config
from src.aggregation_labels import EQUAL_COUNTRY
from src.phase1b_inputs import _read_parquet
from src.phase1c_sources import read_json

from ..charts import METRICS, SERIES, chart_block, metric_label, trend
from ..components import claim_link
from ..data import _stamp, published_findings, table


def reset_button(prefix, *, after_reset=None):
    def reset():
        for key in tuple(st.session_state):
            if key.startswith(f"{prefix}_filter_"):
                del st.session_state[key]
        if after_reset is not None:
            after_reset()

    st.button("Reset filters", key=f"{prefix}_reset", on_click=reset, icon=":material/restart_alt:")


def optional_filter(label, values, key, all_label="All"):
    return st.selectbox(label, [None, *sorted(set(values))],
                        format_func=lambda value: all_label if value is None else str(value), key=key)


def clear_excluded(key, options):
    """Drop selections invalidated by a dependent filter before mounting its widget."""
    value = st.session_state.get(key)
    if isinstance(value, list):
        valid = [item for item in value if item in options]
        if valid != value:
            st.session_state[key] = valid
    elif value is not None and value not in options:
        st.session_state.pop(key)


def filter_rows(rows, **choices):
    for field, value in choices.items():
        if value is not None:
            rows = rows[rows[field].eq(value)]
    return rows


def select_codes(rows, codes):
    return rows[rows["iso3"].isin(codes)]


def select_years(rows, years):
    return rows[rows["year"].between(*years)]


def year_range(annual, prefix):
    years = sorted(int(year) for year in annual["year"].unique())
    return st.select_slider("Calendar years", options=years, value=(years[0], years[-1]),
                            key=f"{prefix}_filter_years")


def country_picker(identities, prefix, *, label="Compare countries", maximum=3):
    options = identities.sort_values("country_name").set_index("iso3")["country_name"].to_dict()
    key = f"{prefix}_filter_countries"
    clear_excluded(key, options)
    if len(st.session_state.get(key, [])) > maximum:
        st.session_state[key] = st.session_state[key][:maximum]
    return st.multiselect(label, list(options), format_func=options.__getitem__, max_selections=maximum,
                          placeholder="All eligible countries", key=key)


@st.cache_data(show_spinner=False)
def _panel(path: Path, receipt: Path, revision):
    quality = read_json(receipt)
    if quality["status"] != "Passed":
        raise ValueError("Phase 1A quality checks did not pass.")
    return _read_parquet(path, quality["processed"][path.stem])


def panel(store, name):
    path = config.PROCESSED / f"{name}.parquet"
    receipt = store.output / "data_quality_report.json"
    try:
        return _panel(path, receipt, (_stamp(path), _stamp(receipt)))
    except (OSError, KeyError, ValueError):
        st.error("Restore the validated Phase 1A inputs to view this workspace.")
        st.caption(config.FOOTER)
        st.stop()


def download(rows, name, label="Download filtered data"):
    st.download_button(label, rows.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"apex-{name}.csv", mime="text/csv", key=f"{name}_csv",
                       icon=":material/download:", on_click="ignore")


def empty(message="No observations match these filters. Adjust the filters or reset them."):
    st.info(message)


def format_value(value, metric):
    if pd.isna(value):
        return "—"
    if metric == "health_spend_per_capita_usd":
        return f"${value:,.0f}"
    if config.MEASUREMENT_UNITS.get(metric) == "%":
        return f"{value:,.1f}%"
    return f"{value:,.2f}"


def reference(store, ids=(), tables=(), *, label="Published evidence and methods"):
    with st.expander(label):
        pack = published_findings(store) if ids else {}
        for claim_id in ids:
            claim = pack[claim_id]
            detail = store.supporting_calculation(claim_id)
            st.markdown(f"**{claim_id} · {claim['evidence_tier']} · {claim['period']}**")
            st.write(claim["finding_description"])
            if claim["interpretation"] != claim["finding_description"]:
                st.write(claim["interpretation"])
            st.caption(detail["weighting_label"])
            st.write(detail["formula"])
            st.caption(detail["limitations"])
            st.caption("Supporting data · " + ", ".join(detail["supporting_outputs"]))
            st.markdown(claim_link(claim_id))
        for name in tables:
            metadata = store.table_metadata(name)
            st.markdown(f"**{name.replace('_', ' ').title()} · {metadata['period']}**")
            st.write(metadata["aggregation"])
            st.caption(metadata["limitations"])
            st.caption("Supporting data · " + metadata["file"])


def line_chart(rows, x, metric, key, weighting, *, color=None, height=360):
    if rows.empty or rows[metric].isna().all():
        empty()
        return
    quarters = sorted(rows[x].unique()) if x == "year_quarter" else None
    figure = trend(rows, x, metric, color=color, ticks=quarters,
                   labels={x: "Calendar quarter" if quarters else "Calendar year",
                           metric: metric_label(metric), color: "Series"} if color else
                          {x: "Calendar quarter" if quarters else "Calendar year", metric: metric_label(metric)})
    chart_block(figure, weighting, key, height=height)


def peer_trend(rows, names, metric, weighting, key):
    if rows.empty:
        empty("The selected years don’t have published rows for this comparison.")
        return
    long = rows.melt(id_vars="year", value_vars=list(names), var_name="peer", value_name=metric)
    long["peer"] = long["peer"].map(names)
    line_chart(long, "year", metric, key, weighting, color="peer")


def phase_chart(rows, metric, key, weighting=EQUAL_COUNTRY, *, color=None):
    figure = px.bar(rows, x="pandemic_phase", y=metric, color=color, barmode="group",
                    color_discrete_sequence=SERIES, category_orders={"pandemic_phase": list(config.PHASES)},
                    labels={"pandemic_phase": "Pandemic phase", metric: metric_label(metric)})
    chart_block(figure, weighting, key)


def model_estimates(store, source, prefix, *, relationship=None, income=None, claim_ids=()):
    st.subheader("Controlled associations")
    st.caption("Published 2018–2024 model estimates for the selected income group, with region-clustered intervals.")
    rows = table(store, source)
    rows = filter_rows(rows, relationship=relationship, income_group=income or "All countries", cluster="system_id")
    if rows.empty:
        empty("No published model estimates are available for this peer group.")
        return
    specifications = sorted(rows["specification"].unique(), reverse=True)
    if len(specifications) > 1:
        left, right = st.columns(2)
        with left:
            specification = st.selectbox("Model adjustment", specifications, key=f"{prefix}_filter_adjustment")
        with right:
            outcome = _model_outcome(rows[rows["specification"].eq(specification)], prefix)
    else:
        specification = specifications[0]
        outcome = _model_outcome(rows, prefix)
    shown = filter_rows(rows, outcome=outcome, specification=specification)
    labels = {"log2_spend": "Spending (doubling)", **METRICS}
    display = shown.assign(Predictor=shown["term"].map(labels).fillna(shown["term"]))[
        ["Predictor", "coefficient", "ci_low", "ci_high", "predictor_unit", "outcome_unit", "n"]]
    st.dataframe(display.rename(columns={
        "coefficient": "Estimate", "ci_low": "95% CI lower", "ci_high": "95% CI upper",
        "predictor_unit": "Predictor unit", "outcome_unit": "Outcome unit", "n": "Observations",
    }), hide_index=True, width="stretch")
    st.caption("These associations describe the fitted model. Case mix, service volumes and other unobserved factors can affect the estimates.")
    with st.expander("Specification for the selected outcome"):
        for formula in shown["formula"].drop_duplicates():
            st.code(formula, language=None, wrap_lines=True)
        st.caption("Standard errors are clustered by healthcare region.")
    download(shown, f"{prefix}-model", "Download model estimates")
    reference(store, claim_ids, (source,), label="Model evidence and methods")


def _model_outcome(rows, prefix):
    options = sorted(rows["outcome"].unique())
    key = f"{prefix}_filter_model_outcome"
    clear_excluded(key, options)
    return st.selectbox("Model outcome", options, format_func=METRICS.__getitem__, key=key)
