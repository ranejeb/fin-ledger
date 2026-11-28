from datetime import date
import duckdb
import streamlit as st
from db import queries


def render_budgets_tab(con: duckdb.DuckDBPyConnection) -> None:
    st.subheader("Лимиты расходов на месяц")
    exp_cats = queries.get_categories(con, "expense")
    exp_map = dict(zip(exp_cats["name"], exp_cats["id"]))

    with st.form("budget_form", clear_on_submit=True):
        b1, b2, b3 = st.columns(3)
        b_month = b1.date_input("Месяц (выберите любой день месяца)", value=date.today())
        b_cat = b2.selectbox("Категория расходов", options=list(exp_map.keys()))
        b_limit = b3.number_input("Лимит на месяц", min_value=0.0, value=300.0, step=10.0)
        if st.form_submit_button("Установить / обновить лимит"):
            queries.upsert_budget(con, exp_map[b_cat], b_month, b_limit)
            st.success("Лимит сохранён!")
            st.rerun()

    budgets_df = con.execute(
        """
        SELECT b.month_start AS "Месяц", c.name AS "Категория", b.limit_amount AS "Лимит"
        FROM budgets b JOIN categories c ON b.category_id = c.id
        ORDER BY b.month_start DESC, c.name
        """
    ).df()
    st.dataframe(budgets_df, hide_index=True, use_container_width=True)


def render_goals_tab(con: duckdb.DuckDBPyConnection) -> None:
    col_g1, col_g2 = st.columns(2)
    with col_g1:
        st.subheader("Создать цель")
        with st.form("goal_form", clear_on_submit=True):
            g_name = st.text_input("Название цели", placeholder="Подушка безопасности")
            g_target = st.number_input("Целевая сумма", min_value=1.0, value=3000.0, step=100.0)
            g_curr = st.number_input("Уже накоплено", min_value=0.0, value=0.0, step=50.0)
            g_dead = st.date_input("Желаемая дата", value=None)
            g_prio = st.selectbox("Приоритет", options=[1, 2, 3], format_func=lambda x: f"Приоритет {x}")
            if st.form_submit_button("Добавить цель"):
                if g_name.strip():
                    queries.add_goal(con, g_name, g_target, g_curr, g_dead, g_prio)
                    st.success("Цель добавлена!")
                    st.rerun()

    with col_g2:
        st.subheader("Пополнить цель")
        goals_df = con.execute("SELECT id, name, current_amount, target_amount, deadline FROM goals").df()
        if not goals_df.empty:
            g_map = dict(zip(goals_df["name"], goals_df["id"]))
            with st.form("topup_form", clear_on_submit=True):
                sel_g = st.selectbox("Выберите цель", options=list(g_map.keys()))
                delta = st.number_input("Сумма пополнения", min_value=0.01, value=100.0, step=10.0)
                if st.form_submit_button("Пополнить"):
                    queries.top_up_goal(con, g_map[sel_g], delta)
                    st.success("Баланс цели обновлён!")
                    st.rerun()

    if not goals_df.empty:
        st.subheader("Текущие цели")
        st.dataframe(goals_df, hide_index=True, use_container_width=True)
