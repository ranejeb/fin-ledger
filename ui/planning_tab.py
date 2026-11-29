import duckdb
import streamlit as st
from analytics.periods import get_billing_start_day, set_billing_start_day
from db import queries
from ui.theme import render_ledger_table, render_receipt_stub


def render_budgets_tab(con: duckdb.DuckDBPyConnection) -> None:
    st.subheader("[%] НАСТРОЙКА БЮДЖЕТНЫХ КОНВЕРТОВ И РАСЧЁТНОГО ПЕРИОДА")

    cur_start_day = get_billing_start_day(con)
    with st.expander(
        f"[*] Настройки расчётного периода (сейчас месяц начинается с {cur_start_day}-го числа)",
        expanded=False,
    ):
        sc1, sc2 = st.columns([2, 1])
        new_day = sc1.number_input(
            "День начала расчётного месяца (1 = стандартный календарный месяц, 1..28)",
            min_value=1,
            max_value=28,
            value=cur_start_day,
            step=1,
        )
        if sc2.button("[+] Применить день начала"):
            set_billing_start_day(con, int(new_day))
            st.session_state["last_receipt"] = {
                "title": "РАСЧЁТНЫЙ ПЕРИОД ОБНОВЛЁН",
                "lines": [f"Новый день начала месяца: {int(new_day)}-е число"],
                "status": "OK",
            }
            st.rerun()

    st.divider()

    exp_cats = queries.get_categories(con, "expense")
    exp_map = dict(zip(exp_cats["name"], exp_cats["id"]))

    with st.form("envelope_form", clear_on_submit=True):
        st.markdown("**Создать или обновить бюджетный конверт (группу категорий)**")
        e1, e2 = st.columns([1.4, 1])
        env_name = e1.text_input("Название конверта", placeholder="Например: Обязательные траты или Досуг")
        env_limit = e2.number_input("Лимит на расчётный период", min_value=0.0, value=600.0, step=20.0)

        selected_cats = st.multiselect(
            "Выберите категории расходов, входящие в этот бюджет (можно одну или несколько)",
            options=list(exp_map.keys()),
        )
        rollover_flag = st.checkbox(
            "Включить перенос остатка / перерасхода на следующий период (Rollover)",
            value=False,
            help="Если выключено — каждый период начинается с чистого лимита. Если включено — экономия прибавится к следующему периоду, а перерасход вычтется.",
        )

        if st.form_submit_button("[+] Сохранить бюджетный конверт", type="primary"):
            if not env_name.strip() or not selected_cats:
                render_receipt_stub(
                    title="НЕПОЛНЫЕ ДАННЫЕ КОНВЕРТА",
                    lines=["Укажите название конверта", "и выберите хотя бы одну категорию."],
                    status="WARN",
                    position="inline",
                )
            else:
                cat_ids = [exp_map[c_name] for c_name in selected_cats]
                queries.upsert_envelope(con, env_name, env_limit, rollover_flag, cat_ids)
                st.session_state["last_receipt"] = {
                    "title": "БЮДЖЕТНЫЙ КОНВЕРТ СОХРАНЁН",
                    "lines": [
                        f"Конверт: {env_name.strip()}",
                        f"Лимит: {env_limit:,.2f}",
                        f"Категорий: {len(selected_cats)} | Перенос: {'Да' if rollover_flag else 'Нет'}",
                    ],
                    "status": "OK",
                }
                st.rerun()

    envs_df = queries.get_envelopes_summary(con)
    if not envs_df.empty:
        st.subheader("Активные бюджетные конверты")
        render_ledger_table(envs_df.drop(columns=["id"]))

        del_col1, del_col2 = st.columns([2, 1])
        del_name = del_col1.selectbox(
            "Удалить конверт",
            options=envs_df["Конверт"].tolist(),
            label_visibility="collapsed",
        )
        if del_col2.button("[-] Удалить выбранный"):
            target_id = int(next(iter(envs_df[envs_df["Конверт"] == del_name]["id"])))
            queries.delete_envelope(con, target_id)
            st.session_state["last_receipt"] = {
                "title": "КОНВЕРТ УДАЛЁН",
                "lines": [f"Удалён конверт: {del_name}"],
                "status": "WARN",
            }
            st.rerun()


def render_goals_tab(con: duckdb.DuckDBPyConnection) -> None:
    col_g1, col_g2 = st.columns(2)
    with col_g1:
        st.subheader("[+] Создать цель")
        with st.form("goal_form", clear_on_submit=True):
            g_name = st.text_input("Название цели", placeholder="Подушка безопасности")
            g_target = st.number_input("Целевая сумма", min_value=1.0, value=3000.0, step=100.0)
            g_curr = st.number_input("Уже накоплено", min_value=0.0, value=0.0, step=50.0)
            g_dead = st.date_input("Желаемая дата", value=None)
            g_prio = st.selectbox("Приоритет", options=[1, 2, 3], format_func=lambda x: f"Приоритет {x}")
            if st.form_submit_button("[+] Добавить цель"):
                if g_name.strip():
                    queries.add_goal(con, g_name, g_target, g_curr, g_dead, g_prio)
                    st.session_state["last_receipt"] = {
                        "title": "ФИНАНСОВАЯ ЦЕЛЬ ДОБАВЛЕНА",
                        "lines": [f"Цель: {g_name.strip()}", f"Сумма: {g_target:,.2f}"],
                        "status": "OK",
                    }
                    st.rerun()

    with col_g2:
        st.subheader("[+] Пополнить цель")
        goals_df = queries.get_goals(con)
        if not goals_df.empty:
            g_map = dict(zip(goals_df["name"], goals_df["id"]))
            with st.form("topup_form", clear_on_submit=True):
                sel_g = st.selectbox("Выберите цель", options=list(g_map.keys()))
                delta = st.number_input("Сумма пополнения", min_value=0.01, value=100.0, step=10.0)
                if st.form_submit_button("[+] Пополнить"):
                    queries.top_up_goal(con, g_map[sel_g], delta)
                    st.session_state["last_receipt"] = {
                        "title": "ЦЕЛЬ ПОПОЛНЕНА",
                        "lines": [f"Цель: {sel_g}", f"Внесено: +{delta:,.2f}"],
                        "status": "OK",
                    }
                    st.rerun()

    if not goals_df.empty:
        st.subheader("Текущие цели в реестре")
        goals_view = goals_df.drop(columns=["id", "priority"]).rename(
            columns={
                "name": "Название цели",
                "current_amount": "Накоплено",
                "target_amount": "Цель",
                "deadline": "Срок",
            }
        )
        render_ledger_table(goals_view)
