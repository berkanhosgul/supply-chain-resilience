"""Supply Chain Resilience Lab. Run:  streamlit run app.py"""
import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import exposure as E
import suppliers as R
from tables import read_upload
from ui import AMBER, GREY, INK, kpi, nice_layout, setup

HERE = Path(__file__).parent
setup("Supply Chain Resilience Lab")
SOURCE = ("Data: 38 real supply chains, S. P. Willems, Manufacturing & Service Operations Management 10(1), 2008. Company and item names are hidden, "
          "and the author changed each cost, time and demand figure by up to 20% to protect the companies.")


@st.cache_data
def data():
    c, i = E.load()
    return c, i, E.summary()


def money(v):
    return f"${v / 1e6:.1f} m" if v >= 1e6 else (f"${v / 1e3:.0f} k" if v >= 1e3 else f"${v:.0f}")


st.sidebar.title("Supply Chain Resilience Lab")
page = st.sidebar.radio("Page", ["Real supply chains", "All 26 chains", "My supplier list"])

if page == "Real supply chains":
    c, items, _ = data()
    names = {n: f"{E.CONSUMER[n]}" for n in E.CONSUMER if n in c.index}
    names |= {n: f"{c.loc[n, 'industry'].split(',')[0]} (chain {n})" for n in c.index if n not in names}
    order = [15] + [n for n in names if n != 15]
    n = st.sidebar.selectbox("Supply chain", order, format_func=names.get)
    days = st.sidebar.slider("Outage of one item, working days", 5, 60, 20, 5)
    stock = st.sidebar.slider("Stock of that item, working days", 0, 40, 0, 1, help="The data set has no stock levels, so this is your input.")
    hold = st.sidebar.slider("Cost of holding stock, % of value a year", 5, 40, 25) / 100
    d, v = items[items["chain"] == n], c.loc[n, "value_per_day"]
    x = E.outage(d, v, days, stock)
    x["ten days of stock"] = E.buffer_cost(x, 10, hold)
    st.title("Which item can stop the most?")
    st.markdown(f'<span class="hint">{names[n]}: a real supply chain with {len(d)} bought items and {c.loc[n, "products"]} products. '
                "One item goes missing. What can no longer be made?</span>", unsafe_allow_html=True)
    top = x.iloc[0]
    half = x[x["exposure"] >= .5]
    k = st.columns(4)
    kpi(k[0], "The worst single item", f"{top['exposure']:.0%}", f"of product value needs {top['item']}", True)
    kpi(k[1], "Its share of buying cost", f"{top['spend_share']:.0%}" if top["spend_share"] >= .01 else f"{top['spend_share']:.1%}", f"unit cost ${top['unit_cost']:.2f}")
    kpi(k[2], f"{days}-day outage", money(top["value stopped"]), "product value stopped, at cost")
    kpi(k[3], "Ten days of stock of it", money(top["ten days of stock"]), "a year, to hold")
    t1, t2, t3, t4 = st.tabs(["Risk against spend", "Protection plan", "All items", "Method and limits"])
    with t1:
        fig = go.Figure()
        crit = (x["exposure"] >= .5) & (x["spend_share"] < .05) | (x["item"] == top["item"])
        for m, name, col in ((crit, "Needed by most products, or the worst item", AMBER), (~crit, "Other items", GREY)):
            g = x[m]
            fig.add_scatter(x=100 * g["spend_share"].clip(lower=1e-5), y=100 * g["exposure"], mode="markers", name=name, marker=dict(size=11, color=col), customdata=g[["item", "products", "unit_cost"]],
                            hovertemplate="%{customdata[0]}<br>%{x:.2f}% of spend<br>stops %{y:.0f}% of value<br>%{customdata[1]} products, unit cost $%{customdata[2]:.2f}<extra></extra>")
        fig = nice_layout(fig, "Each dot is one bought item. High and left: cheap, but it stops a lot.", 460)
        fig.update_layout(xaxis=dict(title="share of all buying cost (log scale)", type="log", tickvals=[.001, .01, .1, 1, 10, 100], ticktext=["0.001%", "0.01%", "0.1%", "1%", "10%", "100%"]), yaxis=dict(title="share of product value stopped", ticksuffix="%", range=[-4, 106]), hovermode="closest")
        st.plotly_chart(fig, width="stretch")
        st.markdown(f"**{len(half)}** of {len(d)} items can each stop at least half of the product value. Together they are **{half['spend_share'].sum():.0%}** of the buying cost.")
    with t2:
        a, b = E.plan(d, "exposure per money"), E.plan(d, "largest spend first")
        fig = go.Figure()
        for p, name, col in ((a, "Most risk covered for the money", AMBER), (b, "Largest spend first", GREY)):
            fig.add_scatter(x=[0] + list(100 * p["cost share"]), y=[0] + list(100 * p["covered"]), name=name, mode="lines+markers", line=dict(color=col, width=2.6), marker=dict(size=6), text=[""] + list(p["item"]),
                            hovertemplate="%{text}<br>%{x:.0f}% of the cost, %{y:.0f}% covered<extra></extra>")
        fig.add_hline(y=80, line_dash="dot", line_color=GREY)
        fig = nice_layout(fig, "Same extra days of stock, bought in two different orders", 440)
        fig.update_layout(xaxis=dict(title="share of the cost of protecting every item", ticksuffix="%"), yaxis=dict(title="share of the risk covered", ticksuffix="%", range=[0, 104]), hovermode="closest")
        st.plotly_chart(fig, width="stretch")
        st.markdown(f"To cover 80% of the risk, the better order needs **{E.cost_to_cover(d):.0%}** of the full cost. Starting with the largest spend needs **{E.cost_to_cover(d, by='largest spend first'):.0%}**.")
    with t3:
        show = x[["item", "exposure", "products", "unit_cost", "lead_time", "spend_share", "value stopped", "ten days of stock"]].assign(exposure=100 * x["exposure"], spend_share=100 * x["spend_share"])
        st.dataframe(show, hide_index=True, width="stretch", column_config={
            "exposure": st.column_config.ProgressColumn("Product value stopped", min_value=0, max_value=100, format="%.0f%%"), "products": "Products", "item": "Item",
            "unit_cost": st.column_config.NumberColumn("Unit cost", format="$%.2f"), "lead_time": st.column_config.NumberColumn("Lead time, days", format="%.0f"), "spend_share": st.column_config.NumberColumn("Share of buying cost", format="%.1f%%"),
            "value stopped": st.column_config.NumberColumn(f"Stopped in {days} days", format="$%.0f"), "ten days of stock": st.column_config.NumberColumn("Ten days of stock, a year", format="$%.0f")})
        st.download_button("Download (CSV)", show.to_csv(index=False).encode("utf-8-sig"), "items.csv")
    with t4:
        st.markdown(f"""
1. The data gives every stage of the chain, its cost, its demand and its links.
2. The model follows each bought item to all the products that need it. Their daily value, at cost, stops when the item is missing.
3. Protection is extra stock. Its yearly cost is the value of that stock times the holding cost.
4. The unit cost the model calculates for this chain is ${c.loc[n, 'unit_cost']:,.2f}; the published figure is ${c.loc[n, 'unit_cost_published']:,.2f}.

**Limits.** The data shows no second source for any item, no stock levels and no selling prices. So the model assumes one source, your stock input, and values products at cost.
The chains are from before 2008. On this page every item counts as equally likely to fail, because the data has no outage history. The page with all 26 chains tests other assumptions.""")
    st.caption(SOURCE)

