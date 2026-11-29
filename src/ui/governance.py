import json
import re

import streamlit as st

from src import config
from src.board_briefing import evidence_report

from .components import claim_link, end_page, heading
from .data import evidence, model_table, table
from .workspaces.common import reset_button
from .workspaces.intervention import SESSION_LEDGER, cohort_scenario, scenario_profiles
from .workspaces.sustainability import default_records


CLAIM_FILTER = "inspector_filter_claim"
FORECAST_CLAIMS = {"P4-FC-WAIT": "elective_wait_weeks", "P4-FC-ED": "ed_4hr_pct", "P4-FC-ICU": "icu_occupancy_pct"}


def _filter(label, choices, key, default=None):
    options = [None, *choices]
    return st.selectbox(label, options, index=options.index(default) if default in options else 0,
                        format_func=lambda choice: str(choice) if choice is not None else "All",
                        key=f"inspector_filter_{key}")


def inspector():
    store = evidence()
    heading("Evidence Inspector", "Trace a published finding to its measurement, weighting and verification.",
            "Evidence and governance")
    published, projections = st.tabs(["Published findings", "Scenario projections"])
    with published:
        _inspect_claims(store)
    with projections:
        _inspect_scenarios(store)
    end_page()


def _inspect_claims(store):
    all_claims = store.findings()
    requested = st.query_params.get("claim")
    if st.session_state.get("inspector_link") != requested:
        for key in tuple(st.session_state):
            if key.startswith("inspector_filter_"):
                del st.session_state[key]
        st.session_state["inspector_link"] = requested
        if requested in {claim["claim_id"] for claim in all_claims}:
            st.session_state[CLAIM_FILTER] = requested
    topic, country, period, tier = st.columns([1.4, 1, 1, 1])
    with topic:
        category = _filter("Finding category", store.categories, "category")
    with country:
        tagged = {code for claim in all_claims for code in claim["country_codes"]}
        countries = table(store, "country_annual_overview")
        options = sorted(countries.loc[countries["iso3"].isin(tagged), "country_name"].unique())
        country_filter = _filter("Directly attributed country", options, "country")
    with period:
        period_filter = _filter("Measurement window", config.PHASES, "period")
    with tier:
        evidence_tier = _filter("Evidence class", sorted({claim["evidence_tier"] for claim in all_claims}), "tier")

    a, b = st.columns([2, 1])
    with a:
        query = st.text_input("Search findings", placeholder="Search by topic, source, or keyword",
                              key="inspector_filter_search").strip().casefold()
    with b:
        claim_filter = _filter("Claim ID", [claim["claim_id"] for claim in all_claims], "claim")
    def clear_link():
        if "claim" in st.query_params:
            del st.query_params["claim"]

    reset_button("inspector", after_reset=clear_link)
    results = store.findings(category=category, country=country_filter, period=period_filter, evidence_tier=evidence_tier)
    if claim_filter:
        results = [claim for claim in results if claim["claim_id"] == claim_filter]
    if query:
        results = [claim for claim in results if query in (
            f"{claim['claim_id']} {claim['category']} {claim['finding_description']} {claim['dataset_source']}"
        ).casefold()]
    st.caption(f"{len(results)} of {len(all_claims)} published findings")
    if results:
        labels = {claim["claim_id"]: f"{claim['claim_id']} · {claim['finding_description']}" for claim in results}
        selected = st.selectbox("Published finding", labels, format_func=labels.__getitem__)
        claim = store.get_claim(selected)
        calculation = store.supporting_calculation(selected)
        with st.container(border=True):
            st.subheader(claim["category"])
            st.markdown(claim["finding_description"])
            st.caption(f"{claim['claim_id']} · {claim['evidence_tier']} · {claim['period']}")
            st.markdown(f"**Weighting**  {claim['weighting_label']}")
            st.markdown(f"**Validation**  {claim['validation_status']}")
            with st.expander("Calculation and measurement"):
                st.write(calculation["formula"])
                st.caption(f"Unit: {calculation['unit']} · Analysis size: {calculation['n']}")
                st.write(calculation["aggregation_method"])
                st.write(calculation["filters"])
                st.json(calculation["calculated_value"])
                if calculation["confidence_interval"] is not None:
                    st.markdown("**Published confidence interval**")
                    st.json(calculation["confidence_interval"])
            with st.expander("Evidence references"):
                st.markdown(f"**Source datasets**  {calculation['dataset_source']}")
                st.code(calculation["script_and_function"], language=None)
                for path in calculation["supporting_outputs"]:
                    st.code(path, language=None)
                st.code(claim["reproduce_command"], language="bash")
            _model_validation(store, selected)
            with st.expander("Assumptions and limitations"):
                st.write(calculation["assumptions"])
                st.write(calculation["limitations"])
        st.download_button("Download filtered evidence report", evidence_report(results),
                           "APEX-HealthIQ-evidence-report.md", "text/markdown", on_click="ignore",
                           key=f"inspector_report_{'_'.join(labels)}", icon=":material/download:")
    else:
        st.info("No published findings match these filters.")
    st.download_button("Download claim ledger", data=store.ledger_csv(),
                       file_name="APEX-HealthIQ-claim-ledger.csv", mime="text/csv", icon=":material/download:")


