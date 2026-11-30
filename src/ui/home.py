from html import escape

import streamlit as st

from src import config

from .components import end_page
from .data import evidence, table


def welcome(dashboard):
    store = evidence()
    with st.container(key="welcome_hero"):
        intro, art = st.columns([1.25, 1], gap="large", vertical_alignment="center")
        with intro:
            st.markdown(
                f'<p class="apex-eyebrow">Apex Intelligence</p><div class="apex-product">{config.BRAND_NAME}</div>'
                '<h1 class="apex-hero-title">From Data to <span>Decisions.</span></h1>'
                '<p class="apex-hero-subtitle">Healthcare Capacity, Recovery and Resource Intelligence.</p>'
                '<p class="apex-hero-description">See where care came under pressure, how access changed, '
                'and which health systems still face longer waits.</p>',
                unsafe_allow_html=True,
            )
            with st.container(key="enter_platform"):
                st.page_link(dashboard, label="Enter Platform", width="stretch")
        with art, st.container(key="hero_art"):
            st.image(config.ASSETS / "Apex Intelligence Robot Bust.png", width="stretch",
                     alt="White and orange robot with Apex Intelligence lettering across its visor")

    st.subheader("Dataset coverage")
    coverage = store.get_claim("F-01")["calculated_value"]
    years = table(store, "country_annual_overview")["year"].nunique()
    pairs = (
        (
            (f"{coverage['country.csv']:,}", "Countries"),
            (f"{coverage['health_system.csv']:,}", "Healthcare regions"),
        ),
        (
            (str(years), "Years of healthcare data"),
            (f"{coverage['date.csv']:,}", "Calendar quarters"),
        ),
    )
    pair_html = []
    for pair_index, pair in enumerate(pairs):
        cards = "".join(
            f'<article class="apex-coverage-card apex-coverage-card-{card_index + 1}">'
            f'<div class="apex-coverage-value">{escape(str(value))}</div>'
            f'<div class="apex-coverage-label">{escape(label)}</div>'
            '</article>'
            for card_index, (value, label) in enumerate(pair)
        )
        pair_html.append(
            f'<div class="apex-coverage-pair apex-coverage-pair-{pair_index + 1}" '
            f'aria-label="Dataset coverage pair {pair_index + 1} of {len(pairs)}">{cards}</div>'
        )
    st.markdown(
        '<div class="apex-coverage-carousel" aria-live="polite">'
        f'<div class="apex-coverage-track">{"".join(pair_html)}</div>'
        '<div class="apex-coverage-pagination" aria-hidden="true">'
        '<span class="apex-coverage-dot apex-coverage-dot-1"></span>'
        '<span class="apex-coverage-dot apex-coverage-dot-2"></span>'
        '</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    st.markdown(f'<section class="apex-disclosure" aria-label="Data disclosure">'
                f'{escape(config.SYNTHETIC_EXPLANATION)}</section>', unsafe_allow_html=True)
    end_page()
