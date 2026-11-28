from datetime import date
import duckdb
import streamlit as st
from db import queries
from ml.categorizer import parse_quick_input, predict_category_id
from ui.theme import render_ledger_table, render_receipt_stub


def render_tx_tab(con: duckdb.DuckDBPyConnection, acc_map: dict[str, int]) -> None:
    quick_text = st.text_input(
        "[>>] Быстрый ввод одной строкой (например: кофе 8.5 или зарплата 2500)",
        placeholder="Введите описание и сумму, нажмите Enter...",
    )
    parsed_amount, parsed_note = parse_quick_input(quick_text) if quick_text else (None, "")

    tx_type = st.radio(
        "Тип операции",
        options=["expense", "income"],
        format_func=lambda x: "Расход" if x == "expense" else "Доход",
        horizontal=True,
    )
    cats_df = queries.get_categories(con, tx_type)
    cat_map = dict(zip(cats_df["name"], cats_df["id"]))
    cat_names = list(cat_map.keys())

    default_cat_idx = 0
    if parsed_note and cat_names:
        hist_df = con.execute(
            """
            SELECT t.note, t.category_id FROM transactions t
            JOIN categories c ON t.category_id = c.id WHERE c.type = ?
            """,
            [tx_type],
        ).df()
        pred_id = predict_category_id(parsed_note, hist_df)
        if pred_id in cat_map.values():
            pred_name = [k for k, v in cat_map.items() if v == pred_id]
            default_cat_idx = cat_names.index(pred_name)

    with st.form("tx_form", clear_on_submit=True):
        c1, c2, c3, c4 = st.columns([1.2, 1.5, 1.5, 1.2])
        tx_date = c1.date_input("Дата", value=date.today())
        selected_cat = c2.selectbox("Категория", options=cat_names, index=default_cat_idx)
        selected_acc = c3.selectbox("Счёт", options=list(acc_map.keys()))
        amount = c4.number_input(
            "Сумма",
            min_value=0.01,
            value=float(parsed_amount) if parsed_amount and parsed_amount > 0 else 10.0,
            step=1.0,
            format="%.2f",
        )
        note = st.text_input("Комментарий", value=parsed_note)
        submitted = st.form_submit_button("[+] Сохранить операцию", type="primary")

        if submitted:
            if not selected_cat or not selected_acc:
                render_receipt_stub(
                    title="ОШИБКА РЕЕСТРА",
                    lines=["Сначала создайте хотя бы одну категорию и счёт."],
                    status="WARN",
                    position="inline",
                )
            else:
                queries.add_transaction(
                    con, tx_date, acc_map[selected_acc], cat_map[selected_cat], amount, note
                )
                st.session_state["last_receipt"] = {
                    "title": "ОПЕРАЦИЯ ЗАФИКСИРОВАНА",
                    "lines": [
                        f"Дата: {tx_date.strftime('%d.%m.%Y')}",
                        f"Категория: {selected_cat}",
                        f"Счёт: {selected_acc}",
                        f"Сумма: {amount:,.2f}",
                    ],
                    "status": "OK",
                }
                st.rerun()

    st.subheader("Последние операции в реестре")
    recent_df = queries.get_recent_transactions(con)
    if recent_df.empty:
        render_receipt_stub(
            title="ЖУРНАЛ ПУСТ",
            lines=["Записей об операциях пока нет."],
            status="INFO",
            position="inline",
        )
    else:
        render_ledger_table(recent_df)
