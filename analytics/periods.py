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
    granularity: str = "month",
    start_day: int = 1,
    account_id: int | None = None,
) -> pd.DataFrame:
    """Агрегирует доходы, расходы, сбережения и накопительный итог по выбранной гранулярности."""
    acc_where = "WHERE t.account_id = ?" if account_id is not None else ""
    params = [account_id] if account_id is not None else []
    df = con.execute(
        f"""
        SELECT t.tx_date, c.type AS tx_type, t.amount
        FROM transactions t
        JOIN categories c ON t.category_id = c.id
        {acc_where}
        ORDER BY t.tx_date
        """,
        params,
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

def get_available_periods(con: duckdb.DuckDBPyConnection, start_day: int = 1) -> list[tuple[date, date, str]]:
    """Возвращает список (p_start, p_end, label) всех расчётных периодов, где есть операции, плюс текущий."""
    today = date.today()
    cur_start, cur_end = get_period_bounds(today, start_day)
    periods_map: dict[date, tuple[date, date, str]] = {
        cur_start: (cur_start, cur_end, f"{cur_start.strftime('%d.%m.%Y')} — {cur_end.strftime('%d.%m.%Y')} (Текущий)")
    }

    dates_df = con.execute("SELECT DISTINCT tx_date FROM transactions ORDER BY tx_date DESC").df()
    if not dates_df.empty:
        for d in pd.to_datetime(dates_df["tx_date"]).dt.date:
            ps, pe = get_period_bounds(d, start_day)
            if ps not in periods_map:
                periods_map[ps] = (ps, pe, f"{ps.strftime('%d.%m.%Y')} — {pe.strftime('%d.%m.%Y')}")

    return [periods_map[k] for k in sorted(periods_map.keys(), reverse=True)]


def get_period_kpis(
    con: duckdb.DuckDBPyConnection,
    p_start: date,
    p_end: date,
    account_id: int | None = None,
) -> tuple[float, float, list[str]]:
    """Возвращает (доходы, расходы, список_используемых_валют) за выбранный период и счёт."""
    acc_filter = "AND t.account_id = ?" if account_id is not None else ""
    params = [p_start, p_end] + ([account_id] if account_id is not None else [])

    row = con.execute(
        f"""
        SELECT
            COALESCE(SUM(CASE WHEN c.type = 'income' THEN t.amount ELSE 0 END), 0) AS inc,
            COALESCE(SUM(CASE WHEN c.type = 'expense' THEN t.amount ELSE 0 END), 0) AS exp
        FROM transactions t
        JOIN categories c ON t.category_id = c.id
        WHERE t.tx_date BETWEEN ? AND ? {acc_filter}
        """,
        params,
    ).fetchone()

    cur_query = (
        "SELECT DISTINCT a.currency FROM transactions t JOIN accounts a ON t.account_id = a.id"
        + (" WHERE t.account_id = ?" if account_id is not None else "")
    )
    cur_params = [account_id] if account_id is not None else []
    currencies = [r[0] for r in con.execute(cur_query, cur_params).fetchall()]

    inc = float(row[0]) if row else 0.0
    exp = float(row[1]) if row else 0.0
    return inc, exp, currencies


def get_period_category_spend(
    con: duckdb.DuckDBPyConnection,
    p_start: date,
    p_end: date,
    account_id: int | None = None,
) -> pd.DataFrame:
    """Возвращает расходы по категориям за период (с опциональным фильтром по счёту)."""
    acc_filter = "AND t.account_id = ?" if account_id is not None else ""
    params = [p_start, p_end] + ([account_id] if account_id is not None else [])
    return con.execute(
        f"""
        SELECT c.name AS category, c.is_essential, SUM(t.amount) AS total
        FROM transactions t
        JOIN categories c ON t.category_id = c.id
        WHERE c.type = 'expense' AND t.tx_date BETWEEN ? AND ? {acc_filter}
        GROUP BY 1, 2
        ORDER BY total ASC
        """,
        params,
    ).df()

def get_cumulative_account_balance(
    con: duckdb.DuckDBPyConnection,
    as_of_date: date,
    account_id: int | None = None,
) -> float:
    """Считает реальный остаток на счетах на дату as_of_date (начальный баланс + все доходы - все расходы)."""
    init_query = "SELECT COALESCE(SUM(initial_balance), 0) FROM accounts" + (
        " WHERE id = ?" if account_id is not None else ""
    )
    init_params = [account_id] if account_id is not None else []
    init_row = con.execute(init_query, init_params).fetchone()
    init_bal = float(next(iter(init_row), 0.0)) if init_row else 0.0

    tx_filter = "AND t.account_id = ?" if account_id is not None else ""
    tx_params = [as_of_date] + ([account_id] if account_id is not None else [])
    tx_row = con.execute(
        f"""
        SELECT COALESCE(
            SUM(CASE WHEN c.type = 'income' THEN t.amount ELSE -t.amount END),
            0
        )
        FROM transactions t
        JOIN categories c ON t.category_id = c.id
        WHERE t.tx_date <= ? {tx_filter}
        """,
        tx_params,
    ).fetchone()
    net_flow = float(next(iter(tx_row), 0.0)) if tx_row else 0.0
    return init_bal + net_flow