elif page == "All 26 chains":
    c, items, s = data()
    st.title("The same pattern in 26 real supply chains")
    st.markdown("From food and detergents to aircraft engines: every chain with at least 10 bought items whose unit cost could be checked against the published figure.")
    k = st.columns(3)
    kpi(k[0], "Cheap but critical items", f"{(s['cheap but critical'] > 0).sum()} of {len(s)} chains", "an item under 5% of spend that stops half the value or more", True)
    kpi(k[1], "Cost to cover 80% of the risk", f"{s['smart order'].median():.0%}", "of protecting everything (median), risk per money first", True)
    kpi(k[2], "Same, largest spend first", f"{s['largest spend first'].median():.0%}", "median")
    r = json.loads((HERE / "results/robustness.json").read_text())["cases"]
    st.markdown("**Does this hold when items fail with different frequency and for different lengths of time?** Share of the risk covered with 25% of the full protection cost, median of the chains. In the last rows failure rates differ a lot between items and nobody knows them in advance.")
    st.dataframe(pd.DataFrame([{"Assumption": k[0].upper() + k[1:], "Largest spend first": 100 * v["largest spend first"]["covered with 25% of the cost"], "Most products first": 100 * v["most products first"]["covered with 25% of the cost"],
                                "Exposure per money": 100 * v["exposure per money"]["covered with 25% of the cost"], "Best possible": 100 * v["best possible, failure rates known"]["covered with 25% of the cost"]} for k, v in r.items()]),
                 hide_index=True, width="stretch", column_config={k: st.column_config.NumberColumn(format="%.0f%%") for k in ("Largest spend first", "Most products first", "Exposure per money", "Best possible")})
    s = s.sort_values("smart order")
    lab = [E.CONSUMER.get(n) or c.loc[n, "industry"].split(",")[0][:42] + f" ({n})" for n in s.index]
    fig = go.Figure()
    for a, b, l in zip(s["smart order"], s["largest spend first"], lab):
        fig.add_scatter(x=[100 * a, 100 * b], y=[l, l], mode="lines", line=dict(color="#dcdcdc", width=3), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=100 * s["smart order"], y=lab, mode="markers", name="Most risk covered for the money", marker=dict(size=11, color=AMBER))
    fig.add_scatter(x=100 * s["largest spend first"], y=lab, mode="markers", name="Largest spend first", marker=dict(size=11, color=INK))
    fig = nice_layout(fig, "Share of the full cost needed to cover 80% of the risk", 820)
    fig.update_layout(xaxis=dict(ticksuffix="%", range=[0, 103]), yaxis=dict(tickformat=None, title=""), hovermode="closest")
    st.plotly_chart(fig, width="stretch")
    st.caption(SOURCE + " 12 of the 38 chains are left out: 9 have fewer than 10 bought items and 3 did not pass the cost check.")

