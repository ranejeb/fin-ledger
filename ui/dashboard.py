from datetime import date
import duckdb
import plotly.graph_objects as go
import streamlit as st
from analytics import metrics
from ml.forecast import forecast_month_spend, simulate_goal_monte_carlo
from ui.theme import PALETTE, style_figure


def render_dashboard(con: duckdb.DuckDBPyConnection) -> None:
    today = date.today()
    summary_df = metrics.get_monthly_summary(con)

    if summary_df.empty:
        st.info("База пуста. Добавьте операции или нажмите [*] в левой панели для генерации примера.")
        return

    cur_month_str = today.strftime("%Y-%m-01")
    cur_row = summary_df[summary_df["month_start"].astype(str) == cur_month_str]
    if not cur_row.empty:
        inc = float(next(iter(cur_row["income"]), 0.0))
        exp = float(next(iter(cur_row["expense"]), 0.0))
        sav = float(next(iter(cur_row["net_savings"]), 0.0))
        sr = float(next(iter(cur_row["savings_rate_pct"]), 0.0))
    else:
        inc = exp = sav = sr = 0.0

    all_daily_df = metrics.get_all_months_cumulative_spend(con)
    spend_fc = forecast_month_spend(all_daily_df, today)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("ДОХОДЫ // МЕС.", f"{inc:,.2f}")
    k2.metric(
        "РАСХОДЫ // МЕС.",
        f"{exp:,.2f}",
        delta=f"Прогноз: {spend_fc['predicted_total']:,.0f}" if spend_fc else None,
        delta_color="inverse",
    )
    k3.metric("ОСТАТОК (СБЕРЕЖЕНИЯ)", f"{sav:,.2f}")
    k4.metric("НОРМА СБЕРЕЖЕНИЙ", f"{sr:.1f}%", help="Доля дохода, оставшаяся после всех расходов")

    st.divider()

    # Блок 1: Печатная штрихованная диаграмма потоков и минималистичный рейтинг категорий
    col1, col2 = st.columns([1.35, 1])
    with col1:
        st.subheader("01 // ДИНАМИКА ДОХОДОВ И РАСХОДОВ")
        fig_cf = go.Figure()
        fig_cf.add_bar(
            x=summary_df["month_start"],
            y=summary_df["income"],
            name="Доходы",
            marker=dict(
                color=PALETTE["paper_dark"],
                line=dict(color=PALETTE["green"], width=1.5),
                pattern=dict(shape=".", fgcolor=PALETTE["green"], size=6),
            ),
        )
        fig_cf.add_bar(
            x=summary_df["month_start"],
            y=summary_df["expense"],
            name="Расходы",
            marker=dict(
                color=PALETTE["paper_dark"],
                line=dict(color=PALETTE["red"], width=1.5),
                pattern=dict(shape="/", fgcolor=PALETTE["red"], size=8),
            ),
        )
        fig_cf.add_scatter(
            x=summary_df["month_start"],
            y=summary_df["net_savings"],
            name="Чистый остаток",
            mode="lines+markers",
            line=dict(color=PALETTE["ink"], width=2),
            marker=dict(size=7, symbol="diamond-open", line=dict(width=2, color=PALETTE["ink"])),
        )
        fig_cf.update_layout(barmode="group", bargap=0.25, xaxis_title="", yaxis_title="Сумма")
        st.plotly_chart(style_figure(fig_cf, height=350), use_container_width=True)

    with col2:
        st.subheader("02 // СТАТЬИ РАСХОДОВ (ТЕК. МЕС.)")
        cat_spend = con.execute(
            """
            SELECT
                c.name AS category,
                c.is_essential,
                SUM(t.amount) AS total
            FROM transactions t
            JOIN categories c ON t.category_id = c.id
            WHERE c.type = 'expense' AND DATE_TRUNC('month', t.tx_date)::DATE = ?
            GROUP BY 1, 2
            ORDER BY total ASC
            """,
            [today.replace(day=1)],
        ).df()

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
                text=cat_spend["total"].map(lambda v: f" {v:,.0f}"),
                textposition="outside",
                cliponaxis=False,
            )
            fig_bar.update_layout(xaxis_title="", yaxis_title="")
            fig_bar.update_xaxes(showgrid=True, gridcolor=PALETTE["grid"], range=[0, cat_spend["total"].max() * 1.18])
            fig_bar.update_yaxes(showgrid=False)
            st.plotly_chart(style_figure(fig_bar, height=350), use_container_width=True)
            st.caption("[■] Сплошная заливка — обязательные | [▨] Штриховка — необязательные")
        else:
            st.info("В текущем месяце расходов ещё не зафиксировано.")

    st.divider()

    # Блок 2: Линейные ML-прогнозы
    st.subheader("03 // МОДЕЛИРОВАНИЕ И ПРОГНОЗ")
    m_col1, m_col2 = st.columns(2)

    with m_col1:
        st.markdown("**Прогноз расходов до конца месяца (Huber Regression)**")
        if spend_fc:
            cur_daily = all_daily_df[all_daily_df["month_start"].astype(str) == cur_month_str]
            fig_fc = go.Figure()
            fig_fc.add_scatter(
                x=spend_fc["days"],
                y=spend_fc["predicted_curve"],
                name="Расчётная траектория",
                mode="lines",
                line=dict(color=PALETTE["red"], dash="dot", width=2),
            )
            if not cur_daily.empty:
                fig_fc.add_scatter(
                    x=cur_daily["day_of_month"],
                    y=cur_daily["cumulative_spend"],
                    name="Факт (накопительно)",
                    mode="lines+markers",
                    line=dict(color=PALETTE["ink"], width=2, shape="hv"),
                    marker=dict(size=5, symbol="circle"),
                )
            fig_fc.update_layout(xaxis_title="День месяца", yaxis_title="Накопленный расход")
            st.plotly_chart(style_figure(fig_fc, height=320), use_container_width=True)
            st.caption(f"Ожидаемый итог к закрытию месяца: **{spend_fc['predicted_total']:,.2f}**")
        else:
            st.info("Для обучения модели требуется история минимум за 2 месяца.")

    with m_col2:
        st.markdown("**Достижение цели: веер сценариев (Монте-Карло)**")
        goals_df = con.execute("SELECT id, name, target_amount, current_amount, deadline FROM goals").df()
        if not goals_df.empty and len(summary_df) >= 2:
            sel_goal_name = st.selectbox("Цель", options=goals_df["name"].tolist(), label_visibility="collapsed")
            g_sub = goals_df[goals_df["name"] == sel_goal_name]
            g_curr = float(next(iter(g_sub["current_amount"]), 0.0))
            g_targ = float(next(iter(g_sub["target_amount"]), 0.0))
            g_dead = next(iter(g_sub["deadline"]), None)

            past_savings = summary_df[summary_df["month_start"].astype(str) != cur_month_str]["net_savings"].to_numpy(dtype=float)
            if len(past_savings) < 2:
                past_savings = summary_df["net_savings"].to_numpy(dtype=float)

            mc = simulate_goal_monte_carlo(
                monthly_savings=past_savings,
                current_amount=g_curr,
                target_amount=g_targ,
                deadline=g_dead,
                ref_date=today,
            )

            if mc and mc.get("already_reached"):
                st.success("Цель выполнена.")
            elif mc:
                fig_mc = go.Figure()
                fig_mc.add_scatter(
                    x=mc["dates"],
                    y=mc["p90"],
                    name="90-й перцентиль",
                    line=dict(color=PALETTE["ink_muted"], width=1, dash="dot"),
                )
                fig_mc.add_scatter(
                    x=mc["dates"],
                    y=mc["p10"],
                    name="10-й перцентиль",
                    fill="tonexty",
                    fillcolor="rgba(31, 30, 27, 0.08)",
                    line=dict(color=PALETTE["ink_muted"], width=1, dash="dot"),
                )
                fig_mc.add_scatter(
                    x=mc["dates"],
                    y=mc["p50"],
                    name="Медианный прогноз",
                    line=dict(color=PALETTE["ink"], width=2.5),
                )
                fig_mc.add_hline(
                    y=g_targ,
                    line_dash="dash",
                    line_color=PALETTE["red"],
                    annotation_text="Целевой порог",
                )
                fig_mc.update_layout(xaxis_title="", yaxis_title="Накопления")
                st.plotly_chart(style_figure(fig_mc, height=285), use_container_width=True)

                info_parts = [f"Темп: **{mc['mean_monthly_savings']:,.0f}/мес.**"]
                if mc["median_months"]:
                    info_parts.append(f"Срок: **~{mc['median_months']} мес.**")
                if mc["prob_on_time"] is not None:
                    info_parts.append(f"Вероятность в срок: **{mc['prob_on_time']}%**")
                st.caption(" // ".join(info_parts))
        else:
            st.info("Задайте цель во вкладке [^] ЦЕЛИ и накопите историю за 2 месяца.")

    st.divider()
    st.subheader("04 // РЕЕСТР ЛИМИТОВ И ДНЕВНОЙ ОСТАТОК (BURN RATE)")
    burn_df = metrics.get_budget_burn_rate(con, today)
    if not burn_df.empty:
        st.dataframe(
            burn_df,
            column_config={
                "Использовано %": st.column_config.ProgressColumn(
                    "Использовано %",
                    format="%.1f%%",
                    min_value=0,
                    max_value=100,
                )
            },
            hide_index=True,
            use_container_width=True,
        )
    else:
        st.caption("На текущий месяц лимиты не установлены.")
