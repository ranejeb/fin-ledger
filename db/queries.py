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
