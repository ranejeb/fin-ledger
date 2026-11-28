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
    """Единый стиль печатной машинки: штампы уведомлений, крупные переключатели и анимации."""
    st.markdown(
        """
        <style>
        @keyframes blink-caret {
            0%, 100% { opacity: 1; }
            50% { opacity: 0; }
        }

        /* 1. Уведомления (st.info, st.warning, st.success, st.error) -> Строгие печатные штампы */
        [data-testid="stAlert"],
        [data-testid="stAlert"] > div,
        div[role="alert"] {
            background-color: #EDE8D9 !important;
            color: #1F1E1B !important;
            border: 1px solid #1F1E1B !important;
            border-left: 5px solid #B83A2D !important;
            border-radius: 2px !important;
            box-shadow: 2px 2px 0px #1F1E1B !important;
            font-family: monospace !important;
        }
        [data-testid="stAlert"] p, div[role="alert"] p {
            color: #1F1E1B !important;
        }
        [data-testid="stAlert"] svg, div[role="alert"] svg {
            fill: #B83A2D !important;
            color: #B83A2D !important;
        }

        /* 2. Сайдбар: крупный читаемый шрифт и печатные чекбоксы-переключатели */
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

        /* 5. Вкладки и разделители */
        button[role="tab"] {
            transition: transform 0.15s ease, color 0.15s ease !important;
        }
        button[role="tab"]:hover {
            transform: translateY(-2px) !important;
            color: #B83A2D !important;
        }
        button[role="tab"]:hover p::after {
            content: " ↵";
            color: #B83A2D;
        }
        [data-testid="stDataFrame"], [data-testid="stDataEditor"] {
            border: 1px solid #1F1E1B !important;
        }
        hr {
            border-top: 1px dashed #6E6A5F !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def style_figure(fig: go.Figure, height: int = 350) -> go.Figure:
    """Применяет единый газетно-машинописный стиль ко всем графикам Plotly."""
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="monospace", color=PALETTE["ink"], size=12),
        margin=dict(l=10, r=15, t=35, b=10),
        xaxis=dict(
            showgrid=False,
            linecolor=PALETTE["ink"],
            linewidth=1,
            tickfont=dict(color=PALETTE["ink"]),
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor=PALETTE["grid"],
            gridwidth=1,
            zerolinecolor=PALETTE["ink"],
            zerolinewidth=1,
            tickfont=dict(color=PALETTE["ink"]),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            bgcolor="rgba(0,0,0,0)",
        ),
    )
    return fig
