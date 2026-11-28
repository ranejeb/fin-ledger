from datetime import date
import duckdb
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from analytics import metrics
from ml.forecast import forecast_month_spend, simulate_goal_monte_carlo


def render_dashboard(con: duckdb.DuckDBPyConnection) -> None:
    today = date.today()
    summary_df = metrics.get_monthly_summary(con)

    if summary_df.empty:
        st.info("Пока нет данных. Добавьте операции или сгенерируйте демо-данные в левом меню.")
        return

    # KPI текущего месяца
    cur_month_str = today.strftime("%Y-%m-01")
    cur_row = summary_df[summary_df["month_start"].astype(str) == cur_month_str]
    if not cur_row.empty:
        inc = float(cur_row["income"].iloc[0])
        exp = float(cur_row["expense"].iloc[0])
        sav = float(cur_row["net_savings"].iloc[0])
        sr = float(cur_row["savings_rate_pct"].iloc[0])
    else:
        inc = exp = sav = sr = 0.0

    # Прогноз трат на конец месяца
    all_daily_df = metrics.get_all_months_cumulative_spend(con)
    spend_fc = forecast_month_spend(all_daily_df, today)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Доходы за месяц", f"{inc:,.2f}")
    k2.metric(
        "Расходы за месяц",
        f"{exp:,.2f}",
        delta=f"Прогноз: {spend_fc['predicted_total']:,.0f}" if spend_fc else None,
        delta_color="inverse",
    )
    k3.metric("Чистые сбережения", f"{sav:,.2f}")
    k4.metric("Норма сбережений", f"{sr:.1f}%", help="Процент дохода, который остаётся после всех расходов")

    st.divider()

    # Блок 1: Графики денежного потока и структуры расходов
    col1, col2 = st.columns([1.4, 1])
    with col1:
        st.subheader("Динамика доходов и расходов")
        fig_cf = go.Figure()
        fig_cf.add_bar(x=summary_df["month_start"], y=summary_df["income"], name="Доходы", marker_color="#2ecc71")
        fig_cf.add_bar(x=summary_df["month_start"], y=summary_df["expense"], name="Расходы", marker_color="#e74c3c")
        fig_cf.add_scatter(
            x=summary_df["month_start"],
            y=summary_df["net_savings"],
            name="Сбережения",
            mode="lines+markers",
            line=dict(color="#3498db", width=3),
        )
        fig_cf.update_layout(
            barmode="group",
            height=360,
            xaxis_title="Месяц",
            yaxis_title="Сумма",
            legend=dict(orientation="h", y=1.12),
            margin=dict(l=10, r=10, t=30, b=10),
        )
        st.plotly_chart(fig_cf, use_container_width=True)

    with col2:
        st.subheader("Расходы по категориям (тек. месяц)")
        cat_spend = con.execute(
            """
            SELECT
                c.name AS "Категория",
                CASE WHEN c.is_essential THEN 'Обязательные' ELSE 'Необязательные' END AS "Тип трат",
                SUM(t.amount) AS "Сумма"
            FROM transactions t
            JOIN categories c ON t.category_id = c.id
            WHERE c.type = 'expense' AND DATE_TRUNC('month', t.tx_date)::DATE = ?
            GROUP BY 1, 2
            ORDER BY "Сумма" DESC
            """,
            [today.replace(day=1)],
        ).df()

        if not cat_spend.empty:
            fig_donut = px.pie(
                cat_spend,
                names="Категория",
                values="Сумма",
                hole=0.45,
                color_discrete_sequence=px.colors.qualitative.Set2,
            )
            fig_donut.update_traces(textposition="inside", textinfo="percent+label")
            fig_donut.update_layout(height=360, showlegend=False, margin=dict(l=10, r=10, t=30, b=10))
            st.plotly_chart(fig_donut, use_container_width=True)
        else:
            st.info("В текущем месяце пока нет расходов.")

    st.divider()

    # Блок 2: ML-прогнозы (Расходы до конца месяца + Монте-Карло для целей)
    st.subheader("🤖 Прогнозирование (ML и симуляция Монте-Карло)")
    m_col1, m_col2 = st.columns(2)

    with m_col1:
        st.markdown("**Прогноз расходов до конца месяца (Huber Regression)**")
        if spend_fc:
            cur_daily = all_daily_df[all_daily_df["month_start"].astype(str) == cur_month_str]
            fig_fc = go.Figure()
            fig_fc.add_scatter(
                x=spend_fc["days"],
                y=spend_fc["predicted_curve"],
                name="Прогноз модели",
                mode="lines",
                line=dict(color="#e67e22", dash="dash", width=2.5),
            )
            if not cur_daily.empty:
                fig_fc.add_scatter(
                    x=cur_daily["day_of_month"],
                    y=cur_daily["cumulative_spend"],
                    name="Факт (накопительно)",
                    mode="lines+markers",
                    line=dict(color="#2980b9", width=3),
                )
            fig_fc.update_layout(
                height=340,
                xaxis_title="День месяца",
                yaxis_title="Накопленные траты",
                legend=dict(orientation="h", y=1.15),
                margin=dict(l=10, r=10, t=30, b=10),
            )
            st.plotly_chart(fig_fc, use_container_width=True)
            st.caption(f"Ожидаемый итог расходов к концу месяца: **{spend_fc['predicted_total']:,.2f}**")
        else:
            st.info("Нужна история минимум за 2 месяца для построения прогноза.")

    with m_col2:
        st.markdown("**Прогноз достижения цели (Метод Монте-Карло, 3000 сценариев)**")
        goals_df = con.execute("SELECT id, name, target_amount, current_amount, deadline FROM goals").df()
        if not goals_df.empty and len(summary_df) >= 2:
            sel_goal_name = st.selectbox("Выберите цель", options=goals_df["name"].tolist(), label_visibility="collapsed")
            g_row = goals_df[goals_df["name"] == sel_goal_name].iloc[0]

            # Берём закрытые прошлые месяцы для оценки реальной скорости накоплений
            past_savings = summary_df[summary_df["month_start"].astype(str) != cur_month_str]["net_savings"].to_numpy(dtype=float)
            if len(past_savings) < 2:
                past_savings = summary_df["net_savings"].to_numpy(dtype=float)

            mc = simulate_goal_monte_carlo(
                monthly_savings=past_savings,
                current_amount=float(g_row["current_amount"]),
                target_amount=float(g_row["target_amount"]),
                deadline=g_row["deadline"],
                ref_date=today,
            )

            if mc and mc.get("already_reached"):
                st.success("Цель уже достигнута!")
            elif mc:
                fig_mc = go.Figure()
                fig_mc.add_scatter(x=mc["dates"], y=mc["p90"], name="Оптимистичный (90%)", line=dict(color="#27ae60", dash="dot"))
                fig_mc.add_scatter(x=mc["dates"], y=mc["p50"], name="Базовый (медиана)", line=dict(color="#2980b9", width=3))
                fig_mc.add_scatter(x=mc["dates"], y=mc["p10"], name="Пессимистичный (10%)", line=dict(color="#c0392b", dash="dot"))
                fig_mc.add_hline(y=float(g_row["target_amount"]), line_dash="dash", line_color="green", annotation_text="Цель")
                fig_mc.update_layout(
                    height=300,
                    xaxis_title="Дата",
                    yaxis_title="Накопления",
                    legend=dict(orientation="h", y=1.18),
                    margin=dict(l=10, r=10, t=30, b=10),
                )
                st.plotly_chart(fig_mc, use_container_width=True)

                info_parts = [f"Средние сбережения: **{mc['mean_monthly_savings']:,.0f}/мес.**"]
                if mc["median_months"]:
                    info_parts.append(f"Базовый срок: **~{mc['median_months']} мес.**")
                if mc["prob_on_time"] is not None:
                    info_parts.append(f"Шанс успеть к дедлайну: **{mc['prob_on_time']}%**")
                st.caption(" | ".join(info_parts))
        else:
            st.info("Создайте цель на вкладке «Ввод и настройки» и накопите историю хотя бы за 2 месяца.")

    # Таблица Burn Rate по бюджетам
    st.divider()
    st.subheader("Контроль бюджетов и дневной лимит (Burn Rate)")
    burn_df = metrics.get_budget_burn_rate(con, today)
    if not burn_df.empty:
        st.dataframe(burn_df, hide_index=True, use_container_width=True)
    else:
        st.caption("На текущий месяц лимиты ещё не заданы.")
