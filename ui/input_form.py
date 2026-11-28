from datetime import date
import duckdb
import streamlit as st
from db import queries
from ml.categorizer import parse_quick_input, predict_category_id


def render_input_section(con: duckdb.DuckDBPyConnection) -> None:
    tab_tx, tab_cats, tab_budgets, tab_goals = st.tabs(
        ["➕ Операция", "🗂 Категории и счета", "📊 Бюджеты", "🎯 Цели"]
    )

    accounts_df = queries.get_accounts(con)
    acc_map = dict(zip(accounts_df["name"], accounts_df["id"]))

    # --- 1. Ввод транзакции ---
    with tab_tx:
        quick_text = st.text_input(
            "⚡ Быстрый ввод одной строкой (например: кофе 8.5 или зарплата 2500)",
            placeholder="Введите описание и сумму, нажмите Enter...",
        )
        parsed_amount, parsed_note = parse_quick_input(quick_text) if quick_text else (None, "")

        tx_type = st.radio(
            "Тип операции",
            options=["expense", "income"],
            format_func=lambda x: "Расход" if x == "expense" else "Доход",
            horizontal=True,
        )
        cats_df = queries.get_categories(con, tx_type)
        cat_map = dict(zip(cats_df["name"], cats_df["id"]))
        cat_names = list(cat_map.keys())

        # Пробуем предсказать категорию через ML, если есть история
        default_cat_idx = 0
        if parsed_note and cat_names:
            hist_df = con.execute(
                """
                SELECT t.note, t.category_id FROM transactions t
                JOIN categories c ON t.category_id = c.id WHERE c.type = ?
                """,
                [tx_type],
            ).df()
            pred_id = predict_category_id(parsed_note, hist_df)
            if pred_id in cat_map.values():
                pred_name = [k for k, v in cat_map.items() if v == pred_id][0]
                default_cat_idx = cat_names.index(pred_name)

        with st.form("tx_form", clear_on_submit=True):
            c1, c2, c3, c4 = st.columns([1.2, 1.5, 1.5, 1.2])
            tx_date = c1.date_input("Дата", value=date.today())
            selected_cat = c2.selectbox("Категория", options=cat_names, index=default_cat_idx)
            selected_acc = c3.selectbox("Счёт", options=list(acc_map.keys()))
            amount = c4.number_input(
                "Сумма",
                min_value=0.01,
                value=float(parsed_amount) if parsed_amount and parsed_amount > 0 else 10.0,
                step=1.0,
                format="%.2f",
            )
            note = st.text_input("Комментарий", value=parsed_note)
            submitted = st.form_submit_button("Сохранить операцию", type="primary")

            if submitted:
                if not selected_cat or not selected_acc:
                    st.error("Сначала создайте хотя бы одну категорию и счёт.")
                else:
                    queries.add_transaction(
                        con, tx_date, acc_map[selected_acc], cat_map[selected_cat], amount, note
                    )
                    st.success("Операция добавлена!")
                    st.rerun()

        st.subheader("Последние операции")
        recent_df = queries.get_recent_transactions(con)
        st.dataframe(recent_df, hide_index=True, use_container_width=True)

    # --- 2. Добавление категорий (доход/расход) и счетов ---
    with tab_cats:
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

    # --- 3. Бюджеты на месяц ---
    with tab_budgets:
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

    # --- 4. Финансовые цели ---
    with tab_goals:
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
