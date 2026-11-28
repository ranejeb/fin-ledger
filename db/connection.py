from pathlib import Path
import duckdb
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "finance.duckdb"
SCHEMA_PATH = BASE_DIR / "db" / "schema.sql"
VEC_TYPE = "FLOAT" + chr(91) + "384" + chr(93)


@st.cache_resource
def get_connection() -> duckdb.DuckDBPyConnection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8").replace("__VEC_TYPE__", VEC_TYPE)
    con.execute(schema_sql)
    return con
