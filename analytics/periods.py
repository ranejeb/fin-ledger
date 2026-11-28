import calendar
from datetime import date, timedelta
import duckdb
import pandas as pd


def get_billing_start_day(con: duckdb.DuckDBPyConnection) -> int:
    row = con.execute("SELECT value FROM app_settings WHERE key = 'billing_start_day'").fetchone()
    return int(next(iter(row), 1)) if row else 1


def set_billing_start_day(con: duckdb.DuckDBPyConnection, day: int) -> None:
    safe_day = max(1, min(28, int(day)))
    con.execute(
        """
        INSERT INTO app_settings (key, value) VALUES ('billing_start_day', ?)
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value
        """,
        [str(safe_day)],
    )


def get_period_bounds(ref_date: date, start_day: int = 1) -> tuple[date, date]:
    """
    Возвращает (period_start, period_end) для заданного дня начала расчётного месяца.
    При start_day = 1 возвращает стандартный календарный месяц.
    """
    if start_day <= 1:
        last_day = calendar.monthrange(ref_date.year, ref_date.month)[1]
        return ref_date.replace(day=1), ref_date.replace(day=last_day)

    if ref_date.day >= start_day:
        p_start = ref_date.replace(day=start_day)
        if ref_date.month == 12:
            next_m = date(ref_date.year + 1, 1, start_day)
        else:
            next_m = date(ref_date.year, ref_date.month + 1, start_day)
        p_end = next_m - timedelta(days=1)
    else:
        p_end = ref_date.replace(day=start_day - 1)
        if ref_date.month == 1:
            p_start = date(ref_date.year - 1, 12, start_day)
        else:
            p_start = date(ref_date.year, ref_date.month - 1, start_day)
    return p_start, p_end


def get_aggregated_cashflow(
    con: duckdb.DuckDBPyConnection,
    granularity: str = "month",  # 'month' | 'quarter' | 'year' | 'all'
    start_day: int = 1,
) -> pd.DataFrame:
    """Агрегирует доходы, расходы, сбережения и накопительный итог по выбранной гранулярности."""
    df = con.execute(
        """
        SELECT
            t.tx_date,
            c.type AS tx_type,
            t.amount
        FROM transactions t
        JOIN categories c ON t.category_id = c.id
        ORDER BY t.tx_date
        """
    ).df()

    if df.empty:
        return pd.DataFrame()

    df["tx_date"] = pd.to_datetime(df["tx_date"]).dt.date

    def map_label(d: date) -> str:
        if granularity == "all":
            return "Весь период"
        if granularity == "year":
            return f"{d.year}"
        if granularity == "quarter":
            q = (d.month - 1) // 3 + 1
            return f"{d.year}-Q{q}"
        # Расчётный месяц
        p_start, _ = get_period_bounds(d, start_day)
        return p_start.strftime("%Y-%m") if start_day == 1 else f"с {p_start.strftime('%d.%m.%y')}"

    df["period_sort"] = df["tx_date"].apply(
        lambda d: (
            date(2000, 1, 1)
            if granularity == "all"
            else date(d.year, 1, 1)
            if granularity == "year"
            else date(d.year, ((d.month - 1) // 3) * 3 + 1, 1)
            if granularity == "quarter"
            else get_period_bounds(d, start_day)[0]
        )
    )
    df["period_label"] = df["tx_date"].apply(map_label)

    grouped = (
        df.groupby(["period_sort", "period_label", "tx_type"], as_index=False)["amount"]
        .sum()
        .pivot(index=["period_sort", "period_label"], columns="tx_type", values="amount")
        .fillna(0.0)
        .reset_index()
        .sort_values("period_sort")
    )

    if "income" not in grouped.columns:
        grouped["income"] = 0.0
    if "expense" not in grouped.columns:
        grouped["expense"] = 0.0

    grouped["net_savings"] = grouped["income"] - grouped["expense"]
    grouped["cumulative_wealth"] = grouped["net_savings"].cumsum()
    return grouped


def evaluate_envelopes(con: duckdb.DuckDBPyConnection, ref_date: date, start_day: int = 1) -> list[dict]:
    """
    Рассчитывает исполнение бюджетных конвертов за текущий расчётный период.
    Если у конверта включён rollover_enabled, учитывает остаток/перерасход прошлого периода.
    """
    envelopes_df = con.execute(
        "SELECT id, name, monthly_limit, rollover_enabled FROM budget_envelopes ORDER BY id"
    ).df()
    if envelopes_df.empty:
        return []

    cur_start, cur_end = get_period_bounds(ref_date, start_day)
    prev_start, prev_end = get_period_bounds(cur_start - timedelta(days=1), start_day)

    results = []
    for _, env in envelopes_df.iterrows():
        env_id = int(env["id"])
        base_limit = float(env["monthly_limit"])
        rollover_on = bool(env["rollover_enabled"])

        cats_df = con.execute(
            """
            SELECT c.id, c.name
            FROM envelope_categories ec
            JOIN categories c ON ec.category_id = c.id
            WHERE ec.envelope_id = ?
            ORDER BY c.name
            """,
            [env_id],
        ).df()

        if cats_df.empty:
            continue

        cat_ids = cats_df["id"].tolist()
        cat_names = ", ".join(cats_df["name"].tolist())
        placeholders = ",".join(["?"] * len(cat_ids))

        # Расходы за текущий период
        cur_spent_row = con.execute(
            f"""
            SELECT COALESCE(SUM(amount), 0)
            FROM transactions
            WHERE category_id IN ({placeholders})
              AND tx_date BETWEEN ? AND ?
            """,
            [*cat_ids, cur_start, cur_end],
        ).fetchone()
        cur_spent = float(next(iter(cur_spent_row), 0.0))

        # Расчёт переноса (Rollover) только если опция включена для этого конверта
        rollover_delta = 0.0
        if rollover_on:
            prev_spent_row = con.execute(
                f"""
                SELECT COALESCE(SUM(amount), 0)
                FROM transactions
                WHERE category_id IN ({placeholders})
                  AND tx_date BETWEEN ? AND ?
                """,
                [*cat_ids, prev_start, prev_end],
            ).fetchone()
            prev_spent = float(next(iter(prev_spent_row), 0.0))
            # Если в прошлом периоде были операции — переносим остаток (или долг со знаком минус)
            if prev_spent > 0:
                rollover_delta = base_limit - prev_spent

        effective_limit = max(0.0, base_limit + rollover_delta)
        results.append(
            {
                "id": env_id,
                "name": str(env["name"]),
                "categories_str": cat_names,
                "base_limit": base_limit,
                "rollover_enabled": rollover_on,
                "rollover_delta": rollover_delta,
                "effective_limit": effective_limit,
                "spent": cur_spent,
                "period_label": f"{cur_start.strftime('%d.%m')} — {cur_end.strftime('%d.%m.%Y')}",
            }
        )

    return results
