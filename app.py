import streamlit as st
from db.connection import get_connection
from db.seed import seed_demo_data
from ui.dashboard import render_dashboard
from ui.input_form import render_input_section
from ui.theme import inject_typewriter_css, render_receipt_stub

st.set_page_config(page_title="FIN // LEDGER", layout="wide")
inject_typewriter_css()
con = get_connection()

with st.sidebar:
    st.markdown(
        """
        <div style="border: 1.5px solid #1F1E1B; background: #F7F4EB; padding: 12px; box-shadow: 3px 3px 0px #1F1E1B; margin-bottom: 14px;">
            <div style="font-size: 22px; font-weight: bold; letter-spacing: 1px; color: #1F1E1B;">
                FIN // LEDGER
            </div>
            <div style="font-size: 13px; color: #6E6A5F; margin-top: 4px; border-top: 1px dashed #6E6A5F; padding-top: 4px;">
                ЛОКАЛЬНЫЙ ФИНАНСОВЫЙ РЕЕСТР
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    page = st.radio(
        "НАВИГАЦИЯ",
        [" Сводка и прогнозы", " Журнал и импорт"],
        label_visibility="collapsed",
    )
    st.divider()
    if st.button("[*] Заполнить демо-данные (6 мес.)"):
        added = seed_demo_data(con)
        st.session_state["last_receipt"] = {
            "title": "ДЕМО-РЕЕСТР СФОРМИРОВАН",
            "lines": [
                "Период: 6 месяцев истории",
                f"Добавлено записей: {added}",
                "Бюджеты и цели инициализированы.",
            ],
            "status": "OK",
        }
        st.rerun()

if page == " Сводка и прогнозы":
    st.title("ФИНАНСОВЫЙ ОТЧЁТ // АНАЛИТИКА")
    render_dashboard(con)
else:
    st.title("ЖУРНАЛ ОПЕРАЦИЙ // ВВОД И ИМПОРТ")
    render_input_section(con)

if "last_receipt" in st.session_state:
    rc = st.session_state.pop("last_receipt")
    render_receipt_stub(
        rc["title"],
        rc["lines"],
        status=rc.get("status", "OK"),
        position="toast",
    )
