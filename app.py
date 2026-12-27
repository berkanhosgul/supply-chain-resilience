"""Supply Chain Resilience Lab. Run:  streamlit run app.py"""
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import resilience as R
from network import FACTORY, distribution_options, make_network
from tables import read_upload
from ui import AMBER, GREY, INK, PALE, kpi, nice_layout, setup

HERE = Path(__file__).parent
setup("Supply Chain Resilience Lab")


@st.cache_data(show_spinner=False)
def network(seed):
    net = make_network(seed=seed)
    return net, distribution_options(net)[1]["A. 2 DCs (today)"]


@st.cache_data(show_spinner="Running the stress tests…", max_entries=30)
def study(net_seed, sup_seed, ttr, dc, rail, matrix, own=None, revenue=None):
    net, plan = network(net_seed)
    sup = None
    if own is not None:
        sup = R.suppliers_from_table(own)
        net = {**net, "weekly_revenue_tl_m": revenue}
    return R.run_all(net=net, plan=plan, seed=sup_seed, suppliers=sup, ttr=ttr, dc_cover_wk=dc, rail_share=rail, ahp_matrix=np.array(matrix))


st.sidebar.title("Supply Chain Resilience Lab")
page = st.sidebar.radio("Page", ["Stress test", "Evidence"])
if page == "Evidence":
    t = pd.read_csv(HERE / "evidence/robustness.csv")
    st.title("Does it hold up?")
    st.markdown("The same study on 40 different synthetic networks and supplier bases.")
    c = st.columns(4)
    q = lambda k: (t[k].median(), t[k].quantile(.1), t[k].quantile(.9))
    m, lo, hi = q("factory_4wk_tl_m"); kpi(c[0], "Factory stop, 4 weeks", f"TL {m:.0f} m", f"lost margin; 8 of 10 between {lo:.0f} and {hi:.0f}")
    m, lo, hi = q("both"); kpi(c[1], "CO₂ with rail and fuller trucks", f"{m:.0f}%", f"8 of 10 between {lo:.1f}% and {hi:.1f}%", True)
    m, lo, hi = q("suppliers_with_loss"); kpi(c[2], "Suppliers whose 8-week stop costs margin", f"{m:.0f}", f"of {t['suppliers'].median():.0f} suppliers (medians)")
    kpi(c[3], "Extra buffer stock is the best action", f"{(t['best_action'] == 'Buffer stock +4 weeks').sum()} of {len(t)}", "networks, by margin protected per lira")
    fig = go.Figure()
    for k, n, col in (("trucks", "Fuller trucks", GREY), ("rail", "Rail to Ankara", INK), ("both", "Both", AMBER)):
        fig.add_box(y=t[k], name=n, marker_color=col, boxpoints="all", jitter=.4, pointpos=0, line_width=1.5)
    fig = nice_layout(fig, "Change in CO₂ per tonne delivered, one dot per network", 380)
    fig.update_layout(yaxis=dict(ticksuffix="%", title=""), showlegend=False, hovermode="closest")
    st.plotly_chart(fig, width="stretch")
    st.caption("This shows the conclusions do not depend on one random draw. It does not validate them on a real company: supplier, cost and hazard data are synthetic.")
    st.stop()

src = st.sidebar.radio("Suppliers", ["Synthetic supplier base", "Upload my supplier list"])
ttr = st.sidebar.slider("Outage length, weeks", 2, 16, 8)
dc = st.sidebar.slider("Finished goods in distribution centres, weeks", 0.5, 6.0, 1.5, 0.5)
rail = st.sidebar.slider("Share of factory to Ankara volume on rail", 0, 100, 80, 10) / 100
own, revenue, sup_seed = None, None, 3
if src == "Synthetic supplier base":
    sup_seed = int(st.sidebar.number_input("Supplier base number", 1, 999, 3))
else:
    up = st.sidebar.file_uploader("Supplier, material, city; optional spend, lead time and more", type=["csv", "xlsx"])
    revenue = st.sidebar.number_input("Weekly revenue that depends on them, TL million", 1.0, 100000.0, 200.0)
    st.sidebar.download_button("Supplier template", (HERE / "templates/suppliers.csv").read_bytes(), "suppliers.csv")
    if up is None:
        st.title("Supply Chain Resilience Lab")
        st.info("Upload a supplier list on the left. Supplier, material and city are enough to start.")
        st.stop()
    own = read_upload(up)
