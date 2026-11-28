import duckdb
import streamlit as st
from db import queries
from ui.import_tab import render_import_tab
from ui.planning_tab import render_budgets_tab, render_goals_tab
from ui.settings_tab import render_settings_tab
from ui.tx_tab import render_tx_tab


def render_input_section(con: duckdb.DuckDBPyConnection) -> None:
    accounts_df = queries.get_accounts(con)
    acc_map = dict(zip(accounts_df["name"], accounts_df["id"]))

    tab_tx, tab_import, tab_cats, tab_budgets, tab_goals = st.tabs(
        [
            "[+] ОПЕРАЦИЯ",
            "[->] ИМПОРТ И ПОИСК",
            "[=] КАТЕГОРИИ И СЧЕТА",
            "[%] БЮДЖЕТЫ",
            "[^] ЦЕЛИ",
        ]
    )


    with tab_tx:
        render_tx_tab(con, acc_map)
    with tab_import:
        render_import_tab(con, acc_map)
    with tab_cats:
        render_settings_tab(con)
    with tab_budgets:
        render_budgets_tab(con)
    with tab_goals:
        render_goals_tab(con)
