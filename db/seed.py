from datetime import date, timedelta
import random
import duckdb


def seed_demo_data(con: duckdb.DuckDBPyConnection) -> int:
    """Генерирует 6 месяцев реалистичных транзакций для тестирования аналитики и ML."""
    today = date.today()
    start_date = (today.replace(day=1) - timedelta(days=150)).replace(day=1)

    notes_pool = {
        1: ["Евроопт продукты", "Санта у дома", "Корона закупка на неделю", "Овощи и фрукты на рынке"],
        2: ["Коммунальные платежи ЕРИП", "Интернет и мобильная связь", "Аренда квартиры"],
        3: ["Проездной на месяц", "Яндекс Go такси", "Заправка А-95"],
        4: ["Кофе с собой", "Обед в кофейне", "Пицца в пятницу", "Десерт и латте"],
        5: ["Аптека витамины", "Стоматолог осмотр"],
        6: ["Кино на двоих", "Подписка на музыку", "Книги"],
    }

    rows = []
    cur_month = start_date
    while cur_month <= today:
        # Зарплата 10-го числа (в прошлом 2026 году/месяцах)
        payday = cur_month.replace(day=10)
        if payday <= today:
            rows.append((payday, 1, 7, round(random.uniform(2400, 2750), 2), "Аванс и зарплата"))

        # ЖКХ 15-го числа
        bills_day = cur_month.replace(day=15)
        if bills_day <= today:
            rows.append((bills_day, 1, 2, round(random.uniform(180, 240), 2), random.choice(notes_pool[2])))

        # Продукты ~6 раз в месяц
        for _ in range(6):
            d = cur_month.replace(day=random.randint(1, 28))
            if d <= today:
                rows.append((d, 1, 1, round(random.uniform(35, 115), 2), random.choice(notes_pool[1])))

        # Кафе и кофе ~8 раз в месяц
        for _ in range(8):
            d = cur_month.replace(day=random.randint(1, 28))
            if d <= today:
                rows.append((d, 1, 4, round(random.uniform(7, 32), 2), random.choice(notes_pool[4])))

        # Транспорт ~4 раза в месяц
        for _ in range(4):
            d = cur_month.replace(day=random.randint(1, 28))
            if d <= today:
                rows.append((d, 1, 3, round(random.uniform(9, 45), 2), random.choice(notes_pool[3])))

        # Переход на следующий месяц
        if cur_month.month == 12:
            cur_month = cur_month.replace(year=cur_month.year + 1, month=1)
        else:
            cur_month = cur_month.replace(month=cur_month.month + 1)

    con.executemany(
        "INSERT INTO transactions (tx_date, account_id, category_id, amount, note) VALUES (?, ?, ?, ?, ?)",
        rows,
    )

    # Бюджеты на текущий месяц
    this_month = today.replace(day=1)
    for cat_id, limit_val in [(1, 650.0), (2, 260.0), (3, 150.0), (4, 180.0)]:
        con.execute(
            """
            INSERT INTO budgets (category_id, month_start, limit_amount)
            VALUES (?, ?, ?) ON CONFLICT DO NOTHING
            """,
            [cat_id, this_month, limit_val],
        )

    # Демо-цель, если целей ещё нет
    goals_cnt = con.execute("SELECT COUNT(*) FROM goals").fetchone()[0]
    if goals_cnt == 0:
        con.execute(
            "INSERT INTO goals (name, target_amount, current_amount, deadline, priority) VALUES (?, ?, ?, ?, ?)",
            ["Финансовая подушка (3 мес.)", 5000.0, 1450.0, today + timedelta(days=240), 1],
        )

    return len(rows)
