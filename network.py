"""Illustrative Turkish FMCG network (synthetic): factory, distribution centres, regions, channels, 50 SKUs,
and the mixed-integer model that assigns every flow to a site. All cost figures are assumptions."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

CITIES = {  # name: (lat, lon, approx. population in millions) - population used only as a demand weight
    "Istanbul": (41.01, 28.98, 15.7), "Ankara": (39.93, 32.86, 5.8), "Izmir": (38.42, 27.14, 4.5),
    "Bursa": (40.19, 29.06, 3.2), "Antalya": (36.90, 30.71, 2.7), "Konya": (37.87, 32.48, 2.3),
    "Adana": (37.00, 35.32, 2.3), "Gaziantep": (37.07, 37.38, 2.2), "Kocaeli": (40.77, 29.92, 2.1),
    "Mersin": (36.80, 34.63, 1.9), "Diyarbakir": (37.91, 40.24, 1.8), "Kayseri": (38.73, 35.49, 1.4),
    "Samsun": (41.29, 36.33, 1.4), "Trabzon": (41.00, 39.72, 0.8), "Erzurum": (39.90, 41.27, 0.75),
}
SUPPLIER_CITIES = {  # extra cities where suppliers can be; they are not sales regions
    "Hatay": (36.20, 36.16, 1.7), "Kahramanmaras": (37.58, 36.94, 1.2), "Manisa": (38.61, 27.43, 1.5),
    "Tekirdag": (40.98, 27.51, 1.1), "Eskisehir": (39.78, 30.52, 0.9), "Denizli": (37.78, 29.09, 1.1),
}
ALL_CITIES = {**CITIES, **SUPPLIER_CITIES}
FACTORY = "Kocaeli"
DCS = {"Istanbul DC": "Istanbul", "Ankara DC": "Ankara"}
OPTIONAL_SITES = {"Izmir DC": "Izmir", "Istanbul e-com cross-dock": "Istanbul"}
CHANNELS = {  # share of volume, demand noise (CV), weekly growth, order size note
    "Traditional trade": dict(share=0.45, cv=0.35, growth=0.000),
    "Modern retail": dict(share=0.40, cv=0.25, growth=0.000),
    "E-commerce": dict(share=0.15, cv=0.45, growth=0.004),
}


ASSUMPTIONS = {
    "road distance = straight line x": 1.25,
    "trunk truck (factory->DC), TL per tonne-km": 2.2,
    "delivery to traditional trade / retail, TL per tonne-km": 3.6,
    "e-commerce delivery, TL per tonne-km (small drops)": 7.5,
    "e-commerce delivery via cross-dock, TL per tonne-km": 5.0,
    "DC handling, TL per tonne": 450,
    "cross-dock handling, TL per tonne": 300,
    "Izmir DC fixed cost, TL per week": 180_000,
    "e-com cross-dock fixed cost, TL per week": 60_000,
    "DC capacity, tonnes per week": 1_600,
    "inventory holding cost, % of value per year": 25,
    "review period, weeks": 1,
}


def km(a, b):
    (la1, lo1, _), (la2, lo2, _) = ALL_CITIES[a], ALL_CITIES[b]
    p1, p2, dl = math.radians(la1), math.radians(la2), math.radians(lo2 - lo1)
    d = math.acos(min(1, math.sin(p1) * math.sin(p2) + math.cos(p1) * math.cos(p2) * math.cos(dl))) * 6371
    return d * ASSUMPTIONS["road distance = straight line x"]


def make_network(weeks_history=156, weeks_future=52, seed=7):
    rng = np.random.default_rng(seed)
    cats = (["Home care"] * 18) + (["Personal care"] * 17) + (["Foods"] * 15)
    sku = pd.DataFrame({"sku": [f"SKU{i + 1:02d}" for i in range(50)], "category": cats})
    pop = rng.pareto(1.3, 50) + 0.15                                # a few big SKUs, a long tail
    sku["base_cases_wk"] = (pop / pop.sum() * 250_000).round(1)      # national cases per week
    sku["case_value_tl"] = np.where(sku["category"] == "Foods", rng.uniform(180, 420, 50), rng.uniform(260, 900, 50)).round(0)
    sku["case_kg"] = np.where(sku["category"] == "Foods", rng.uniform(6, 12, 50), rng.uniform(4, 9, 50)).round(1)
    sku["shelf_life_wk"] = np.where(sku["category"] == "Foods", rng.integers(16, 40, 50), 104)
    sku["noise_mult"] = rng.uniform(0.6, 1.8, 50) * np.where(sku["base_cases_wk"] < sku["base_cases_wk"].median(), 1.4, 1.0)
    sku["promo_lift"] = rng.uniform(0.2, 0.8, 50)
    sku["lt_mean_wk"] = rng.choice([1, 1, 1, 2], 50)               # factory production + transport lead time
    sku["lt_sd_wk"] = np.where(sku["lt_mean_wk"] == 2, 0.5, 0.3)

    regions = pd.DataFrame([(c, v[2]) for c, v in CITIES.items()], columns=["region", "pop"])
    regions["share"] = regions["pop"] / regions["pop"].sum()

    T = weeks_history + weeks_future
    t = np.arange(T)
    rows = []
    for _, s in sku.iterrows():
        season = 1 + (0.25 if s["category"] == "Personal care" else 0.12) * np.sin(2 * np.pi * (t - 18) / 52)
        promo = (rng.random(T) < 0.08) * s["promo_lift"]
        for ch, c in CHANNELS.items():
            trend = (1 + c["growth"]) ** t
            mean = s["base_cases_wk"] * c["share"] * season * trend * (1 + promo)
            cv = c["cv"] * s["noise_mult"]
            shape = 1 / cv ** 2
            d = rng.gamma(shape, mean / shape)
            rows.append(pd.DataFrame({"sku": s["sku"], "channel": ch, "week": t, "cases": d}))
    dem = pd.concat(rows, ignore_index=True)
    dem["period"] = np.where(dem["week"] < weeks_history, "history", "future")
    return {"sku": sku, "regions": regions, "demand": dem, "weeks_history": weeks_history, "weeks_future": weeks_future,
            "dates": pd.date_range("2022-01-03", periods=T, freq="W-MON")}


def distribution(net, allow_izmir=False, allow_crossdock=False, assumptions=None):
    """Mixed-integer model: every (region, channel) flow is served by exactly one site; sites have capacity;
    optional sites have a weekly fixed cost. Minimises weekly transport + handling + fixed cost."""
    from scipy.optimize import milp, LinearConstraint, Bounds
    A = {**ASSUMPTIONS, **(assumptions or {})}
    h = net["demand"][net["demand"]["period"] == "history"]
    last = h[h["week"] >= h["week"].max() - 12]
    kg = net["sku"].set_index("sku")["case_kg"]
    tonnes_ch = (last.assign(t=last["cases"] * last["sku"].map(kg) / 1000).groupby("channel")["t"].sum() / 13)
    reg = net["regions"]
    flows = [(r, ch, tonnes_ch[ch] * s) for r, s in zip(reg["region"], reg["share"]) for ch in CHANNELS]
    sites = dict(DCS)
    if allow_izmir:
        sites["Izmir DC"] = "Izmir"
    if allow_crossdock:
        sites["Istanbul e-com cross-dock"] = "Istanbul"
    S = list(sites)
    F = len(flows)
    nx = F * len(S)
    cost = np.zeros(nx + len(S))
    allowed = np.ones(nx)
    for f, (r, ch, t) in enumerate(flows):
        for j, s in enumerate(S):
            k = f * len(S) + j
            city = sites[s]
            if s == "Istanbul e-com cross-dock":
                if ch != "E-commerce":
                    allowed[k] = 0
                rate, handle = A["e-commerce delivery via cross-dock, TL per tonne-km"], A["cross-dock handling, TL per tonne"]
            else:
                rate = A["e-commerce delivery, TL per tonne-km (small drops)"] if ch == "E-commerce" else A["delivery to traditional trade / retail, TL per tonne-km"]
                handle = A["DC handling, TL per tonne"]
            trunk = km(FACTORY, city) * A["trunk truck (factory->DC), TL per tonne-km"]
            cost[k] = t * (trunk + handle + rate * max(km(city, r), 15))
    fixed = {"Izmir DC": A["Izmir DC fixed cost, TL per week"], "Istanbul e-com cross-dock": A["e-com cross-dock fixed cost, TL per week"]}
    for j, s in enumerate(S):
        cost[nx + j] = fixed.get(s, 0.0)
    cons = []
    Aeq = np.zeros((F, nx + len(S)))
    for f in range(F):
        Aeq[f, f * len(S):(f + 1) * len(S)] = 1
    cons.append(LinearConstraint(Aeq, 1, 1))
    cap = A["DC capacity, tonnes per week"]
    Acap = np.zeros((len(S), nx + len(S)))
    for j, s in enumerate(S):
        for f, (_, _, t) in enumerate(flows):
            Acap[j, f * len(S) + j] = t
        Acap[j, nx + j] = -cap
    cons.append(LinearConstraint(Acap, -np.inf, 0))
    lb = np.zeros(nx + len(S)); ub = np.concatenate([allowed, np.ones(len(S))])
    for j, s in enumerate(S):                      # existing DCs are open
        if s in DCS:
            lb[nx + j] = 1
    res = milp(cost, constraints=cons, integrality=np.ones(nx + len(S)), bounds=Bounds(lb, ub))
    if not res.success:
        raise RuntimeError(res.message)
    x = res.x
    assign = []
    for f, (r, ch, t) in enumerate(flows):
        j = int(np.argmax(x[f * len(S):(f + 1) * len(S)]))
        s = S[j]
        assign.append({"region": r, "channel": ch, "tonnes_wk": t, "site": s, "km": km(sites[s], r),
                       "trunk_km": km(FACTORY, sites[s]), "cost_tl_wk": cost[f * len(S) + j]})
    a = pd.DataFrame(assign)
    open_sites = [S[j] for j in range(len(S)) if x[nx + j] > .5]
    summary = {"weekly cost (TL)": res.fun, "fixed cost (TL)": sum(fixed.get(s, 0) for s in open_sites),
               "sites open": ", ".join(open_sites),
               "average delivery distance (km)": (a["km"] * a["tonnes_wk"]).sum() / a["tonnes_wk"].sum(),
               "tonnes per week": a["tonnes_wk"].sum(),
               "share within 400 km (%)": 100 * a.loc[a["km"] <= 400, "tonnes_wk"].sum() / a["tonnes_wk"].sum()}
    return a, summary


def distribution_options(net, assumptions=None):
    rows, plans = {}, {}
    for name, iz, cd in [("A. 2 DCs (today)", False, False), ("B. + e-com cross-dock", False, True),
                         ("C. + Izmir DC", True, False), ("D. Optimiser chooses", True, True)]:
        a, s = distribution(net, iz, cd, assumptions)
        rows[name], plans[name] = s, a
    t = pd.DataFrame(rows).T
    base = t.loc["A. 2 DCs (today)", "weekly cost (TL)"]
    t["saving vs today (%)"] = (100 * (1 - t["weekly cost (TL)"].astype(float) / base)).round(1)
    return t, plans
