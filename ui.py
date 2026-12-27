"""Shared look: black, white and amber, Space Grotesk."""
import plotly.graph_objects as go
import streamlit as st

INK, AMBER, GREY, PALE, BAND = "#000000", "#b8740c", "#9a9a9a", "#dcdcdc", "rgba(184,116,12,0.18)"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;700&display=swap');
html, body, .stApp, .stApp p, .stApp li, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp button p {font-family: 'Space Grotesk', system-ui, sans-serif;}
.block-container {padding-top: 3rem; max-width: 1240px;}
h1 {font-weight: 700; letter-spacing: -0.03em;}
.kpi {border-top: 2px solid #000; padding: 12px 0 4px; height: 100%;}
.kpi .label {color: #555; font-size: .9rem;}
.kpi .value {color: #000; font-size: 1.95rem; font-weight: 700; line-height: 1.2; letter-spacing: -.02em;}
.kpi.good .value {color: #a5660a;}
.kpi .note {color: #555; font-size: .86rem; margin-top: 3px;}
.hint {color: #555; font-size: .95rem;}
</style>"""


def setup(title):
    st.set_page_config(page_title=title, layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)


def kpi(col, label, value, note="", good=False):
    col.markdown(f'<div class="kpi{" good" if good else ""}"><div class="label">{label}</div>'
                 f'<div class="value">{value}</div><div class="note">{note}</div></div>', unsafe_allow_html=True)


def nice_layout(fig, title="", height=420, ytitle=""):
    fig.update_layout(title=dict(text=title, x=0, font=dict(size=16)), height=height, template="plotly_white",
                      margin=dict(l=10, r=10, t=70 if title else 20, b=10), hovermode="x unified",
                      legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="right", x=1),
                      yaxis=dict(title=ytitle, tickformat=",.0f"),
                      font=dict(color=INK, family="Space Grotesk, system-ui, sans-serif"))
    fig.update_traces(cliponaxis=False, selector=dict(type="bar"))
    for tr in fig.data:                      # leave room for value labels outside bars
        if tr.type == "bar" and tr.orientation == "h":
            fig.update_xaxes(range=[0, max(tr.x) * 1.18])
        elif tr.type == "bar":
            fig.update_yaxes(range=[min(0, min(tr.y) * 1.25), max(0, max(tr.y)) * 1.18])
    return fig
