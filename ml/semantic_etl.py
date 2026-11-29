import hashlib
import re
import duckdb
import numpy as np
import pandas as pd
import streamlit as st
from sklearn.feature_extraction.text import HashingVectorizer

MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMBED_DIM = 384
VEC_TYPE = "FLOAT" + chr(91) + "384" + chr(93)


@st.cache_resource(show_spinner="Загрузка квантованной ONNX-модели (выполняется 1 раз)...")
def _get_onnx_model():
    try:
        from fastembed import TextEmbedding

        return TextEmbedding(model_name=MODEL_NAME)
    except Exception:
        return None


def _fallback_embed(texts: list[str]) -> list[list[float]]:
    """Лёгкий офлайн-фолбэк на базе HashingVectorizer (384 признака, L2-норма) без интернета."""
    vec = HashingVectorizer(n_features=EMBED_DIM, analyzer="char_wb", ngram_range=(2, 4), norm="l2")
    mat = vec.transform([t if t.strip() else "пусто" for t in texts]).toarray().astype(np.float32)
    return [row.tolist() for row in mat]


def embed_texts(texts: list[str], is_query: bool = False) -> list[list[float]]:
    """Генерирует L2-нормированные 384-мерные векторы через ONNX (или офлайн-фолбэк)."""
    if not texts:
        return []
    model = _get_onnx_model()
    if model is None:
        return _fallback_embed(texts)

    prefix = "query: " if is_query else "passage: "
    prepared = [f"{prefix}{t}" if t.strip() else f"{prefix}пусто" for t in texts]
    vectors = list(model.embed(prepared))
    return [v.astype(np.float32).tolist() for v in vectors]


def clean_bank_description(raw_text: str) -> str:
    """Очищает банковскую строку от номеров карт, кодов терминалов и дат."""
    if not raw_text or pd.isna(raw_text):
        return ""
    text = str(raw_text)
    text = re.sub(r"\*+\d{4}", " ", text)
    text = re.sub(r"\b\d{2}\.\d{2}\.\d{2,4}\b", " ", text)
    text = re.sub(r"\b(?:POS|CARD|AUTH|RRN|ID)\s*[:#]?\s*\w+", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"[^\w\sа-яА-ЯёЁ-]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def compute_tx_hash(account_id: int, tx_date: str, amount: float, note: str) -> str:
    """Детерминированный SHA-256 отпечаток операции для дедупликации при импорте."""
    payload = f"{account_id}|{tx_date}|{amount:.2f}|{note.lower().strip()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def suggest_categories_semantic(
    con: duckdb.DuckDBPyConnection,
    descriptions: list[str],
    tx_types: list[str],
    threshold: float = 0.42,
) -> list[tuple[int | None, str, float]]:
    """Подбирает категорию из БД по косинусному сходству с названием и описанием."""
    cats_df = con.execute("SELECT id, name, type FROM categories").df()
    if cats_df.empty or not descriptions:
        return [(None, "Не определено", 0.0) for _ in descriptions]

    cat_names = cats_df["name"].tolist()
    cat_vecs = np.array(embed_texts(cat_names, is_query=False), dtype=np.float32)
    desc_vecs = np.array(embed_texts(descriptions, is_query=True), dtype=np.float32)

    results = []
    for i, t_type in enumerate(tx_types):
        mask = (cats_df["type"] == t_type).to_numpy()
        if not mask.any():
            results.append((None, "Не определено", 0.0))
            continue

        valid_indices = np.where(mask)[0]
        sims = desc_vecs[i] @ cat_vecs[valid_indices].T
        best_local = int(np.argmax(sims))
        best_score = float(sims[best_local])
        best_row = cats_df.iloc[valid_indices[best_local]]

        label = best_row["name"] if best_score >= threshold else f"? {best_row['name']}"
        results.append((int(best_row["id"]), label, round(best_score, 3)))
    return results


def semantic_search_transactions(
    con: duckdb.DuckDBPyConnection,
    query_text: str,
    top_k: int = 15,
) -> pd.DataFrame:
    """Семантический поиск по транзакциям через встроенный array_cosine_similarity в DuckDB."""
    q_vec = embed_texts([query_text], is_query=True)[0]
    return con.execute(
        f"""
        SELECT
            t.tx_date AS "Дата",
            c.name AS "Категория",
            t.amount AS "Сумма",
            t.note AS "Описание",
            ROUND(array_cosine_similarity(t.note_embedding, ?::{VEC_TYPE}), 3) AS "Сходство"
        FROM transactions t
        JOIN categories c ON t.category_id = c.id
        WHERE t.note_embedding IS NOT NULL
        ORDER BY "Сходство" DESC
        LIMIT ?
        """,
        [q_vec, top_k],
    ).df()
