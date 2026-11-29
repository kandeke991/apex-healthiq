from pathlib import Path

import streamlit as st

from src import config
from src.evidence_store import EvidenceStore


def _stamp(path: Path):
    info = path.stat()
    return info.st_mtime_ns, info.st_size


@st.cache_resource(show_spinner=False)
def _load_store(output, revision):
    return EvidenceStore(output)


def _revision(output):
    files = tuple(_stamp(output / name) for name in (
        "dashboard_data/manifest.json", "phase1b/provisional_findings.json", "claim_ledger.json"
    ))
    models = output / "phase4" / "manifest.json"
    return (*files, _stamp(models) if models.is_file() else None)


def evidence():
    output = config.OUTPUT.resolve()
    try:
        return _load_store(output, _revision(output))
    except (FileNotFoundError, KeyError, ValueError):
        st.error("The verified evidence bundle is unavailable. Restore the Phase 1 exports to load this workspace.")
        st.caption(config.FOOTER)
        st.stop()


@st.cache_data(show_spinner=False)
def _load_table(output, revision, name, file_stamp):
    return _load_store(output, revision).table(name)


def table(store, name):
    output = store.output
    try:
        return _load_table(output, _revision(output), name, _stamp(output / store.table_metadata(name)["file"]))
    except (OSError, KeyError, ValueError):
        st.error("This chart's verified input is unavailable. Restore the published Phase 1 table to continue.")
        st.caption(config.FOOTER)
        st.stop()


@st.cache_data(show_spinner=False)
def _load_executive(output, revision, file_stamp):
    return _load_store(output, revision).executive()


def executive(store):
    output = store.output
    try:
        return _load_executive(output, _revision(output), _stamp(output / "executive_findings.json"))
    except (OSError, KeyError, ValueError):
        st.error("The published executive findings are unavailable. Restore the verified Phase 1 export to continue.")
        st.caption(config.FOOTER)
        st.stop()


@st.cache_data(show_spinner=False)
def _load_pack(output, revision, file_stamp):
    return {row["claim_id"]: row for row in _load_store(output, revision).findings_pack()}


def published_findings(store):
    output = store.output
    try:
        pack = output / ("phase4/findings_pack.json" if store.has_models else "findings_pack.json")
        return _load_pack(output, _revision(output), _stamp(pack))
    except (OSError, KeyError, ValueError):
        st.error("Restore the verified Findings Pack to view the supporting evidence.")
        st.caption(config.FOOTER)
        st.stop()


@st.cache_data(show_spinner=False)
def _load_model_table(output, revision, name, file_stamp):
    return _load_store(output, revision).model_table(name)


def model_table(store, name):
    output = store.output
    try:
        return _load_model_table(output, _revision(output), name, _stamp(output / "phase4" / f"{name}.csv"))
    except (OSError, KeyError, ValueError):
        st.error("Restore the verified Phase 4 publication to open this model view.")
        st.caption(config.FOOTER)
        st.stop()