M = R.AHP_MATRIX.copy()
with st.sidebar.expander("Risk weights (pairwise judgements)"):
    st.caption("How much more important is the first criterion than the second?")
    steps = [1 / 5, 1 / 4, 1 / 3, 1 / 2, 1, 2, 3, 4, 5]
    lab = {v: (f"1/{round(1 / v)}" if v < 1 else str(int(v))) for v in steps}
    for i in range(5):
        for j in range(i + 1, 5):
            v = st.select_slider(f"{R.CRITERIA[i].capitalize()} against {R.CRITERIA[j]}", steps, value=min(steps, key=lambda s: abs(s - M[i, j])), format_func=lab.get)
            M[i, j], M[j, i] = v, 1 / v
try:
    r = study(7, sup_seed, ttr, dc, rail, tuple(map(tuple, M)), own, revenue)
except Exception as e:
    st.error(f"This file could not be used: {e}")
    st.stop()

# --------------------------------------------------------------------------- results
risk, stress, reg, fac, mit, ct = (r[k] for k in ("risk", "stress", "regions", "factory", "mitigations", "carbon"))
loss = f"lost margin TL m (TTR {ttr} wk)"
st.title("Supply Chain Resilience Lab")
st.markdown('<span class="hint">What happens when a supplier, a region or the factory stops, and what does greener transport change? '
            + ("Synthetic data: 15 materials, a factory in Kocaeli, 2 distribution centres, 15 cities." if own is None else "Your supplier list, with a synthetic network behind it.")
            + "</span>", unsafe_allow_html=True)
c = st.columns(4)
hurts = stress[stress[loss] > 0]
kpi(c[0], "Suppliers that can stop sales", f"{len(hurts)} of {len(stress)}", f"when one supplier is out for {ttr} weeks")
top = reg.iloc[0]
kpi(c[1], "Worst earthquake region", top["earthquake region"].split(" (")[0], f"TL {top['lost margin TL m']:.0f} m lost margin" + (", factory included" if top["factory hit"] else ""))
if len(mit):
    b = mit.iloc[0]
    kpi(c[2], "Best action per lira", b["action"], f"{b['material']}, {b['city']}: TL {b['annual cost TL m']:.2f} m a year protects TL {b['lost margin avoided TL m (one event)']:.0f} m", True)
else:
    kpi(c[2], "Best action per lira", "None needed", "stock outlasts the outage")
kpi(c[3], "CO₂ per tonne, rail and fuller trucks", f"{ct.iloc[3]['change vs today %']:.0f}%", f"{ct.iloc[0]['kg CO2e per tonne delivered']:.0f} to {ct.iloc[3]['kg CO2e per tonne delivered']:.0f} kg", True)

tabs = st.tabs(["Stress test", "Supplier risk", "Actions", "Carbon", "Method and assumptions"])
with tabs[0]:
    x = stress.assign(tts=stress["TTS_weeks"].clip(upper=30))
    top3 = x[loss].nlargest(3).min()
    fig = go.Figure()
    for single, name, col in ((True, "Only supplier of the material", AMBER), (False, "One of several", INK)):
        g = x[x["single_source"] == single]
        lab_ = [m if v > 0 and v >= top3 else "" for m, v in zip(g["material"], g[loss])]
        side = "middle right" if single else "middle left"
        fig.add_scatter(x=g["tts"], y=g[loss], mode="markers+text", text=lab_, textposition=side, name=name, marker=dict(size=12, color=col),
                        customdata=g[["supplier", "material", "city"]], hovertemplate="%{customdata[0]}, %{customdata[1]}, %{customdata[2]}<br>survives %{x:.1f} weeks<br>lost margin TL %{y:.0f} m<extra></extra>")
    fig.add_vline(x=ttr, line_dash="dot", line_color=GREY, annotation_text=f"outage: {ttr} weeks", annotation_position="top")
    fig = nice_layout(fig, "One supplier stops: how long stock lasts, and what it costs", 450)
    fig.update_layout(xaxis=dict(title="weeks the factory keeps running (30 means 30 or more)", range=[0, 31]), yaxis_title="lost gross margin, TL million", hovermode="closest")
    st.plotly_chart(fig, width="stretch")
    a, b = st.columns(2)
    a.markdown(f"**A whole region stops for {ttr} weeks**")
    a.dataframe(reg.drop(columns=["materials short"]), hide_index=True, width="stretch")
    b.markdown(f"**The factory ({FACTORY}) stops**")
    b.dataframe(pd.DataFrame([{"Weeks stopped": int(k.split()[1]), "Lost margin, TL m": v} for k, v in fac.items() if k.startswith("TTR")]), hide_index=True, width="stretch")
