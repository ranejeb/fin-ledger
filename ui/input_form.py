import duckdb
import streamlit as st
from db import queries
from ui.import_tab import render_import_tab
from ui.planning_tab import render_budgets_tab, render_goals_tab
from ui.settings_tab import render_settings_tab
from ui.tx_tab import render_tx_tab


def render_input_section(con: duckdb.DuckDBPyConnection) -> None:
    accs_df = queries.get_accounts(con)
    acc_map = dict(zip(accs_df["name"], accs_df["id"]))

    tab_tx, tab_imp, tab_bud, tab_goal, tab_cfg = st.tabs(
        [
            "01 // ОПЕРАЦИИ",
            "02 // ИМПОРТ И ПОИСК",
            "03 // БЮДЖЕТЫ",
            "04 // ЦЕЛИ",
            "05 // СПРАВОЧНИКИ",
        ]
    )

    with tab_tx:
        render_tx_tab(con, acc_map)
    with tab_imp:
        render_import_tab(con, acc_map)
    with tab_bud:
        render_budgets_tab(con)
    with tab_goal:
        render_goals_tab(con)
    with tab_cfg:
        render_settings_tab(con)
