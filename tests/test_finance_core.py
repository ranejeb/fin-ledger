from datetime import date
from pathlib import Path
import duckdb
import pytest
from analytics.periods import (
    evaluate_envelopes,
    get_cumulative_account_balance,
    get_period_bounds,
)
from db import queries
from ui.import_tab import extract_number, parse_bank_date


@pytest.fixture
def mem_con():
    """Создаёт чистую in-memory БД DuckDB с применённой схемой."""
    con = duckdb.connect(":memory:")
    schema_path = Path(__file__).resolve().parent.parent / "db" / "schema.sql"
    vec_type = "FLOAT" + chr(91) + "384" + chr(93)
    sql = schema_path.read_text(encoding="utf-8").replace("__VEC_TYPE__", vec_type)
    con.execute(sql)
    # Очищаем дефолтные сиды из schema.sql, чтобы seq_* выдавали id начиная с 1 без конфликтов
    con.execute("DELETE FROM accounts")
    con.execute("DELETE FROM categories")
    yield con
    con.close()


def test_period_bounds_standard_and_custom():
    s1, e1 = get_period_bounds(date(2026, 11, 15), start_day=1)
    assert (s1, e1) == (date(2026, 11, 1), date(2026, 11, 30))

    s2, e2 = get_period_bounds(date(2026, 11, 10), start_day=22)
    assert (s2, e2) == (date(2026, 10, 22), date(2026, 11, 21))

    s3, e3 = get_period_bounds(date(2026, 12, 25), start_day=22)
    assert (s3, e3) == (date(2026, 12, 22), date(2027, 1, 21))


def test_envelope_rollover_overspend_and_savings(mem_con):
    queries.add_account(mem_con, "Карта", "BYN", 1000.0)
    queries.add_category(mem_con, "Кафе", "expense", False)
    acc_id = int(next(iter(mem_con.execute("SELECT id FROM accounts").fetchone())))
    cat_id = int(next(iter(mem_con.execute("SELECT id FROM categories").fetchone())))

    queries.upsert_envelope(mem_con, "Досуг", 100.0, True, [cat_id])

    queries.add_transaction(mem_con, date(2026, 10, 15), acc_id, cat_id, 140.0, "Ресторан")
    queries.add_transaction(mem_con, date(2026, 11, 10), acc_id, cat_id, 20.0, "Кофе")

    envs = evaluate_envelopes(mem_con, date(2026, 11, 10), start_day=1)
    assert len(envs) == 1
    first_env = next(iter(envs))
    assert first_env["rollover_delta"] == pytest.approx(-40.0)
    assert first_env["effective_limit"] == pytest.approx(60.0)
    assert first_env["spent"] == pytest.approx(20.0)


def test_cumulative_balance_across_periods(mem_con):
    queries.add_account(mem_con, "Основной", "BYN", 500.0)
    queries.add_category(mem_con, "Зарплата", "income", False)
    queries.add_category(mem_con, "Еда", "expense", True)

    acc_id = int(next(iter(mem_con.execute("SELECT id FROM accounts").fetchone())))
    inc_id = int(next(iter(mem_con.execute("SELECT id FROM categories WHERE type='income'").fetchone())))
    exp_id = int(next(iter(mem_con.execute("SELECT id FROM categories WHERE type='expense'").fetchone())))

    queries.add_transaction(mem_con, date(2026, 10, 5), acc_id, inc_id, 1000.0, "Аванс")
    queries.add_transaction(mem_con, date(2026, 10, 20), acc_id, exp_id, 300.0, "Супермаркет")
    queries.add_transaction(mem_con, date(2026, 11, 5), acc_id, exp_id, 200.0, "Продукты")

    assert get_cumulative_account_balance(mem_con, date(2026, 10, 31), acc_id) == pytest.approx(1200.0)
    assert get_cumulative_account_balance(mem_con, date(2026, 11, 30), acc_id) == pytest.approx(1000.0)


def test_bank_statement_parsers():
    assert parse_bank_date("27 ноября 2026 г.") == date(2026, 11, 27)
    assert parse_bank_date("05.03.2026 14:22:10") == date(2026, 3, 5)
    assert extract_number("-1 250,50 BYN") == pytest.approx(-1250.50)
    assert extract_number("(45,90)") == pytest.approx(-45.90)
