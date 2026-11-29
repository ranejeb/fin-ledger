from datetime import date
import duckdb
import pandas as pd


def get_accounts(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute("SELECT id, name, currency, initial_balance FROM accounts ORDER BY id").df()


def add_account(con: duckdb.DuckDBPyConnection, name: str, currency: str, initial_balance: float) -> None:
    con.execute(
        "INSERT INTO accounts (name, currency, initial_balance) VALUES (?, ?, ?)",
        [name.strip(), currency.upper(), initial_balance],
    )


def get_categories(con: duckdb.DuckDBPyConnection, tx_type: str | None = None) -> pd.DataFrame:
    if tx_type:
        return con.execute(
            "SELECT id, name, type, is_essential FROM categories WHERE type = ? ORDER BY name",
            [tx_type],
        ).df()
    return con.execute("SELECT id, name, type, is_essential FROM categories ORDER BY type, name").df()


def add_category(con: duckdb.DuckDBPyConnection, name: str, tx_type: str, is_essential: bool) -> None:
    essential_flag = is_essential if tx_type == "expense" else False
    con.execute(
        "INSERT INTO categories (name, type, is_essential) VALUES (?, ?, ?)",
        [name.strip(), tx_type, essential_flag],
    )


def add_transaction(
    con: duckdb.DuckDBPyConnection,
    tx_date: date,
    account_id: int,
    category_id: int,
    amount: float,
    note: str,
) -> None:
    con.execute(
        """
        INSERT INTO transactions (tx_date, account_id, category_id, amount, note)
        VALUES (?, ?, ?, ?, ?)
        """,
        [tx_date, account_id, category_id, amount, note.strip()],
    )


def get_recent_transactions(con: duckdb.DuckDBPyConnection, limit: int = 20) -> pd.DataFrame:
    return con.execute(
        """
        SELECT
            t.id,
            t.tx_date AS "Дата",
            CASE c.type WHEN 'expense' THEN 'Расход' ELSE 'Доход' END AS "Тип",
            c.name AS "Категория",
            a.name AS "Счёт",
            t.amount AS "Сумма",
            t.note AS "Комментарий"
        FROM transactions t
        JOIN categories c ON t.category_id = c.id
        JOIN accounts a ON t.account_id = a.id
        ORDER BY t.tx_date DESC, t.id DESC
        LIMIT ?
        """,
        [limit],
    ).df()


def upsert_budget(con: duckdb.DuckDBPyConnection, category_id: int, month_start: date, limit_amount: float) -> None:
    first_day = month_start.replace(day=1)
    con.execute(
        """
        INSERT INTO budgets (category_id, month_start, limit_amount)
        VALUES (?, ?, ?)
        ON CONFLICT (category_id, month_start)
        DO UPDATE SET limit_amount = EXCLUDED.limit_amount
        """,
        [category_id, first_day, limit_amount],
    )


def add_goal(
    con: duckdb.DuckDBPyConnection,
    name: str,
    target_amount: float,
    current_amount: float,
    deadline: date | None,
    priority: int,
) -> None:
    con.execute(
        """
        INSERT INTO goals (name, target_amount, current_amount, deadline, priority)
        VALUES (?, ?, ?, ?, ?)
        """,
        [name.strip(), target_amount, current_amount, deadline, priority],
    )
VEC_TYPE = "FLOAT" + chr(91) + "384" + chr(93)


def bulk_insert_transactions(
    con: duckdb.DuckDBPyConnection,
    rows: list[tuple],
) -> tuple[int, int]:
    """Вставляет батч транзакций с дедупликацией по tx_hash. Возвращает (добавлено, пропущено)."""
    before_cnt = next(iter(con.execute("SELECT COUNT(*) FROM transactions").fetchone()), 0)
    con.executemany(
        f"""
        INSERT INTO transactions (tx_date, account_id, category_id, amount, note, tx_hash, note_embedding)
        VALUES (?, ?, ?, ?, ?, ?, ?::{VEC_TYPE})
        ON CONFLICT (tx_hash) DO NOTHING
        """,
        rows,
    )
    after_cnt = next(iter(con.execute("SELECT COUNT(*) FROM transactions").fetchone()), 0)
    inserted = after_cnt - before_cnt
    skipped = len(rows) - inserted
    return inserted, skipped


def top_up_goal(con: duckdb.DuckDBPyConnection, goal_id: int, delta: float) -> None:
    con.execute(
        "UPDATE goals SET current_amount = current_amount + ? WHERE id = ?",
        [delta, goal_id],
    )

def get_notes_by_type(con: duckdb.DuckDBPyConnection, tx_type: str) -> pd.DataFrame:
    return con.execute(
        """
        SELECT t.note, t.category_id
        FROM transactions t
        JOIN categories c ON t.category_id = c.id
        WHERE c.type = ?
        """,
        [tx_type],
    ).df()


def delete_transaction(con: duckdb.DuckDBPyConnection, tx_id: int) -> None:
    con.execute("DELETE FROM transactions WHERE id = ?", [tx_id])


def update_transaction(
    con: duckdb.DuckDBPyConnection,
    tx_id: int,
    category_id: int,
    amount: float,
    note: str,
) -> None:
    con.execute(
        """
        UPDATE transactions
        SET category_id = ?, amount = ?, note = ?
        WHERE id = ?
        """,
        [category_id, amount, note.strip(), tx_id],
    )

from datetime import date
import duckdb
import pandas as pd


def get_accounts(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute("SELECT id, name, currency, initial_balance FROM accounts ORDER BY id").df()


def add_account(con: duckdb.DuckDBPyConnection, name: str, currency: str, initial_balance: float) -> None:
    con.execute(
        "INSERT INTO accounts (name, currency, initial_balance) VALUES (?, ?, ?)",
        [name.strip(), currency.upper(), initial_balance],
    )


def get_categories(con: duckdb.DuckDBPyConnection, tx_type: str | None = None) -> pd.DataFrame:
    if tx_type:
        return con.execute(
            "SELECT id, name, type, is_essential FROM categories WHERE type = ? ORDER BY name",
            [tx_type],
        ).df()
    return con.execute("SELECT id, name, type, is_essential FROM categories ORDER BY type, name").df()


def add_category(con: duckdb.DuckDBPyConnection, name: str, tx_type: str, is_essential: bool) -> None:
    essential_flag = is_essential if tx_type == "expense" else False
    con.execute(
        "INSERT INTO categories (name, type, is_essential) VALUES (?, ?, ?)",
        [name.strip(), tx_type, essential_flag],
    )


def add_transaction(
    con: duckdb.DuckDBPyConnection,
    tx_date: date,
    account_id: int,
    category_id: int,
    amount: float,
    note: str,
) -> None:
    con.execute(
        """
        INSERT INTO transactions (tx_date, account_id, category_id, amount, note)
        VALUES (?, ?, ?, ?, ?)
        """,
        [tx_date, account_id, category_id, amount, note.strip()],
    )


def get_recent_transactions(con: duckdb.DuckDBPyConnection, limit: int = 20) -> pd.DataFrame:
    return con.execute(
        """
        SELECT
            t.id,
            t.tx_date AS "Дата",
            CASE c.type WHEN 'expense' THEN 'Расход' ELSE 'Доход' END AS "Тип",
            c.name AS "Категория",
            a.name AS "Счёт",
            t.amount AS "Сумма",
            t.note AS "Комментарий"
        FROM transactions t
        JOIN categories c ON t.category_id = c.id
        JOIN accounts a ON t.account_id = a.id
        ORDER BY t.tx_date DESC, t.id DESC
        LIMIT ?
        """,
        [limit],
    ).df()


def upsert_budget(con: duckdb.DuckDBPyConnection, category_id: int, month_start: date, limit_amount: float) -> None:
    first_day = month_start.replace(day=1)
    con.execute(
        """
        INSERT INTO budgets (category_id, month_start, limit_amount)
        VALUES (?, ?, ?)
        ON CONFLICT (category_id, month_start)
        DO UPDATE SET limit_amount = EXCLUDED.limit_amount
        """,
        [category_id, first_day, limit_amount],
    )


def add_goal(
    con: duckdb.DuckDBPyConnection,
    name: str,
    target_amount: float,
    current_amount: float,
    deadline: date | None,
    priority: int,
) -> None:
    con.execute(
        """
        INSERT INTO goals (name, target_amount, current_amount, deadline, priority)
        VALUES (?, ?, ?, ?, ?)
        """,
        [name.strip(), target_amount, current_amount, deadline, priority],
    )
VEC_TYPE = "FLOAT" + chr(91) + "384" + chr(93)


def bulk_insert_transactions(
    con: duckdb.DuckDBPyConnection,
    rows: list[tuple],
) -> tuple[int, int]:
    """Вставляет батч транзакций с дедупликацией по tx_hash. Возвращает (добавлено, пропущено)."""
    before_cnt = next(iter(con.execute("SELECT COUNT(*) FROM transactions").fetchone()), 0)
    con.executemany(
        f"""
        INSERT INTO transactions (tx_date, account_id, category_id, amount, note, tx_hash, note_embedding)
        VALUES (?, ?, ?, ?, ?, ?, ?::{VEC_TYPE})
        ON CONFLICT (tx_hash) DO NOTHING
        """,
        rows,
    )
    after_cnt = next(iter(con.execute("SELECT COUNT(*) FROM transactions").fetchone()), 0)
    inserted = after_cnt - before_cnt
    skipped = len(rows) - inserted
    return inserted, skipped


def top_up_goal(con: duckdb.DuckDBPyConnection, goal_id: int, delta: float) -> None:
    con.execute(
        "UPDATE goals SET current_amount = current_amount + ? WHERE id = ?",
        [delta, goal_id],
    )

def get_notes_by_type(con: duckdb.DuckDBPyConnection, tx_type: str) -> pd.DataFrame:
    return con.execute(
        """
        SELECT t.note, t.category_id
        FROM transactions t
        JOIN categories c ON t.category_id = c.id
        WHERE c.type = ?
        """,
        [tx_type],
    ).df()


def delete_transaction(con: duckdb.DuckDBPyConnection, tx_id: int) -> None:
    con.execute("DELETE FROM transactions WHERE id = ?", [tx_id])


def update_transaction(
    con: duckdb.DuckDBPyConnection,
    tx_id: int,
    category_id: int,
    amount: float,
    note: str,
) -> None:
    con.execute(
        """
        UPDATE transactions
        SET category_id = ?, amount = ?, note = ?
        WHERE id = ?
        """,
        [category_id, amount, note.strip(), tx_id],
    )

def get_goals(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(
        "SELECT id, name, target_amount, current_amount, deadline, priority FROM goals ORDER BY priority, id"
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

def get_envelopes_summary(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(
        """
        SELECT
            be.id,
            be.name AS "Конверт",
            STRING_AGG(c.name, ', ') AS "Входящие категории",
            be.monthly_limit AS "Базовый лимит",
            CASE WHEN be.rollover_enabled THEN 'Да (с переносом)' ELSE 'Нет (сброс)' END AS "Перенос остатка"
        FROM budget_envelopes be
        LEFT JOIN envelope_categories ec ON be.id = ec.envelope_id
        LEFT JOIN categories c ON ec.category_id = c.id
        GROUP BY be.id, be.name, be.monthly_limit, be.rollover_enabled
        ORDER BY be.id
        """
    ).df()


def upsert_envelope(
    con: duckdb.DuckDBPyConnection,
    name: str,
    monthly_limit: float,
    rollover_enabled: bool,
    category_ids: list[int],
) -> None:
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute(
            """
            INSERT INTO budget_envelopes (name, monthly_limit, rollover_enabled)
            VALUES (?, ?, ?)
            ON CONFLICT (name) DO UPDATE SET
                monthly_limit = EXCLUDED.monthly_limit,
                rollover_enabled = EXCLUDED.rollover_enabled
            """,
            [name.strip(), monthly_limit, rollover_enabled],
        )
        row = con.execute("SELECT id FROM budget_envelopes WHERE name = ?", [name.strip()]).fetchone()
        env_id = int(next(iter(row)))
        con.execute("DELETE FROM envelope_categories WHERE envelope_id = ?", [env_id])
        for cid in category_ids:
            con.execute(
                "INSERT INTO envelope_categories (envelope_id, category_id) VALUES (?, ?)",
                [env_id, cid],
            )
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise


def delete_envelope(con: duckdb.DuckDBPyConnection, envelope_id: int) -> None:
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute("DELETE FROM envelope_categories WHERE envelope_id = ?", [envelope_id])
        con.execute("DELETE FROM budget_envelopes WHERE id = ?", [envelope_id])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
