from functools import partial

import streamlit as st

from src import config
from src.ui import home
from src.ui.components import apply_style
from src.ui.workspaces import capacity as capacity_view, disease as disease_view, global_view
from src.ui.workspaces import intelligence, intervention, predictive, resource as resource_view, workforce as workforce_view
from src.ui.workspaces import sustainability


def build_navigation():
    dashboard = st.Page("pages/3_Executive.py", title="Executive Dashboard", url_path="executive-dashboard",
                        icon=":material/dashboard:")
    inspector = st.Page("pages/1_Evidence.py", title="Evidence Inspector", url_path="evidence-inspector",
                        icon=":material/fact_check:")
    methodology = st.Page("pages/2_Methodology.py", title="Methodology", url_path="methodology",
                          icon=":material/menu_book:")
    global_page = st.Page(global_view.render, title="Global Intelligence", url_path="global-intelligence",
                          icon=":material/public:")
    capacity = st.Page(capacity_view.render, title="Capacity and Recovery", url_path="capacity-and-recovery",
                       icon=":material/monitor_heart:")
    workforce = st.Page(workforce_view.render, title="Workforce Intelligence", url_path="workforce-intelligence",
                        icon=":material/groups:")
    resources = st.Page(resource_view.render, title="Resource Efficiency", url_path="resource-efficiency",
                        icon=":material/analytics:")
    disease = st.Page(disease_view.render, title="Disease Intelligence", url_path="disease-intelligence",
                      icon=":material/health_and_safety:")

    predictions = st.Page(predictive.render, title="Predictive Intelligence", url_path="predictive-intelligence",
                          icon=":material/query_stats:")
    confidence = st.Page(intelligence.confidence, title="Model Confidence and Robustness",
                         url_path="model-confidence", icon=":material/verified:")
    recovery_engine = st.Page(intervention.render, title="Capacity Recovery Engine",
                              url_path="capacity-recovery-engine", icon=":material/insights:")
    procurement = st.Page(sustainability.render, title="Sustainability and Procurement",
                          url_path="sustainability-and-procurement", icon=":material/inventory_2:")
    welcome = st.Page(partial(home.welcome, dashboard),
                      title="Welcome", default=True, icon=":material/home:")
    return {
        "": [welcome],
        "Overview": [dashboard, global_page],
        "Healthcare analytics": [capacity, workforce, resources, disease],
        "Decision intelligence": [predictions, recovery_engine, procurement],
        "Evidence and governance": [inspector, methodology, confidence],
    }


def sidebar(groups, current):
    with st.sidebar:
        st.markdown(
            '<div class="apex-sidebar-brand"><span class="apex-brand-symbol" aria-hidden="true">A</span>'
            f'<div><div class="apex-brand-title">{config.BRAND_NAME}</div>'
            '<div class="apex-brand-subtitle">Apex Intelligence</div></div></div>',
            unsafe_allow_html=True,
        )
        for group, pages in groups.items():
            if group:
                st.markdown(f'<div class="apex-nav-heading">{group.upper()}</div>', unsafe_allow_html=True)
            for page in pages:
                if current.url_path == page.url_path:
                    with st.container(key="active_navigation"):
                        st.page_link(page, label=page.title, icon=page.icon, width="stretch")
                else:
                    st.page_link(page, label=page.title, icon=page.icon, width="stretch")


st.set_page_config(page_title=config.BRAND_NAME, layout="wide", initial_sidebar_state="auto")
groups = build_navigation()
current = st.navigation(groups, position="hidden")
apply_style()
if current.url_path:
    sidebar(groups, current)
current.run()
