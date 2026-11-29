from datetime import datetime
import html
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

PALETTE = {
    "paper": "#F7F4EB",
    "paper_dark": "#EDE8D9",
    "ink": "#1F1E1B",
    "ink_muted": "#6E6A5F",
    "grid": "#DCD5C5",
    "red": "#B83A2D",       # Расходы / акцент красной ленты
    "green": "#2E6F40",     # Доходы / позитив
    "blue": "#2B4C7E",      # Базовый тренд / сбережения
    "amber": "#C2842D",     # Необязательные траты / предупреждение
}


def inject_typewriter_css() -> None:
    """Единый стиль печатной машинки: штампы, инпуты-бланки, переключатели и анимации."""
    st.markdown(
        """
         <style>
        @keyframes blink-caret {
            0%, 100% { opacity: 1; }
            50% { opacity: 0; }
        }

        /* 1. Стандартные уведомления -> Бухгалтерские штампы */
        [data-testid="stAlert"],
        [data-testid="stAlert"] > div,
        div[role="alert"] {
            background-color: #EDE8D9 !important;
            color: #1F1E1B !important;
            border: 1px solid #1F1E1B !important;
            border-left: 5px solid #B83A2D !important;
            border-radius: 2px !important;
            box-shadow: 2px 2px 0px #1F1E1B !important;
            font-family: 'Courier New', monospace !important;
        }
        [data-testid="stAlert"] p, div[role="alert"] p {
            color: #1F1E1B !important;
        }
        [data-testid="stAlert"] svg, div[role="alert"] svg {
            fill: #B83A2D !important;
            color: #B83A2D !important;
        }

        /* 2. Сайдбар: крупный шрифт и механические чекбоксы-переключатели */
        [data-testid="stSidebar"] {
            font-size: 15px !important;
        }
        [data-testid="stSidebar"] p, [data-testid="stSidebar"] span, [data-testid="stSidebar"] label {
            font-size: 15px !important;
            line-height: 1.45 !important;
        }
        [data-testid="stSidebar"] [role="radiogroup"] {
            gap: 8px !important;
        }
        [data-testid="stSidebar"] [role="radiogroup"] label {
            background-color: #F7F4EB !important;
            border: 1px solid #1F1E1B !important;
            box-shadow: 2px 2px 0px #1F1E1B !important;
            padding: 8px 12px !important;
            border-radius: 2px !important;
            cursor: pointer !important;
            transition: transform 0.12s ease, box-shadow 0.12s ease, background-color 0.12s ease !important;
        }
        [data-testid="stSidebar"] [role="radiogroup"] label:hover {
            transform: translate(2px, 2px) !important;
            box-shadow: 0px 0px 0px #1F1E1B !important;
            border-color: #B83A2D !important;
        }
        [data-testid="stSidebar"] [role="radiogroup"] label:hover p::after {
            content: " _";
            color: #B83A2D;
            font-weight: bold;
            animation: blink-caret 0.7s step-end infinite;
        }
        [data-testid="stSidebar"] [role="radiogroup"] label > div:first-child {
            border-radius: 0px !important;
            border: 1.5px solid #1F1E1B !important;
        }

        /* 3. Карточки метрик */
        [data-testid="stMetric"], [data-testid="metric-container"] {
            background-color: #EDE8D9 !important;
            border: 1px solid #1F1E1B !important;
            box-shadow: 3px 3px 0px #1F1E1B !important;
            padding: 12px 16px !important;
            border-radius: 2px !important;
            transition: transform 0.12s ease, box-shadow 0.12s ease, border-color 0.12s ease !important;
        }
        [data-testid="stMetric"]:hover, [data-testid="metric-container"]:hover {
            transform: translate(2px, 2px) !important;
            box-shadow: 1px 1px 0px #B83A2D !important;
            border-color: #B83A2D !important;
        }
        [data-testid="stMetricValue"] {
            font-size: 24px !important;
        }

        /* 4. Кнопки */
        [data-testid="stButton"] button, [data-testid="stFormSubmitButton"] button {
            background-color: #EDE8D9 !important;
            color: #1F1E1B !important;
            border: 1px solid #1F1E1B !important;
            box-shadow: 3px 3px 0px #1F1E1B !important;
            border-radius: 2px !important;
            transition: transform 0.1s ease, box-shadow 0.1s ease, color 0.1s ease !important;
        }
        [data-testid="stButton"] button:hover, [data-testid="stFormSubmitButton"] button:hover {
            transform: translate(2px, 2px) !important;
            box-shadow: 0px 0px 0px #1F1E1B !important;
            border-color: #B83A2D !important;
            color: #B83A2D !important;
        }
        [data-testid="stButton"] button:hover p::after,
        [data-testid="stFormSubmitButton"] button:hover p::after {
            content: " _";
            animation: blink-caret 0.7s step-end infinite;
            font-weight: bold;
        }

        /* 5. Разделители */
        [data-testid="stDataEditor"] {
            border: 1px solid #1F1E1B !important;
        }
        hr {
            border-top: 1px dashed #6E6A5F !important;
        }

        /* 6. Поля ввода, числа, даты и выпадающие списки -> Бланковые графы с перфорацией */
        [data-testid="stAppViewContainer"] [data-testid="stTextInputRootElement"],
        [data-testid="stAppViewContainer"] [data-testid="stNumberInputContainer"],
        [data-testid="stAppViewContainer"] [data-testid="stSelectbox"] > div > div,
        [data-testid="stAppViewContainer"] [data-testid="stMultiSelect"] > div > div,
        [data-testid="stAppViewContainer"] [data-testid="stDateInput"] > div > div,
        [data-testid="stAppViewContainer"] [data-testid="stFileUploaderDropzone"] {
            background-color: #FAF8F2 !important;
            border: 1.5px solid #1F1E1B !important;
            border-bottom: 3px solid #1F1E1B !important;
            border-radius: 0px !important;
            outline: 1px dashed #6E6A5F !important;
            outline-offset: -4px !important;
            box-shadow: 3px 3px 0px #1F1E1B !important;
            font-family: 'Courier New', monospace !important;
            color: #1F1E1B !important;
        }

        [data-testid="stTextInputRootElement"] div,
        [data-testid="stNumberInputContainer"] div,
        [data-testid="stSelectbox"] [data-baseweb="select"] > div,
        [data-testid="stDateInput"] [data-baseweb="input"] > div {
            background-color: transparent !important;
            border: none !important;
            box-shadow: none !important;
        }

        [data-testid="stNumberInputContainer"] button {
            background-color: #EDE8D9 !important;
            border-left: 1px solid #1F1E1B !important;
            border-radius: 0px !important;
            color: #1F1E1B !important;
        }
        [data-testid="stNumberInputContainer"] button:hover {
            background-color: #B83A2D !important;
            color: #FAF8F2 !important;
        }

        [data-testid="stAppViewContainer"] [data-testid="stTextInputRootElement"]:focus-within,
        [data-testid="stAppViewContainer"] [data-testid="stNumberInputContainer"]:focus-within,
        [data-testid="stAppViewContainer"] [data-testid="stSelectbox"] > div > div:focus-within,
        [data-testid="stAppViewContainer"] [data-testid="stDateInput"] > div > div:focus-within {
            border-color: #B83A2D !important;
            outline-color: #B83A2D !important;
            box-shadow: 3px 3px 0px #B83A2D !important;
        }

        [data-testid="stAppViewContainer"] input,
        [data-testid="stAppViewContainer"] [data-baseweb="select"] span,
        ul[role="listbox"] li {
            font-family: 'Courier New', monospace !important;
            color: #1F1E1B !important;
            font-weight: 600 !important;
        }

        /* Раскрывающийся поповер (выпадающее меню и календарь) */
        [data-baseweb="popover"],
        [data-baseweb="popover"] > div,
        [data-baseweb="menu"],
        ul[role="listbox"] {
            background-color: #FAF8F2 !important;
            border: 1.5px solid #1F1E1B !important;
            border-radius: 0px !important;
            box-shadow: 4px 4px 0px #1F1E1B !important;
            font-family: 'Courier New', monospace !important;
        }
        [data-baseweb="menu"] li,
        ul[role="listbox"] li,
        [role="option"] {
            background-color: #FAF8F2 !important;
            color: #1F1E1B !important;
            font-family: 'Courier New', monospace !important;
            border-bottom: 1px dashed #D6CFC0 !important;
        }
        [data-baseweb="menu"] li:hover,
        ul[role="listbox"] li:hover,
        [role="option"]:hover,
        [aria-selected="true"] {
            background-color: #EDE8D9 !important;
            color: #B83A2D !important;
            font-weight: bold !important;
        }

        /* 7. Вкладки (st.tabs) -> Физически вырезанные зубчатые корешки через clip-path */
        [data-baseweb="tab-list"] {
            gap: 8px !important;
            border-bottom: 1.5px solid #1F1E1B !important;
            padding-top: 8px !important;
            margin-bottom: 14px !important;
            background: transparent !important;
        }
        [data-baseweb="tab-highlight"],
        [data-baseweb="tab-border"] {
            display: none !important;
        }
        button[role="tab"] {
            background-color: #EDE8D9 !important;
            border: 1px solid #1F1E1B !important;
            border-top: 3px solid #1F1E1B !important;
            border-bottom: none !important;
            border-radius: 0px !important;
            padding: 12px 16px 8px 16px !important;
            margin-bottom: -1px !important;
            /* Вырезаем физические зубцы оторванного края сверху */
            clip-path: polygon(
                0% 6px, 5% 0%, 10% 6px, 15% 0%, 20% 6px, 25% 0%, 30% 6px, 35% 0%, 40% 6px, 45% 0%, 50% 6px,
                55% 0%, 60% 6px, 65% 0%, 70% 6px, 75% 0%, 80% 6px, 85% 0%, 90% 6px, 95% 0%, 100% 6px,
                100% 100%, 0% 100%
            ) !important;
            transition: transform 0.14s ease, background-color 0.14s ease !important;
        }
        button[role="tab"] > div {
            background: transparent !important;
        }
        button[role="tab"] p {
            font-family: 'Courier New', monospace !important;
            font-size: 14px !important;
            font-weight: bold !important;
            color: #4A473E !important;
            margin: 0 !important;
        }
        button[role="tab"]:hover {
            transform: translateY(-3px) !important;
            background-color: #FAF8F2 !important;
            border-top-color: #B83A2D !important;
        }
        button[role="tab"]:hover p {
            color: #B83A2D !important;
        }
        /* Активная вкладка: бумага #FAF8F2 с красным зубчатым краем сверху */
        button[role="tab"][aria-selected="true"] {
            background-color: #FAF8F2 !important;
            border-color: #B83A2D !important;
            border-top: 4px solid #B83A2D !important;
            transform: translateY(-3px) !important;
        }
        button[role="tab"][aria-selected="true"] p {
            color: #B83A2D !important;
        }

        </style>
        """,
        unsafe_allow_html=True,
    )


