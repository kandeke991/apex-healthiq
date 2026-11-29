from html import escape
from pathlib import Path
from urllib.parse import quote

import streamlit as st

from src import config


PALETTE = {
    "orange": "#FF6B00", "charcoal": "#111827", "white": "#FFFFFF",
    "slate": "#F1F5F9", "muted": "#64748B", "border": "#E5E7EB",
}
CSS_PATH = Path(__file__).with_name("style.css")


@st.cache_data(show_spinner=False)
def _stylesheet(modified_at):
    return CSS_PATH.read_text(encoding="utf-8")


def apply_style():
    variables = ";".join(f"--apex-{name}:{value}" for name, value in PALETTE.items())
    css = _stylesheet(CSS_PATH.stat().st_mtime_ns)
    st.markdown(f"<style>:root {{{variables}}}\n{css}</style>", unsafe_allow_html=True)


def end_page():
    with st.container(key="source_footer"):
        st.caption(config.FOOTER)


def heading(title, description, workspace):
    st.markdown(f'<p class="apex-eyebrow">{escape(workspace)}</p>', unsafe_allow_html=True)
    st.title(title)
    st.markdown(f'<p class="apex-intro">{escape(description)}</p>', unsafe_allow_html=True)


def compact_number(value):
    for scale, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= scale:
            return f"{value / scale:.2f}".rstrip("0").rstrip(".") + suffix
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def card(value, label, detail=None, exact=None):
    note = f'<div class="apex-card-note">{escape(detail)}</div>' if detail else ""
    tooltip = f' title="{escape(str(exact), quote=True)}"' if exact is not None else ""
    return (
        f'<div class="apex-card"><div class="apex-card-value"{tooltip}>{escape(str(value))}</div>'
        f'<div class="apex-card-label">{escape(label)}</div>{note}</div>'
    )


def card_grid(items, columns=4):
    body = "".join(f'<div class="apex-card-slot">{card(*item)}</div>' for item in items)
    st.markdown(f'<div class="apex-card-grid apex-grid-{columns}">{body}</div>', unsafe_allow_html=True)


def claim_link(claim_id):
    return f"[Inspect {claim_id}](./evidence-inspector?claim={quote(claim_id, safe='')})"


def published_stat(claim):
    number = format(claim["value"], f",.{claim['display_decimals']}f")
    unit = claim["display_unit"]
    if unit == "%":
        number += unit
    elif unit == "Pearson r":
        number = "r = " + number
    elif unit == "quarters":
        number += " quarters"
    return number