else:
    st.title("Screen your own suppliers")
    up = st.sidebar.file_uploader("Supplier, material, city; optional spend, lead time and more", type=["csv", "xlsx"])
    st.sidebar.download_button("Supplier template", (HERE / "templates/suppliers.csv").read_bytes(), "suppliers.csv")
    rev = st.sidebar.number_input("Weekly revenue that depends on them, TL million", 1.0, 100000.0, 200.0)
    ttr = st.sidebar.slider("Outage length, weeks", 2, 16, 8)
    M = R.AHP_MATRIX.copy()
    with st.sidebar.expander("Risk weights (pairwise judgements)"):
        st.caption("How much more important is the first criterion than the second?")
        steps = [1 / 5, 1 / 4, 1 / 3, 1 / 2, 1, 2, 3, 4, 5]
        lab = {q: (f"1/{round(1 / q)}" if q < 1 else str(int(q))) for q in steps}
        for i in range(5):
            for j in range(i + 1, 5):
                q = st.select_slider(f"{R.CRITERIA[i].capitalize()} against {R.CRITERIA[j]}", steps, value=min(steps, key=lambda s_: abs(s_ - M[i, j])), format_func=lab.get)
                M[i, j], M[j, i] = q, 1 / q
    a, b = st.tabs(["Suppliers", "Transport lanes and CO₂"])
    with a:
        if up is None:
            st.info("Upload a supplier list on the left. Supplier, material and city are enough. Your file is used only while this page is open.")
        else:
            try:
                s = R.suppliers_from_table(read_upload(up))
                w, cr = R.ahp_weights(M)
                risk, stress, mit = R.risk_scores(s, w), R.stress_test(s, rev, (ttr,)), R.mitigations(s, rev, ttr)
                k = st.columns(3)
                loss = f"lost margin TL m (TTR {ttr} wk)"
                kpi(k[0], "Suppliers that can stop sales", f"{(stress[loss] > 0).sum()} of {len(s)}", f"in an outage of {ttr} weeks")
                kpi(k[1], "Highest risk", risk.iloc[0]["supplier"], f"score {risk.iloc[0]['risk_score']:.0f} of 100")
                kpi(k[2], "Best action per lira", mit.iloc[0]["action"] if len(mit) else "None needed", mit.iloc[0]["material"] if len(mit) else "stock outlasts the outage", True)
                (st.caption if cr < .1 else st.warning)(f"Consistency ratio of the weights: {cr:.3f}. " + ("Below 0.10, so the judgements agree." if cr < .1 else "Above 0.10: the judgements contradict each other. Revise them."))
                st.markdown("**Risk score**")
                st.dataframe(risk[["supplier", "material", "city", "risk_score", "risk_band", "single_source", "hazard", "import_share", "financial_score", "lead_time_wk"]], hide_index=True, width="stretch")
                st.markdown("**One supplier stops**")
                st.dataframe(stress, hide_index=True, width="stretch")
                st.markdown("**A whole earthquake region stops**")
                st.dataframe(R.region_table(s, rev, ttr), hide_index=True, width="stretch")
                st.markdown("**Actions, best value first**")
                st.dataframe(mit, hide_index=True, width="stretch")
            except Exception as e:
                st.error(f"This file could not be used: {e}")
        st.caption("The 1 to 5 earthquake scale and the cost rates are rough guides. For real work, use the official AFAD hazard map and your own costs.")
    with b:
        lu = st.file_uploader("Origin, destination, tonnes; optional km and mode", type=["csv", "xlsx"])
        st.download_button("Lane template", (HERE / "templates/lanes.csv").read_bytes(), "lanes.csv")
        if lu is not None:
            try:
                st.dataframe(R.lanes_carbon(read_upload(lu)), hide_index=True, width="stretch")
            except Exception as e:
                st.error(f"This file could not be used: {e}")
        st.caption("Emission factors: GLEC Framework defaults for road and rail. The sea factor is an estimate.")