def style_figure(fig: go.Figure, height: int = 360) -> go.Figure:
    """Единый контрастный печатный стиль для всех графиков Plotly (без полупрозрачного текста)."""
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Courier New, monospace", color="#1F1E1B", size=13),
        title_font=dict(family="Courier New, monospace", color="#1F1E1B", size=15),
        margin=dict(l=15, r=20, t=40, b=20),
        xaxis=dict(
            showgrid=False,
            linecolor="#1F1E1B",
            linewidth=1.5,
            tickfont=dict(family="Courier New, monospace", color="#1F1E1B", size=12),
            title_font=dict(family="Courier New, monospace", color="#1F1E1B", size=13),
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor="#D6CFC0",
            gridwidth=1,
            zerolinecolor="#1F1E1B",
            zerolinewidth=1.5,
            tickfont=dict(family="Courier New, monospace", color="#1F1E1B", size=12),
            title_font=dict(family="Courier New, monospace", color="#1F1E1B", size=13),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.03,
            xanchor="left",
            x=0,
            bgcolor="rgba(0,0,0,0)",
            font=dict(family="Courier New, monospace", color="#1F1E1B", size=12),
        ),
    )
    fig.update_traces(textfont=dict(family="Courier New, monospace", color="#1F1E1B", size=12))
    fig.update_annotations(font=dict(family="Courier New, monospace", color="#1F1E1B", size=12))
    return fig


