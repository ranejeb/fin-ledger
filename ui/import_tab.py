import io
import re
import duckdb
import pandas as pd
import streamlit as st
from db import queries
from ml.semantic_etl import (
    clean_bank_description,
    compute_tx_hash,
    embed_texts,
    semantic_search_transactions,
    suggest_categories_semantic,
)
from ui.theme import render_ledger_table, render_receipt_stub

RU_MONTHS = {
    "января": "01",
    "февраля": "02",
    "марта": "03",
    "апреля": "04",
    "мая": "05",
    "июня": "06",
    "июля": "07",
    "августа": "08",
    "сентября": "09",
    "октября": "10",
    "ноября": "11",
    "декабря": "12",
}


def load_bank_file(uploaded_file) -> pd.DataFrame:
    """Надёжно читает банковский CSV (UTF-8 / CP1251, любой разделитель) или XLSX."""
    if uploaded_file.name.lower().endswith(".xlsx"):
        return pd.read_excel(uploaded_file)

    raw_bytes = uploaded_file.getvalue()
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue

    if text is None:
        raise ValueError("Не удалось определить кодировку CSV-файла.")

    lines = [line for line in text.splitlines() if line.strip()]
    header_idx = 0
    keywords = ("дата", "date", "сумма", "amount", "описание", "операц", "детали", "назнач", "категор")
    for i, line in enumerate(lines[:30]):
        low = line.lower()
        if any(k in low for k in keywords) and (line.count(";") >= 2 or line.count(",") >= 2):
            header_idx = i
            break

    clean_csv = "\n".join(lines[header_idx:])
    sep = ";" if lines[header_idx].count(";") >= lines[header_idx].count(",") else ","
    return pd.read_csv(io.StringIO(clean_csv), sep=sep, engine="python", on_bad_lines="skip")


def parse_bank_date(raw_val):
    """Извлекает дату из строк вида '27 ноября 2026 г.', '28.11.2026', '2026-11-28'."""
    if raw_val is None or pd.isna(raw_val):
        return None
    s = str(raw_val).replace("\xa0", " ").replace("\u202f", " ").strip().lower()
    s = re.sub(r"\s*г\.?$", "", s).strip()

    for ru_name, num_str in RU_MONTHS.items():
        if ru_name in s:
            s = s.replace(ru_name, num_str)
            break

    parts = s.split()
    if len(parts) >= 3:
        d, m, y, *_ = parts
        if d.isdigit() and m.isdigit() and y.isdigit():
            date_part = f"{d}.{m}.{y}"
        else:
            date_part = d
    else:
        date_part, _, _ = s.partition(" ")

    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%d.%m.%y", "%d-%m-%Y"):
        try:
            return pd.to_datetime(date_part, format=fmt).date()
        except ValueError:
            continue
    dt = pd.to_datetime(date_part, dayfirst=True, errors="coerce")
    return dt.date() if pd.notna(dt) else None


def extract_number(raw_val) -> float | None:
    """Вытаскивает число из строк вида '-1 250,50 BYN', '+45.00', '(12,30)'."""
    if raw_val is None or pd.isna(raw_val):
        return None
    s = str(raw_val).replace("\xa0", "").replace("\u202f", "").replace(" ", "").replace(",", ".")
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    match = re.search(r"[-+]?\d+(?:\.\d+)?", s)
    return float(match.group(0)) if match else None