def _model_validation(store, claim_id):
    if claim_id in FORECAST_CLAIMS:
        summary = model_table(store, "forecast_summary")
        with st.expander("Forecast validation results"):
            st.dataframe(summary[summary["metric"].eq(FORECAST_CLAIMS[claim_id])], hide_index=True, width="stretch")
            st.caption("Coverage applies to the regional intervals. Held-out error is reported in the target’s original units.")
    elif claim_id in {"P4-CSI", "P4-REI"}:
        source = "csi_stability" if claim_id == "P4-CSI" else "rei_diagnostics"
        with st.expander("Robustness and validation results"):
            st.dataframe(model_table(store, source), hide_index=True, width="stretch")


def _inspect_scenarios(store):
    capacity = None
    if store.has_models:
        rows, cutoffs = scenario_profiles(store)
        capacity = cohort_scenario(rows, cutoffs)
    defaults = [capacity, *default_records(capacity)]
    records = {row["scenario_id"]: row for row in defaults if row is not None}
    records.update(st.session_state.get(SESSION_LEDGER, {}))
    st.subheader("Scenario ledger")
    st.caption("Includes default projections and calculations saved in this session. Download a record to retain it.")
    selected = st.selectbox("Scenario record", list(records),
                            format_func=lambda key: f"{records[key]['title']} · {key}")
    record = store.scenario_calculation(selected, records)
    year = f"{record['data_year']} inputs" if record["data_year"] is not None else "Illustrative facility inputs"
    st.caption(f"{selected} · {record['evidence_tier']} · {year}")
    with st.expander("Calculated outcomes", expanded=True):
        st.json(record["calculated_outcomes"])
    with st.expander("Source inputs and assumptions"):
        st.json({key: record[key] for key in ("input_sources", "dataset_inputs", "assumptions")})
        if "units" in record:
            st.json(record["units"])
    with st.expander("Formulas and limitations"):
        for name, formula in record["formulas"].items():
            st.markdown(f"**{name.replace('_', ' ').capitalize()}** · {formula}")
        st.write(record["limitations"])
    st.download_button("Download scenario evidence", json.dumps(record, indent=2, ensure_ascii=False),
                       f"{selected}.json", "application/json", key=f"scenario_evidence_{selected}", on_click="ignore")


def methodology():
    heading("Methodology", "Review coverage, weighting, recovery definitions and independent verification.",
            "Evidence and governance")
    store = evidence()
    history = _sections("methodology.md")
    models = _sections("phase4_models.md")
    capacity = _sections("phase5_capacity_recovery.md")
    sustainability = _sections("phase6_sustainability.md")
    with st.expander("Dataset overview", expanded=True):
        st.markdown(config.SYNTHETIC_EXPLANATION)
        st.table({"Phase": list(config.PHASES), "First quarter": [start for start, _ in config.PHASES.values()],
                  "Last quarter": [end for _, end in config.PHASES.values()]})
        counts = store.get_claim("F-01")["calculated_value"]
        st.caption("Source rows · " + " · ".join(f"{key} ({value:,})" for key, value in counts.items()))
    with st.expander("Data preparation and validation"):
        st.markdown(history["Source structure and analytical periods"].split("| Pandemic phase |")[0].strip())
        st.write("Primary and foreign keys, missingness, units, ranges, survey-year alignment and output hashes are checked.")
        st.markdown(claim_link("F-01"))
    with st.expander("Statistical methodology"):
        st.markdown(history["Association and uncertainty"])
    with st.expander("Aggregation methods"):
        st.markdown(history["Aggregation and recovery"])
    with st.expander("CSI, HRI and REI formulas"):
        for title in ("Capacity Strain Index", "Healthcare Recovery Index", "Resource Efficiency Index"):
            st.markdown(f"#### {title}")
            st.markdown(models[title])
    with st.expander("Predictive model evaluation"):
        st.markdown(models["Next-quarter forecasting"])
    with st.expander("Capacity Recovery Engine calculations"):
        st.markdown(sustainability["Capacity correction"])
        st.markdown(capacity["Capacity accounting"])
    with st.expander("Sustainability and procurement assumptions"):
        st.markdown(sustainability["Environmental projections"])
        st.markdown(sustainability["Procurement planner"])
    with st.expander("Null findings"):
        for key in ("F-29", "PB-10", "PB-11", "PB-13"):
            claim = store.get_claim(key)
            st.write(claim["finding_description"])
            st.markdown(claim_link(key))
    with st.expander("Project limitations"):
        st.markdown(history["Evidence classes and reconciliation"])
        st.markdown(capacity["Interpretation"].split("\n\nCapacity intervention questions")[0])
    with st.expander("Reproducibility"):
        st.markdown(history["Evidence and dashboard access"])
        st.code("python -m src.run_phase1 --output ./reproduction\n"
                "python -m src.run_phase4 --output ./reproduction --processed ./reproduction/processed\n"
                "python -m src.run_phase7 --output ./reproduction --processed ./reproduction/processed\n"
                "python -m pytest -q\npython -m pip check", language="bash")
    end_page()


def _sections(filename):
    text = (config.DOCS / filename).read_text(encoding="utf-8").replace(config.FOOTER, "")
    # Repository file paths are useful as citations but cannot resolve as browser routes.
    text = re.sub(r"\[([^\]]+)\]\((?!https?://)([^)]+)\)", r"\1 (`\2`)", text)
    parts = re.split(r"^## (.+)\n", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))