with tabs[1]:
    a, b = st.columns([2, 3])
    w = r["weights"].sort_values()
    fig = go.Figure(go.Bar(x=w.values, y=[k.capitalize() for k in w.index], orientation="h", marker_color=AMBER, text=[f"{v:.0%}" for v in w], textposition="outside"))
    fig = nice_layout(fig, "Weight of each criterion (AHP)", 330)
    fig.update_layout(yaxis=dict(tickformat=None), xaxis=dict(visible=False), hovermode="closest")
    a.plotly_chart(fig, width="stretch")
    cr = r["consistency_ratio"]
    (a.caption if cr < .1 else a.warning)(f"Consistency ratio {cr:.3f}. " + ("Below 0.10, so the judgements agree with each other." if cr < .1 else "Above 0.10: the judgements contradict each other. Revise them."))
    show = risk[["supplier", "material", "city", "risk_score", "risk_band", "single_source", "hazard", "import_share", "financial_score", "lead_time_wk"]]
    b.dataframe(show, hide_index=True, width="stretch", height=420, column_config={
        "risk_score": st.column_config.ProgressColumn("Risk score", min_value=0, max_value=100, format="%.0f"), "risk_band": "Level", "single_source": "Only source",
        "import_share": st.column_config.NumberColumn("Imported", format="percent"), "financial_score": "Finances (5 = strong)", "lead_time_wk": "Lead time, weeks", "hazard": "Earthquake hazard (1–5)"})
with tabs[2]:
    st.markdown(f"Every action that lowers the loss from one {ttr}-week outage, best value first. An outage may never happen, so weigh the protection against its yearly cost.")
    st.dataframe(mit, hide_index=True, width="stretch")
    st.download_button("Download the actions (CSV)", mit.to_csv(index=False).encode("utf-8-sig"), "actions.csv")
with tabs[3]:
    fig = go.Figure()
    for part, name, col in (("inbound", "Suppliers to factory", PALE), ("trunk", "Factory to centres", AMBER), ("delivery", "Centres to customers", INK)):
        fig.add_bar(y=["Today", "Fuller trucks", f"{rail:.0%} rail to Ankara", "Both"], x=ct[f"{part} (t CO2e/wk)"], name=name, orientation="h", marker_color=col)
    fig = nice_layout(fig, "Tonnes of CO₂ equivalent a week", 330)
    fig.update_layout(barmode="stack", yaxis=dict(autorange="reversed", tickformat=None), xaxis=dict(range=[0, ct["total (t CO2e/wk)"].max() * 1.05]), hovermode="closest")
    st.plotly_chart(fig, width="stretch")
    st.dataframe(ct, width="stretch")
    st.markdown("**Your own transport lanes**")
    lu = st.file_uploader("Origin, destination, tonnes; optional km and mode", type=["csv", "xlsx"])
    st.download_button("Lane template", (HERE / "templates/lanes.csv").read_bytes(), "lanes.csv")
    if lu is not None:
        try:
            st.dataframe(R.lanes_carbon(read_upload(lu)), hide_index=True, width="stretch")
        except Exception as e:
            st.error(f"This file could not be used: {e}")
with tabs[4]:
    st.markdown("""
1. **Risk score.** Five criteria, weighted with the analytic hierarchy process (AHP) and checked for consistency.
2. **Stress test.** Time to survive against time to recover, after Simchi-Levi: when stock and other suppliers run out before the outage ends, margin is lost.
3. **Actions.** Extra buffer stock, a second supplier, or a second local supplier: yearly cost against margin protected.
4. **Carbon.** Tonne-kilometres by leg multiplied by GLEC Framework emission factors.

Suppliers, costs and the 1–5 hazard scale are illustrative. For real work use the official AFAD hazard map and company data.
A region scenario that includes the factory assumes the factory is out as long as the suppliers.""")
    a, b = st.columns(2)
    a.dataframe(pd.Series(R.EMISSION_FACTORS, name="kg CO₂e per tonne-km").to_frame(), width="stretch")
    b.dataframe(pd.Series(R.COSTS, name="value").to_frame(), width="stretch")
