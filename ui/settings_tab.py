import duckdb
import streamlit as st
from db import queries
from ui.theme import render_ledger_table, render_receipt_stub


def render_settings_tab(con: duckdb.DuckDBPyConnection) -> None:
    col_c, col_a = st.columns(2)
    with col_c:
        st.subheader("[+] Новая категория")
        with st.form("new_cat_form", clear_on_submit=True):
            c_name = st.text_input("Название категории", placeholder="Например: Такси или Кэшбэк")
            c_type = st.selectbox(
                "Поток",
                options=["expense", "income"],
                format_func=lambda x: "Расход" if x == "expense" else "Доход",
            )
            c_ess = st.checkbox("Обязательная трата (ЖКХ, еда, здоровье)", value=False)
            if st.form_submit_button("[+] Добавить категорию"):
                if c_name.strip():
                    try:
                        queries.add_category(con, c_name, c_type, c_ess)
                        st.session_state["last_receipt"] = {
                            "title": "КАТЕГОРИЯ ДОБАВЛЕНА",
                            "lines": [f"Название: {c_name.strip()}", f"Поток: {c_type}"],
                            "status": "OK",
                        }
                        st.rerun()
                    except duckdb.ConstraintException:
                        render_receipt_stub(
                            title="ДУБЛИКАТ КАТЕГОРИИ",
                            lines=["Такая категория уже существует для этого типа."],
                            status="WARN",
                            position="inline",
                        )

    with col_a:
        st.subheader("[+] Новый счёт")
        with st.form("new_acc_form", clear_on_submit=True):
            a_name = st.text_input("Название счёта", placeholder="Например: Копилка")
            a_curr = st.selectbox("Валюта", options=["BYN", "USD", "EUR", "RUB"])
            a_bal = st.number_input("Начальный остаток", value=0.0, step=10.0)
            if st.form_submit_button("[+] Добавить счёт"):
                if a_name.strip():
                    try:
                        queries.add_account(con, a_name, a_curr, a_bal)
                        st.session_state["last_receipt"] = {
                            "title": "СЧЁТ ОТКРЫТ В РЕЕСТРЕ",
                            "lines": [f"Счёт: {a_name.strip()} ({a_curr})", f"Остаток: {a_bal:,.2f}"],
                            "status": "OK",
                        }
                        st.rerun()
                    except duckdb.ConstraintException:
                        render_receipt_stub(
                            title="ДУБЛИКАТ СЧЁТА",
                            lines=["Счёт с таким названием уже существует."],
                            status="WARN",
                            position="inline",
                        )

    st.divider()
    t1, t2 = st.columns(2)
    with t1:
        st.subheader("Справочник категорий")
        cats_view = con.execute(
            """
            SELECT
                name AS "Категория",
                CASE type WHEN 'expense' THEN 'Расход' ELSE 'Доход' END AS "Тип",
                CASE WHEN is_essential THEN 'Обязательная' ELSE '—' END AS "Признак"
            FROM categories ORDER BY type, name
            """
        ).df()
        render_ledger_table(cats_view)
    with t2:
        st.subheader("Справочник счетов")
        accs_view = con.execute(
            "SELECT name AS \"Счёт\", currency AS \"Валюта\", initial_balance AS \"Нач. остаток\" FROM accounts ORDER BY id"
        ).df()
        render_ledger_table(accs_view)
