import re
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression


def parse_quick_input(raw_text: str) -> tuple[float | None, str]:
    """Извлекает сумму и описание из строки вида 'кофе с круассаном 12.5'."""
    match = re.search(r"(\d+(?:[.,]\d{1,2})?)", raw_text)
    if not match:
        return None, raw_text.strip()
    amount = float(match.group(1).replace(",", "."))
    note = (raw_text[: match.start()] + raw_text[match.end() :]).strip(" -—")
    return amount, note


def predict_category_id(note: str, history_df: pd.DataFrame) -> int | None:
    """Предсказывает category_id по тексту комментария на основе истории (TF-IDF + LogReg)."""
    clean_df = history_df.dropna(subset=["note", "category_id"]).copy()
    clean_df = clean_df[clean_df["note"].str.strip() != ""]
    if len(clean_df) < 10 or clean_df["category_id"].nunique() < 2 or not note.strip():
        return None

    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
    X = vec.fit_transform(clean_df["note"].str.lower())
    clf = LogisticRegression(max_iter=500)
    clf.fit(X, clean_df["category_id"])
    return int(clf.predict(vec.transform([note.lower()]))[0])
