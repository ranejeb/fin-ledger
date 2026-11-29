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
        hist_df = queries.get_notes_by_type(con, tx_type)
        pred_id = predict_category_id(parsed_note, hist_df)
        if pred_id in cat_map.values():
            pred_name = next(k for k, v in cat_map.items() if v == pred_id)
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
    recent_df = queries.get_recent_transactions(con, limit=30)
    if recent_df.empty:
        render_receipt_stub(
            title="ЖУРНАЛ ПУСТ",
            lines=["Записей об операциях пока нет."],
            status="INFO",
            position="inline",
        )
        return

    render_ledger_table(recent_df, max_rows=30)

    # Блок управления существующими операциями (редактирование / удаление)
    with st.expander("[~] Изменить или удалить операцию из списка выше", expanded=False):
        all_cats = queries.get_categories(con)
        all_cat_map = dict(zip(all_cats["name"], all_cats["id"]))

        tx_options = {
            f"ID #{r['id']} | {r['Дата']} | {r['Категория']} | {r['Сумма']} | {r['Комментарий']}": int(r["id"])
            for _, r in recent_df.iterrows()
        }
        sel_label = st.selectbox("Выберите операцию", options=list(tx_options.keys()))
        sel_id = tx_options[sel_label]
        sel_row = recent_df[recent_df["id"] == sel_id].iloc[0]

        ec1, ec2, ec3 = st.columns([1.4, 1, 1.8])
        cur_cat_name = str(sel_row["Категория"])
        cat_keys = list(all_cat_map.keys())
        cat_idx = cat_keys.index(cur_cat_name) if cur_cat_name in cat_keys else 0

        new_cat = ec1.selectbox("Новая категория", options=cat_keys, index=cat_idx, key="edit_tx_cat")
        new_amt = ec2.number_input("Новая сумма", min_value=0.01, value=float(sel_row["Сумма"]), step=1.0, key="edit_tx_amt")
        new_note = ec3.text_input("Новый комментарий", value=str(sel_row["Комментарий"]), key="edit_tx_note")

        b1, b2 = st.columns([1, 1])
        if b1.button("[+] Сохранить правки"):
            queries.update_transaction(con, sel_id, all_cat_map[new_cat], new_amt, new_note)
            st.session_state["last_receipt"] = {
                "title": f"ЗАПИСЬ #{sel_id} ОБНОВЛЕНА",
                "lines": [f"Категория: {new_cat}", f"Сумма: {new_amt:,.2f}"],
                "status": "OK",
            }
            st.rerun()

        if b2.button("[-] Удалить операцию"):
            queries.delete_transaction(con, sel_id)
            st.session_state["last_receipt"] = {
                "title": f"ЗАПИСЬ #{sel_id} УДАЛЕНА",
                "lines": [f"Удалена сумма: {float(sel_row['Сумма']):,.2f}"],
                "status": "WARN",
            }
            st.rerun()
