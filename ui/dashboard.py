from datetime import date
import duckdb
import plotly.graph_objects as go
import streamlit as st
from analytics import metrics
from analytics.periods import (
    evaluate_envelopes,
    get_aggregated_cashflow,
    get_available_periods,
    get_billing_start_day,
    get_period_category_spend,
    get_period_kpis,
    get_cumulative_account_balance,
)
from db import queries
from ml.forecast import simulate_goal_monte_carlo
from ui.theme import PALETTE, render_ledger_progress, render_receipt_stub, style_figure


def render_dashboard(con: duckdb.DuckDBPyConnection) -> None:
    today = date.today()
    start_day = get_billing_start_day(con)

    summary_df = metrics.get_monthly_summary(con)
    if summary_df.empty:
        render_receipt_stub(
            title="РЕЕСТР ПУСТ // ОЖИДАНИЕ ДАННЫХ",
            lines=[
                "В базе пока нет ни одной транзакции.",
                "1. Откройте [Журнал и импорт] для ввода",
                "2. Или нажмите [*] Заполнить демо-данные слева.",
            ],
            status="INFO",
            position="inline",
        )
        return

    # Панель фильтров дашборда: выбор расчётного периода и счёта
    periods = get_available_periods(con, start_day)
    period_labels = [lbl for _, _, lbl in periods]

    accs_df = queries.get_accounts(con)
    acc_options: dict[str, int | None] = {"Все счета (сводно)": None}
    for _, r in accs_df.iterrows():
        acc_options[f"{r['name']} ({r['currency']})"] = int(r["id"])

    f1, f2 = st.columns([1.4, 1])
    sel_period_label = f1.selectbox("Расчётный период", options=period_labels, index=0)
    sel_acc_label = f2.selectbox("Фильтр по счёту", options=list(acc_options.keys()), index=0)

    p_start, p_end, _ = periods[period_labels.index(sel_period_label)]
    sel_acc_id = acc_options[sel_acc_label]

    inc, exp, currencies = get_period_kpis(con, p_start, p_end, account_id=sel_acc_id)
    sav = inc - exp
    sr = (sav * 100.0 / inc) if inc > 0 else 0.0
    total_bal = get_cumulative_account_balance(con, p_end, account_id=sel_acc_id)

    single_curr = next(iter(currencies), "")
    curr_tag = f" // {single_curr}" if len(currencies) == 1 and single_curr else ""

    if sel_acc_id is None and len(currencies) > 1:
        render_receipt_stub(
            title="ВНИМАНИЕ // СМЕШАННЫЕ ВАЛЮТЫ",
            lines=[
                f"В выборке счета в разных валютах: {', '.join(currencies)}.",
                "Выберите конкретный счёт в фильтре выше для точного расчёта.",
            ],
            status="WARN",
            position="inline",
        )

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric(f"ДОХОДЫ{curr_tag}", f"{inc:,.2f}")
    k2.metric(f"РАСХОДЫ{curr_tag}", f"{exp:,.2f}")
    k3.metric(f"ОСТАТОК (ПЕРИОД){curr_tag}", f"{sav:,.2f}")
    k4.metric(
        f"БАЛАНС СЧЕТОВ{curr_tag}",
        f"{total_bal:,.2f}",
        help="Начальный остаток + все доходы - все расходы по конец выбранного периода",
    )
    k5.metric("НОРМА СБЕРЕЖЕНИЙ", f"{sr:.1f}%")

    st.divider()

    # БЛОК 1: Наглядные печатные прогресс-бары по Бюджетам (конвертам) и Целям
    b_col, g_col = st.columns(2)
    with b_col:
        st.subheader("01 // ИСПОЛНЕНИЕ БЮДЖЕТНЫХ КОНВЕРТОВ")
        envelopes = evaluate_envelopes(con, p_start, start_day)
        if envelopes:
            for env in envelopes:
                render_ledger_progress(
                    title=env["name"],
                    subtitle=f"Статьи: {env['categories_str']}",
                    spent_or_current=env["spent"],
                    limit_or_target=env["effective_limit"],
                    is_budget=True,
                    rollover_delta=env["rollover_delta"],
                )
        else:
            render_receipt_stub(
                title="КОНВЕРТЫ НЕ НАСТРОЕНЫ",
                lines=[
                    "Лимиты по группам категорий ещё не заданы.",
                    "Перейдите во вкладку [%] БЮДЖЕТЫ для настройки.",
                ],
                status="INFO",
                position="inline",
            )

    with g_col:
        st.subheader("02 // ПРОГРЕСС ФИНАНСОВЫХ ЦЕЛЕЙ")
        goals_df = queries.get_goals(con)
        if not goals_df.empty:
            for _, g in goals_df.iterrows():
                dead_str = f"Срок: {g['deadline']}" if g["deadline"] is not None else "Без жёсткого срока"
                render_ledger_progress(
                    title=f"[P{g['priority']}] {g['name']}",
                    subtitle=dead_str,
                    spent_or_current=float(g["current_amount"]),
                    limit_or_target=float(g["target_amount"]),
                    is_budget=False,
                )
        else:
            render_receipt_stub(
                title="ЦЕЛИ НЕ ЗАДАНЫ",
                lines=[
                    "Финансовые цели пока отсутствуют.",
                    "Добавьте первую цель во вкладке [^] ЦЕЛИ.",
                ],
                status="INFO",
                position="inline",
            )

    st.divider()

    # БЛОК 2: График потоков на всю ширину с выбором гранулярности
    st.subheader("03 // ДИНАМИКА ДОХОДОВ И РАСХОДОВ ПО ПЕРИОДАМ")
    gran_map = {
        "По расчётным месяцам": "month",
        "По кварталам": "quarter",
        "По годам": "year",
        "За всё время": "all",
    }
    sel_gran_label = st.radio(
        "Период отчёта",
        options=list(gran_map.keys()),
        horizontal=True,
        label_visibility="collapsed",
    )
    cf_df = get_aggregated_cashflow(
        con, granularity=gran_map[sel_gran_label], start_day=start_day, account_id=sel_acc_id
    )

    fig_cf = go.Figure()
    fig_cf.add_bar(
        x=cf_df["period_label"],
        y=cf_df["income"],
        name="Доходы",
        text=cf_df["income"].map(lambda v: f"{v:,.0f}"),
        textposition="outside",
        marker=dict(
            color=PALETTE["paper_dark"],
            line=dict(color=PALETTE["green"], width=1.5),
            pattern=dict(shape=".", fgcolor=PALETTE["green"], size=6),
        ),
    )
    fig_cf.add_bar(
        x=cf_df["period_label"],
        y=cf_df["expense"],
        name="Расходы",
        text=cf_df["expense"].map(lambda v: f"{v:,.0f}"),
        textposition="outside",
        marker=dict(
            color=PALETTE["paper_dark"],
            line=dict(color=PALETTE["red"], width=1.5),
            pattern=dict(shape="/", fgcolor=PALETTE["red"], size=8),
        ),
    )
    fig_cf.update_layout(barmode="group", bargap=0.28, xaxis_title="", yaxis_title="Сумма")
    max_y = max(cf_df["income"].max(), cf_df["expense"].max()) * 1.18
    fig_cf.update_yaxes(range=[0, max_y])
    st.plotly_chart(style_figure(fig_cf, height=380), width="stretch")
    st.subheader("04 // НАКОПИТЕЛЬНЫЙ КАПИТАЛ (ОБЩАЯ ДИНАМИКА)")
    fig_w = go.Figure()
    fig_w.add_scatter(
        x=cf_df["period_label"],
        y=cf_df["cumulative_wealth"],
        name="Накопленный итог",
        mode="lines+markers+text",
        text=cf_df["cumulative_wealth"].map(lambda v: f"{v:,.0f}"),
        textposition="top center",
        fill="tozeroy",
        fillcolor="rgba(43, 76, 126, 0.12)",
        line=dict(color=PALETTE["blue"], width=2.5),
        marker=dict(size=9, symbol="square", color=PALETTE["ink"]),
    )
    fig_w.update_layout(xaxis_title="", yaxis_title="Накопленный капитал")
    st.plotly_chart(style_figure(fig_w, height=360), width="stretch")

    st.divider()

    st.subheader("05 // СТРУКТУРА РАСХОДОВ ЗА ВЫБРАННЫЙ ПЕРИОД")
    cat_spend = get_period_category_spend(con, p_start, p_end, account_id=sel_acc_id)

    if not cat_spend.empty:
        patterns = ["" if ess else "/" for ess in cat_spend["is_essential"]]
        fills = [PALETTE["ink"] if ess else PALETTE["paper_dark"] for ess in cat_spend["is_essential"]]
        fig_bar = go.Figure()
        fig_bar.add_bar(
            x=cat_spend["total"],
            y=cat_spend["category"],
            orientation="h",
            marker=dict(
                color=fills,
                line=dict(color=PALETTE["ink"], width=1.2),
                pattern=dict(shape=patterns, fgcolor=PALETTE["ink"], size=6),
            ),
            text=cat_spend["total"].map(lambda v: f" {v:,.2f}"),
            textposition="outside",
            cliponaxis=False,
        )
        fig_bar.update_xaxes(showgrid=True, gridcolor=PALETTE["grid"], range=[0, cat_spend["total"].max() * 1.18])
        fig_bar.update_yaxes(showgrid=False)
        st.plotly_chart(style_figure(fig_bar, height=max(320, len(cat_spend) * 44)), width="stretch")
        st.caption("[■] Сплошная заливка — обязательные | [▨] Штриховка — необязательные")
    else:
        render_receipt_stub(
            title="НЕТ РАСХОДОВ ЗА ПЕРИОД",
            lines=["В выбранном расчётном периоде траты не зафиксированы."],
            status="INFO",
            position="inline",
        )

    st.divider()

    st.subheader("06 // ВЕЕР ВЕРОЯТНОСТЕЙ ДОСТИЖЕНИЯ ЦЕЛИ (МОНТЕ-КАРЛО)")
    if not goals_df.empty and len(summary_df) >= 2:
        sel_goal_name = st.selectbox("Выберите цель для моделирования", options=goals_df["name"].tolist())
        g_sub = goals_df[goals_df["name"] == sel_goal_name]
        g_curr = float(next(iter(g_sub["current_amount"]), 0.0))
        g_targ = float(next(iter(g_sub["target_amount"]), 0.0))
        g_dead = next(iter(g_sub["deadline"]), None)

        past_savings = summary_df["net_savings"].to_numpy(dtype=float)
        mc = simulate_goal_monte_carlo(
            monthly_savings=past_savings,
            current_amount=g_curr,
            target_amount=g_targ,
            deadline=g_dead,
            ref_date=today,
        )

        if mc and mc.get("already_reached"):
            render_receipt_stub(
                title="ЦЕЛЬ ВЫПОЛНЕНА",
                lines=[f"Цель «{sel_goal_name}» полностью закрыта."],
                status="OK",
                position="inline",
            )
        elif mc:
            fig_mc = go.Figure()
            fig_mc.add_scatter(
                x=mc["dates"],
                y=mc["p90"],
                name="Оптимистичный (90%)",
                line=dict(color=PALETTE["ink_muted"], width=1.4, dash="dot"),
            )
            fig_mc.add_scatter(
                x=mc["dates"],
                y=mc["p10"],
                name="Пессимистичный (10%)",
                fill="tonexty",
                fillcolor="rgba(31, 30, 27, 0.10)",
                line=dict(color=PALETTE["ink_muted"], width=1.4, dash="dot"),
            )
            fig_mc.add_scatter(
                x=mc["dates"],
                y=mc["p50"],
                name="Базовый прогноз (медиана)",
                line=dict(color=PALETTE["ink"], width=3),
            )
            fig_mc.add_hline(
                y=g_targ,
                line_dash="dash",
                line_color=PALETTE["red"],
                annotation_text="Целевой порог",
            )
            st.plotly_chart(style_figure(fig_mc, height=360), width="stretch")

            info_parts = [f"Средний темп: **{mc['mean_monthly_savings']:,.0f}/мес.**"]
            if mc["median_months"]:
                info_parts.append(f"Срок: **~{mc['median_months']} мес.**")
            if mc["prob_on_time"] is not None:
                info_parts.append(f"Шанс успеть в срок: **{mc['prob_on_time']}%**")
            st.caption(" // ".join(info_parts))
    else:
        render_receipt_stub(
            title="ОЖИДАНИЕ ДАННЫХ ДЛЯ ПРОГНОЗА",
            lines=[
                "Задайте цель во вкладке [^] ЦЕЛИ",
                "и накопите историю минимум за 2 месяца.",
            ],
            status="INFO",
            position="inline",
        )