def render_ledger_progress(
    title: str,
    subtitle: str,
    spent_or_current: float,
    limit_or_target: float,
    is_budget: bool = True,
    rollover_delta: float = 0.0,
) -> None:
    """Отрисовывает печатный прогресс-бар с индикацией перерасхода или достижения цели."""
    pct = (spent_or_current / limit_or_target * 100.0) if limit_or_target > 0 else 0.0
    bar_width = min(pct, 100.0)

    if is_budget:
        if pct > 100.0:
            fill_color = "#B83A2D"
            status_badge = f"[!] ПЕРЕРАСХОД: +{spent_or_current - limit_or_target:,.2f}"
        elif pct >= 85.0:
            fill_color = "#C2842D"
            status_badge = f"[~] ВНИМАНИЕ: ОСТАТОК {limit_or_target - spent_or_current:,.2f}"
        else:
            fill_color = "#1F1E1B"
            status_badge = f"[OK] ДОСТУПНО: {limit_or_target - spent_or_current:,.2f}"
    else:
        if pct >= 100.0:
            fill_color = "#2E6F40"
            status_badge = "[OK] ЦЕЛЬ ДОСТИГНУТА"
        else:
            fill_color = "#2B4C7E"
            status_badge = f"ОСТАЛОСЬ НАКОПИТЬ: {max(0.0, limit_or_target - spent_or_current):,.2f}"

    rollover_html = ""
    if is_budget and abs(rollover_delta) >= 0.01:
        sign = "+" if rollover_delta > 0 else ""
        rollover_html = f"<span style='color:#B83A2D; font-weight:bold;'> | Перенос: {sign}{rollover_delta:,.2f}</span>"

    st.markdown(
        f"""
        <div style="border: 1px solid #1F1E1B; background: #EDE8D9; padding: 10px 14px; margin-bottom: 10px; box-shadow: 2px 2px 0px #1F1E1B;">
            <div style="display: flex; justify-content: space-between; font-weight: bold; font-size: 14px; color: #1F1E1B;">
                <span>{title}</span>
                <span>{spent_or_current:,.2f} / {limit_or_target:,.2f} ({pct:.1f}%)</span>
            </div>
            <div style="font-size: 12px; color: #4A473E; margin: 3px 0 6px 0;">
                {subtitle}{rollover_html}
            </div>
            <div style="width: 100%; height: 14px; background: #F7F4EB; border: 1px solid #1F1E1B;">
                <div style="width: {bar_width:.1f}%; height: 100%; background: {fill_color};"></div>
            </div>
            <div style="font-size: 12px; font-weight: bold; color: {fill_color}; margin-top: 5px;">
                {status_badge}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_receipt_stub(
    title: str,
    lines: list[str],
    status: str = "INFO",
    position: str = "toast",
) -> None:
    """Отрисовывает стилизованный отрывной корешок кассового чека с перфорацией."""
    now_str = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    accent = "#2E6F40" if status == "OK" else "#B83A2D"
    safe_title = html.escape(str(title))
    rows_html = "".join(
        f"<div style='display:flex; justify-content:space-between; margin: 3px 0;'><span>{html.escape(str(line))}</span></div>"
        for line in lines
    )

    wrapper_style = (
        "position: fixed; bottom: 24px; right: 28px; z-index: 9999; width: 340px; "
        "animation: receiptSlideUp 0.45s cubic-bezier(0.16, 1, 0.3, 1) forwards;"
        if position == "toast"
        else "width: 100%; max-width: 520px; margin: 12px 0;"
    )

    st.markdown(
        f"""
        <style>
        @keyframes receiptSlideUp {{
            0% {{ transform: translateY(110%); opacity: 0; }}
            100% {{ transform: translateY(0); opacity: 1; }}
        }}
        .receipt-stub {{
            background: #FAF8F2;
            color: #1F1E1B;
            font-family: 'Courier New', monospace;
            padding: 14px 16px;
            border-left: 1px solid #1F1E1B;
            border-right: 1px solid #1F1E1B;
            box-shadow: 4px 4px 0px rgba(31, 30, 27, 0.85);
            position: relative;
        }}
        .receipt-stub::before, .receipt-stub::after {{
            content: "";
            display: block;
            height: 6px;
            width: 100%;
            position: absolute;
            left: 0;
            background-size: 12px 6px;
        }}
        .receipt-stub::before {{
            top: -6px;
            background-image: linear-gradient(135deg, transparent 50%, #1F1E1B 50%),
                              linear-gradient(225deg, transparent 50%, #1F1E1B 50%);
        }}
        .receipt-stub::after {{
            bottom: -6px;
            background-image: linear-gradient(45deg, transparent 50%, #1F1E1B 50%),
                              linear-gradient(315deg, transparent 50%, #1F1E1B 50%);
        }}
        </style>
        <div style="{wrapper_style}">
            <div class="receipt-stub">
                <div style="display:flex; justify-content:space-between; font-size:11px; color:#6E6A5F; border-bottom:1px dashed #6E6A5F; padding-bottom:4px; margin-bottom:6px;">
                    <span>FIN // RECEIPT</span>
                    <span>{now_str}</span>
                </div>
                <div style="font-weight:bold; font-size:14px; color:{accent}; margin-bottom:6px;">
                    *** {safe_title} ***
                </div>
                <div style="font-size:12.5px; line-height:1.4;">
                    {rows_html}
                </div>
                <div style="border-top:1px dashed #6E6A5F; margin-top:8px; padding-top:4px; font-size:11px; text-align:center; color:#6E6A5F;">
                    - - - - ЛИНИЯ ОТРЫВА - - - -
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_ledger_table(df: pd.DataFrame, max_rows: int = 50) -> None:
    """Отрисовывает чёткую печатную таблицу в стиле бухгалтерского расчётника (с защитой XSS)."""
    if df.empty:
        return
    view_df = df.head(max_rows)
    headers_html = "".join(
        f"<th style='border-bottom: 2px solid #1F1E1B; border-right: 1px dashed #6E6A5F; "
        f"padding: 8px 10px; text-align: left; background: #EDE8D9; font-weight: bold;'>{html.escape(str(col))}</th>"
        for col in view_df.columns
    )
    rows_html = ""
    for idx, (_, row) in enumerate(view_df.iterrows()):
        bg = "#FAF8F2" if idx % 2 == 0 else "#F3EFE4"
        cells = "".join(
            f"<td style='border-bottom: 1px dashed #B8B2A4; border-right: 1px dashed #D6CFC0; "
            f"padding: 6px 10px; white-space: nowrap;'>{html.escape(str(val))}</td>"
            for val in row
        )
        rows_html += f"<tr style='background: {bg};'>{cells}</tr>"

    st.markdown(
        f"""
        <div style="overflow-x: auto; border: 1px solid #1F1E1B; box-shadow: 3px 3px 0px #1F1E1B; margin: 8px 0 14px 0;">
            <table style="width: 100%; border-collapse: collapse; font-family: 'Courier New', monospace; font-size: 13px; color: #1F1E1B;">
                <thead><tr>{headers_html}</tr></thead>
                <tbody>{rows_html}</tbody>
            </table>
        </div>
        """,
        unsafe_allow_html=True,
    )