def render_import_tab(con: duckdb.DuckDBPyConnection, acc_map: dict[str, int]) -> None:
    st.subheader("[->] ИМПОРТ БАНКОВСКИХ ВЫПИСОК (CSV / XLSX)")
    uploaded = st.file_uploader("Выберите файл выписки", type=["csv", "xlsx"])

    if uploaded is not None:
        raw_df = load_bank_file(uploaded)
        st.caption(f"Загружено строк: {len(raw_df)}. Предпросмотр (первые 5 строк):")
        render_ledger_table(raw_df.head(5), max_rows=5)

        cols = list(raw_df.columns)
        m1, m2, m3, m4, m5 = st.columns(5)
        col_date = m1.selectbox("Колонка даты", options=cols, index=0)
        col_amount = m2.selectbox("Колонка суммы", options=cols, index=min(1, len(cols) - 1))
        col_note = m3.selectbox("Колонка описания", options=cols, index=min(2, len(cols) - 1))
        col_src_cat = m4.selectbox(
            "Категория банка (если есть)",
            options=["(нет в файле)"] + cols,
            index=0,
        )
        target_acc = m5.selectbox("Зачислить на счёт", options=list(acc_map.keys()), key="imp_acc")

        sign_mode = st.radio(
            "Обозначение расходов в выписке",
            options=["negative", "positive_only"],
            format_func=lambda x: (
                "Отрицательными числами (-15.50 = расход, +2000 = доход)"
                if x == "negative"
                else "Все числа положительные (считать всё расходами)"
            ),
            horizontal=True,
        )

        auto_create_cats = st.checkbox(
            "[+] Автоматически добавить категории из файла в базу данных (1-в-1, без переименования)",
            value=True,
            disabled=(col_src_cat == "(нет в файле)"),
            help="Если в файле выбрана колонка категории банка, все новые названия добавятся в справочник БД автоматически.",
        )

        if st.button("[*] Распознать и сопоставить категории"):
            with st.spinner("Анализ строк и сопоставление категорий..."):
                parsed_rows = []
                texts_for_ml = []
                for _, r in raw_df.iterrows():
                    dt = parse_bank_date(r[col_date])
                    val = extract_number(r[col_amount])

                    if dt is None or val is None or val == 0:
                        continue

                    t_type = "expense" if (sign_mode == "positive_only" or val < 0) else "income"
                    clean_desc = clean_bank_description(r[col_note])
                    src_cat_val = (
                        str(r[col_src_cat]).strip()
                        if col_src_cat != "(нет в файле)" and pd.notna(r[col_src_cat])
                        else ""
                    )

                    ml_input = f"{src_cat_val}: {clean_desc}".strip(": ") if src_cat_val else clean_desc
                    texts_for_ml.append(ml_input)

                    parsed_rows.append(
                        {
                            "Дата": dt,
                            "Тип": t_type,
                            "Сумма": round(abs(float(val)), 2),
                            "В файле": src_cat_val if src_cat_val else "—",
                            "Описание": clean_desc,
                        }
                    )

                if not parsed_rows:
                    non_empty_dt = raw_df[col_date].dropna().tolist()
                    non_empty_amt = raw_df[col_amount].dropna().tolist()
                    sample_dt = next(iter(non_empty_dt), "пусто")
                    sample_amt = next(iter(non_empty_amt), "пусто")
                    render_receipt_stub(
                        title="ОШИБКА ПАРСИНГА ВЫПИСКИ",
                        lines=[
                            "Не найдены валидные дата или сумма.",
                            f"Пример даты: {sample_dt}",
                            f"Пример суммы: {sample_amt}",
                        ],
                        status="WARN",
                        position="inline",
                    )
                else:
                    prep_df = pd.DataFrame(parsed_rows)

                    if auto_create_cats and col_src_cat != "(нет в файле)":
                        existing_cats = set(queries.get_categories(con)["name"].tolist())
                        for _, r_cat in prep_df[["В файле", "Тип"]].drop_duplicates().iterrows():
                            cat_title = str(r_cat["В файле"]).strip()
                            if cat_title and cat_title != "—" and cat_title not in existing_cats:
                                try:
                                    queries.add_category(con, cat_title, r_cat["Тип"], is_essential=False)
                                    existing_cats.add(cat_title)
                                except duckdb.ConstraintException:
                                    pass
                        prep_df["Категория в БД"] = prep_df["В файле"]
                        prep_df["Сходство"] = 1.00
                    else:
                        preds = suggest_categories_semantic(con, texts_for_ml, prep_df["Тип"].tolist())
                        prep_df["Категория в БД"] = [label.lstrip("? ") for _, label, _ in preds]
                        prep_df["Сходство"] = [score for _, _, score in preds]

                    st.session_state["import_preview_df"] = prep_df

        if "import_preview_df" in st.session_state:
            preview_df = st.session_state["import_preview_df"]

            with st.expander("[=] Сводка сопоставления: Категория в файле -> Категория в БД", expanded=True):
                mapping_summary = (
                    preview_df.groupby(["В файле", "Тип", "Категория в БД"], as_index=False)
                    .agg(Операций=("Сумма", "count"), Сумма=("Сумма", "sum"))
                    .sort_values("Операций", ascending=False)
                )
                render_ledger_table(mapping_summary, max_rows=100)

                st.caption("Не нашли нужную категорию в базе? Создайте её здесь и назначьте ниже:")
                qc1, qc2, qc3, qc4 = st.columns([2, 1.2, 1.3, 1])
                new_cat_name = qc1.text_input(
                    "Название новой категории",
                    key="imp_new_cat",
                    label_visibility="collapsed",
                    placeholder="Новая категория (напр. Одежда)",
                )
                new_cat_type = qc2.selectbox(
                    "Тип",
                    options=["expense", "income"],
                    format_func=lambda x: "Расход" if x == "expense" else "Доход",
                    key="imp_new_type",
                    label_visibility="collapsed",
                )
                new_cat_ess = qc3.checkbox("Обязательная", key="imp_new_ess")
                if qc4.button("[+] Создать"):
                    if new_cat_name.strip():
                        try:
                            queries.add_category(con, new_cat_name, new_cat_type, new_cat_ess)
                            st.session_state["last_receipt"] = {
                                "title": "КАТЕГОРИЯ ДОБАВЛЕНА",
                                "lines": [f"Название: {new_cat_name.strip()}"],
                                "status": "OK",
                            }
                            st.rerun()
                        except duckdb.ConstraintException:
                            render_receipt_stub(
                                title="ДУБЛИКАТ КАТЕГОРИИ",
                                lines=[f"Категория «{new_cat_name.strip()}» уже есть."],
                                status="WARN",
                                position="inline",
                            )

            st.markdown("**Детальный реестр перед записью (чёткий расчётный лист):**")
            all_cats_df = queries.get_categories(con)
            cat_name_to_id = dict(zip(all_cats_df["name"], all_cats_df["id"]))

            with st.expander("[~] Поправить категорию для отдельных строк или целой группы", expanded=False):
                ec1, ec2, ec3 = st.columns([1.5, 1.5, 1])
                row_options = [
                    f"#{i + 1} | {r['Дата']} | {r['Сумма']} | {r['Описание'][:28]}"
                    for i, r in preview_df.iterrows()
                ]
                sel_row_label = ec1.selectbox("Выберите строку реестра", options=row_options, key="edit_row_sel")
                new_row_cat = ec2.selectbox(
                    "Назначить категорию в БД", options=list(cat_name_to_id.keys()), key="edit_cat_sel"
                )
                if ec3.button("[+] Применить к строке"):
                    row_idx = row_options.index(sel_row_label)
                    preview_df.at[row_idx, "Категория в БД"] = new_row_cat
                    st.session_state["import_preview_df"] = preview_df
                    st.rerun()

            display_df = preview_df.copy()
            display_df.insert(0, "№", range(1, len(display_df) + 1))
            render_ledger_table(display_df, max_rows=200)
            edited_df = preview_df

            if st.button("[+] Записать в базу данных", type="primary"):
                with st.spinner("Векторизация и сохранение с дедупликацией..."):
                    acc_id = acc_map[target_acc]
                    notes_list = edited_df["Описание"].fillna("").tolist()
                    vecs = embed_texts(notes_list, is_query=False)

                    batch = []
                    seen_counts: dict[str, int] = {}
                    for idx, row in edited_df.iterrows():
                        cat_id = cat_name_to_id.get(row["Категория в БД"])
                        if not cat_id:
                            continue
                        dt_str, amt, nt = str(row["Дата"]), float(row["Сумма"]), str(row["Описание"])
                        base_key = f"{acc_id}|{dt_str}|{amt:.2f}|{nt.lower().strip()}"
                        occ = seen_counts.get(base_key, 0) + 1
                        seen_counts[base_key] = occ

                        h = compute_tx_hash(acc_id, dt_str, amt, f"{nt}#{occ}")
                        batch.append((row["Дата"], acc_id, cat_id, amt, nt, h, vecs[idx]))

                    inserted, skipped = queries.bulk_insert_transactions(con, batch)
                    del st.session_state["import_preview_df"]
                    st.session_state["last_receipt"] = {
                        "title": "ВЫПИСКА ЗАГРУЖЕНА В РЕЕСТР",
                        "lines": [
                            f"Файл: {uploaded.name}",
                            f"Счёт: {target_acc}",
                            f"Записано операций: {inserted}",
                            f"Отсечено дубликатов: {skipped}",
                        ],
                        "status": "OK",
                    }
                    st.rerun()

    st.divider()
    st.subheader("[?] СЕМАНТИЧЕСКИЙ ПОИСК ПО ИСТОРИИ (ONNX + DUCKDB)")
    q_text = st.text_input(
        "Опишите операцию своими словами",
        placeholder="Например: подарки, аптека и лекарства, обед в городе...",
    )
    if q_text.strip():
        with st.spinner("Поиск по векторам в DuckDB..."):
            res_df = semantic_search_transactions(con, q_text.strip(), top_k=15)
        if res_df.empty:
            render_receipt_stub(
                title="ИНДЕКС ПОИСКА ПУСТ",
                lines=["Векторных записей пока нет.", "Импортируйте выписку для заполнения."],
                status="INFO",
                position="inline",
            )
        else:
            render_ledger_table(res_df, max_rows=15)
