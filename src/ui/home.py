from html import escape

import streamlit as st

from src import config

from .components import card_grid, end_page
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
    card_grid([
        (f"{coverage['country.csv']:,}", "Countries"),
        (f"{coverage['health_system.csv']:,}", "Healthcare regions"),
        (str(years), "Years of healthcare data"),
        (f"{coverage['date.csv']:,}", "Calendar quarters"),
    ])

    st.subheader("Choose your starting point")
    roles = (
        ("Health Authority", "Compare national trends, pandemic recovery and resource allocation.", "public", "./executive-dashboard"),
        ("Hospital Administrator", "Review capacity strain, workforce pressure and regional interventions.", "monitor_heart", "./capacity-and-recovery"),
        ("Evidence Analyst", "Inspect claim calculations, assumptions, confidence and methodology.", "fact_check", "./evidence-inspector"),
    )
    for column, (title, description, icon, target) in zip(st.columns(3), roles):
        with column, st.container(key=f"card_slot_role_{icon}"), st.container(border=True, key=f"panel_role_{icon}"):
            st.markdown(f":material/{icon}: **{title}**")
            st.caption(description)
            st.markdown(f'<a class="apex-inline-link" href="{target}">Open workspace <span aria-hidden="true">→</span></a>', unsafe_allow_html=True)

    st.subheader("Explore the platform")
    options = (
        ("Capacity and Recovery", "Compare ICU occupancy, emergency access and elective waits.", "monitor_heart", "./capacity-and-recovery"),
        ("Workforce Intelligence", "Follow staffing pressure through annual vacancy and burnout surveys.", "groups", "./workforce-intelligence"),
        ("Evidence Inspector", "Trace individual findings to their source, weighting and limitations.", "fact_check", "./evidence-inspector"),
    )
    for column, (title, description, icon, target) in zip(st.columns(3), options):
        with column, st.container(key=f"card_slot_home_{icon}"), st.container(border=True, key=f"panel_home_{icon}"):
            st.markdown(f":material/{icon}: **{title}**")
            st.caption(description)
            st.markdown(f'[Open workspace <span aria-hidden="true">→</span>]({target})')
    st.markdown(f'<section class="apex-disclosure" aria-label="Data disclosure">'
                f'{escape(config.SYNTHETIC_EXPLANATION)}</section>', unsafe_allow_html=True)
    end_page()
