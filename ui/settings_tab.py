import duckdb
import streamlit as st
from db import queries


def render_settings_tab(con: duckdb.DuckDBPyConnection) -> None:
    col_c, col_a = st.columns(2)
    with col_c:
        st.subheader("Новая категория")
        with st.form("new_cat_form", clear_on_submit=True):
            c_name = st.text_input("Название категории", placeholder="Например: Такси или Кэшбэк")
            c_type = st.selectbox(
                "Поток",
                options=["expense", "income"],
                format_func=lambda x: "Расход" if x == "expense" else "Доход",
            )
            c_ess = st.checkbox("Обязательная трата (ЖКХ, еда, здоровье)", value=False)
            if st.form_submit_button("Добавить категорию"):
                if c_name.strip():
                    try:
                        queries.add_category(con, c_name, c_type, c_ess)
                        st.success(f"Категория «{c_name}» создана!")
                        st.rerun()
                    except duckdb.ConstraintException:
                        st.warning("Такая категория уже существует для этого типа.")

    with col_a:
        st.subheader("Новый счёт")
        with st.form("new_acc_form", clear_on_submit=True):
            a_name = st.text_input("Название счёта", placeholder="Например: Копилка")
            a_curr = st.selectbox("Валюта", options=["BYN", "USD", "EUR", "RUB"])
            a_bal = st.number_input("Начальный остаток", value=0.0, step=10.0)
            if st.form_submit_button("Добавить счёт"):
                if a_name.strip():
                    try:
                        queries.add_account(con, a_name, a_curr, a_bal)
                        st.success(f"Счёт «{a_name}» создан!")
                        st.rerun()
                    except duckdb.ConstraintException:
                        st.warning("Счёт с таким названием уже есть.")
