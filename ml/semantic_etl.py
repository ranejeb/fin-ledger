import hashlib
import re
import duckdb
import numpy as np
import pandas as pd
import streamlit as st
from fastembed import TextEmbedding


@st.cache_resource
def get_embedder() -> TextEmbedding:
    """Квантованная мультиязычная ONNX-модель на CPU (384 dims)."""
    supported = {m["model"] for m in TextEmbedding.list_supported_models()}
    for candidate in (
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        "intfloat/multilingual-e5-small",
        "BAAI/bge-small-en-v1.5",
    ):
        if candidate in supported:
            return TextEmbedding(model_name=candidate)
    return TextEmbedding()


def clean_bank_description(raw: str) -> str:
    """Очищает банковскую строку от номеров карт, кодов авторизации и мусора."""
    text = str(raw)
    text = re.sub(r"(?i)(card|карта|auth|код|op\.|опер\.|rrn)\s*[:#*№]?\s*[\d*]+", " ", text)
    text = re.sub(r"\b\d{4,}\b", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def compute_tx_hash(account_id: int, tx_date: str, amount: float, note: str) -> str:
    """Детерминированный SHA-256 хеш операции для защиты от дублей при повторном импорте."""
    payload = f"{account_id}|{tx_date}|{amount:.2f}|{note.lower().strip()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def embed_texts(texts: list[str], is_query: bool = False) -> list[list[float]]:
    if not texts:
        return []
    embedder = get_embedder()
    prefix = "query: " if is_query else "passage: "
    prefixed = [f"{prefix}{t}" for t in texts]
    return [vec.tolist() for vec in embedder.embed(prefixed)]


def suggest_categories_semantic(
    con: duckdb.DuckDBPyConnection,
    descriptions: list[str],
    tx_types: list[str],
    threshold: float = 0.05,
) -> list[tuple[int | None, str, float]]:
    """Подбирает категорию по центрированному косинусному сходству (убирает перекос в одну категорию)."""
    cats_df = con.execute("SELECT id, name, type FROM categories").df()
    if cats_df.empty or not descriptions:
        return [(None, "Не определено", 0.0) for _ in descriptions]

    # Векторизуем чистые названия категорий и описания (без служебных префиксов)
    cat_names = [str(name) for name in cats_df["name"]]
    cat_vecs = np.array(embed_texts(cat_names), dtype=np.float32)
    query_vecs = np.array(embed_texts(descriptions), dtype=np.float32)

    cat_norms = cat_vecs / np.linalg.norm(cat_vecs, axis=1, keepdims=True)
    query_norms = query_vecs / np.linalg.norm(query_vecs, axis=1, keepdims=True)
    raw_sim = query_norms @ cat_norms.T

    # Центрируем по категориям (если строк >= 2), чтобы убрать «притяжение» к одной категории-хабу
    if len(descriptions) >= 2:
        centered_sim = raw_sim - np.mean(raw_sim, axis=0, keepdims=True)
    else:
        centered_sim = raw_sim

    results = []
    for idx, t_type in enumerate(tx_types):
        mask = (cats_df["type"] == t_type).to_numpy()
        if not np.any(mask):
            results.append((None, "Нет категории", 0.0))
            continue

        scores = np.where(mask, centered_sim[idx], -999.0)
        best_pos = int(np.argmax(scores))
        raw_score = float(raw_sim[idx, best_pos])
        best_id = int(cats_df.iloc[best_pos]["id"])
        best_name = str(cats_df.iloc[best_pos]["name"])

        label = best_name if float(scores[best_pos]) >= threshold else f"? {best_name}"
        results.append((best_id, label, round(raw_score, 2)))

    return results


VEC_TYPE = "FLOAT" + chr(91) + "384" + chr(93)


def semantic_search_transactions(
    con: duckdb.DuckDBPyConnection, query: str, top_k: int = 10
) -> pd.DataFrame:
    """Ищет похожие транзакции в DuckDB через встроенный array_cosine_similarity."""
    vecs = embed_texts([query], is_query=True)
    q_vec = next(iter(vecs), None)
    if not q_vec:
        return pd.DataFrame()

    return con.execute(
        f"""
        SELECT
            t.tx_date AS "Дата",
            CASE c.type WHEN 'expense' THEN 'Расход' ELSE 'Доход' END AS "Тип",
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

