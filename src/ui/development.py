import streamlit as st

from .components import end_page, heading


def pending(title, description, deliverable, related, related_label):
    heading(title, description, "Decision intelligence")
    with st.container(key="workspace_pending"):
        st.markdown('<p class="apex-eyebrow">In development</p>', unsafe_allow_html=True)
        st.subheader(deliverable)
        st.page_link(related, label=related_label, icon=":material/monitoring:")
    end_page()
