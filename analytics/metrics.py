import calendar
from datetime import date
import duckdb
import pandas as pd


def get_monthly_summary(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Доходы, расходы, чистый денежный поток и Savings Rate по месяцам."""
    return con.execute(
        """
        WITH monthly AS (
            SELECT
                DATE_TRUNC('month', t.tx_date)::DATE AS month_start,
                SUM(CASE WHEN c.type = 'income' THEN t.amount ELSE 0 END) AS income,
                SUM(CASE WHEN c.type = 'expense' THEN t.amount ELSE 0 END) AS expense,
                SUM(CASE WHEN c.type = 'expense' AND c.is_essential THEN t.amount ELSE 0 END) AS essential_expense
            FROM transactions t
            JOIN categories c ON t.category_id = c.id
            GROUP BY 1
        )
        SELECT
            month_start,
            income,
            expense,
            essential_expense,
            (income - expense) AS net_savings,
            ROUND(CASE WHEN income > 0 THEN (income - expense) * 100.0 / income ELSE 0 END, 1) AS savings_rate_pct
        FROM monthly
        ORDER BY month_start
        """
    ).df()


def get_cumulative_daily_spend(con: duckdb.DuckDBPyConnection, target_month: date) -> pd.DataFrame:
    """Накопительный итог трат по дням месяца через оконную функцию DuckDB."""
    first_day = target_month.replace(day=1)
    return con.execute(
        """
        SELECT
            t.tx_date,
            EXTRACT(DAY FROM t.tx_date)::INTEGER AS day_of_month,
            SUM(t.amount) AS daily_spend,
            SUM(SUM(t.amount)) OVER (ORDER BY t.tx_date) AS cumulative_spend
        FROM transactions t
        JOIN categories c ON t.category_id = c.id
        WHERE c.type = 'expense'
          AND DATE_TRUNC('month', t.tx_date)::DATE = ?
        GROUP BY t.tx_date
        ORDER BY t.tx_date
        """,
        [first_day],
    ).df()


def get_budget_burn_rate(con: duckdb.DuckDBPyConnection, ref_date: date) -> pd.DataFrame:
    """План-факт по бюджетам + безопасный дневной лимит (Burn Rate) до конца месяца."""
    first_day = ref_date.replace(day=1)
    days_in_month = calendar.monthrange(ref_date.year, ref_date.month)[1]
    days_left = max(1, days_in_month - ref_date.day + 1)

    df = con.execute(
        """
        SELECT
            c.name AS "Категория",
            b.limit_amount AS "Лимит",
            COALESCE(SUM(t.amount), 0) AS "Потрачено",
            b.limit_amount - COALESCE(SUM(t.amount), 0) AS "Остаток",
            ROUND(COALESCE(SUM(t.amount), 0) * 100.0 / NULLIF(b.limit_amount, 0), 1) AS "Использовано %"
        FROM budgets b
        JOIN categories c ON b.category_id = c.id
        LEFT JOIN transactions t
            ON t.category_id = b.category_id
            AND DATE_TRUNC('month', t.tx_date)::DATE = b.month_start
        WHERE b.month_start = ? AND c.type = 'expense'
        GROUP BY c.name, b.limit_amount
        ORDER BY "Использовано %" DESC
        """,
        [first_day],
    ).df()

    if not df.empty:
        df["Можно в день"] = (df["Остаток"].clip(lower=0) / days_left).round(2)
    return df

def get_all_months_cumulative_spend(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Накопительный итог расходов по дням для всех месяцев (для обучения ML-модели)."""
    return con.execute(
        """
        WITH daily AS (
            SELECT
                DATE_TRUNC('month', t.tx_date)::DATE AS month_start,
                EXTRACT(DAY FROM t.tx_date)::INTEGER AS day_of_month,
                SUM(t.amount) AS daily_spend
            FROM transactions t
            JOIN categories c ON t.category_id = c.id
            WHERE c.type = 'expense'
            GROUP BY 1, 2
        )
        SELECT
            month_start,
            day_of_month,
            SUM(daily_spend) OVER (PARTITION BY month_start ORDER BY day_of_month) AS cumulative_spend
        FROM daily
        ORDER BY month_start, day_of_month
        """
    ).df()
