import streamlit as st
from db.connection import get_connection
from db.seed import seed_demo_data
from ui.dashboard import render_dashboard
from ui.input_form import render_input_section

st.set_page_config(page_title="FinAnalytics", layout="wide")
con = get_connection()

with st.sidebar:
    st.header("FinAnalytics")
    page = st.radio("Раздел", ["📊 Аналитика и дашборд", "✍️ Ввод и настройки"])
    st.divider()
    if st.button("🎲 Сгенерировать демо-данные (6 мес.)"):
        added = seed_demo_data(con)
        st.success(f"Добавлено {added} операций!")
        st.rerun()

if page == "📊 Аналитика и дашборд":
    st.title("Финансовая аналитика")
    render_dashboard(con)
else:
    st.title("Ввод операций и справочники")
    render_input_section(con)
