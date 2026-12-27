"""
resilience.py: resilient and low-carbon supply network
==================================================================
Illustrative supplier base (synthetic, no company data) for the network in network.py.

  1. Supplier risk score: five criteria weighted with AHP (analytic hierarchy process), with a consistency check
  2. Stress test (time-to-survive vs time-to-recover, after Simchi-Levi): lose one supplier, or every supplier in
     an earthquake region, for 2, 4 or 8 weeks -> weeks of demand at risk and lost margin
  3. Mitigation options (dual sourcing, buffer stock, local supplier): cost vs. lost margin avoided
  4. Carbon model with GLEC Framework emission factors: kg CO2e per tonne delivered today vs. options
     (fuller trucks, rail on the Kocaeli-Ankara trunk, local sourcing)
  5. One trade-off table of cost, risk and CO2 per action

Hazard levels are a simplified, illustrative 1-5 scale; use the official AFAD hazard map (tdth.afad.gov.tr) for
real work. Emission factors (well-to-wheel, GLEC Framework via Climatiq): see EMISSION_FACTORS.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from network import ALL_CITIES, DCS, FACTORY, distribution_options, km, make_network
from tables import norm, to_number

# --------------------------------------------------------------------------- assumptions and sources
HAZARD = {  # illustrative 1 (low) - 5 (very high) earthquake hazard by city
    "Istanbul": 4, "Kocaeli": 5, "Bursa": 4, "Izmir": 5, "Ankara": 2, "Konya": 2, "Antalya": 3, "Adana": 4,
    "Gaziantep": 4, "Mersin": 3, "Diyarbakir": 3, "Kayseri": 3, "Samsun": 2, "Trabzon": 2, "Erzurum": 4,
    "Hatay": 5, "Kahramanmaras": 5, "Manisa": 5, "Tekirdag": 4, "Eskisehir": 3, "Denizli": 5,
}

EMISSION_FACTORS = {  # kg CO2e per tonne-km, well-to-wheel, GLEC Framework default values (Climatiq listings)
    "truck <34t, average load": 0.124,     # GLEC v3.2 (2025), Europe road
    "truck 34-40t, average load": 0.095,   # GLEC v3.0 (2023), Europe road
    "rail, electric, average load": 0.0108,  # GLEC v3.1: generation/upstream 0.0104 + distribution losses 0.0004 (EU grid)
    "container ship, short sea": 0.016,    # assumption for imports (order of magnitude; replace with GLEC sea value)
}
CRITERIA = ["earthquake hazard", "single source", "financial weakness", "lead time", "import share"]
# AHP pairwise comparisons (row vs column importance, Saaty 1-9 scale) - a planner's judgement, editable
AHP_MATRIX = np.array([
    [1,   1/2, 2,   3,   2],
    [2,   1,   3,   4,   3],
    [1/2, 1/3, 1,   2,   1],
    [1/3, 1/4, 1/2, 1,   1/2],
    [1/2, 1/3, 1,   2,   1],
])
RANDOM_INDEX = {3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32}
COSTS = {"dual sourcing premium, % of spend": 4.0, "holding cost, % of value per year": 25.0,
         "local supplier premium, % of spend": 6.0, "rail trunk, TL per tonne-km": 1.6,
         "truck trunk, TL per tonne-km": 2.2, "rail first/last mile, km": 40, "gross margin on lost sales, %": 35.0}


# --------------------------------------------------------------------------- suppliers
def make_suppliers(seed=3):
    rng = np.random.default_rng(seed)
    materials = [("Plastic bottles", "Personal care"), ("Bottle caps", "Personal care"), ("Laminated film", "Foods"),
                 ("Corrugated cartons", "All"), ("Labels", "All"), ("Surfactants", "Home care"),
                 ("Fragrances", "Personal care"), ("Palm oil derivatives", "Home care"), ("Tomato paste", "Foods"),
                 ("Spices and herbs", "Foods"), ("Sodium carbonate", "Home care"), ("Glycerine", "Personal care"),
                 ("Aerosol cans", "Personal care"), ("Sachets", "Foods"), ("Enzymes", "Home care")]
    cities = ["Istanbul", "Kocaeli", "Bursa", "Izmir", "Manisa", "Tekirdag", "Ankara", "Konya", "Eskisehir",
              "Gaziantep", "Kahramanmaras", "Hatay", "Adana", "Mersin", "Denizli", "Kayseri"]
    rows = []
    sid = 1
    for m, cat in materials:
        n = rng.choice([1, 2, 2, 3])
        shares = rng.dirichlet(np.ones(n)) if n > 1 else np.array([1.0])
        imported = m in ("Fragrances", "Palm oil derivatives", "Enzymes", "Glycerine")
        spend = rng.uniform(15, 120)  # TL m per year for the material
        for k in range(n):
            city = rng.choice(cities)
            imp = rng.uniform(0.5, 1.0) if imported else rng.uniform(0.0, 0.25)
            rows.append({"supplier": f"S{sid:02d}", "material": m, "category": cat, "city": city,
                         "share_of_material": round(float(shares[k]), 2), "single_source": n == 1,
                         "spend_tl_m": round(spend * shares[k], 1), "financial_score": int(rng.integers(1, 6)),
                         "lead_time_wk": int(rng.integers(1, 4) + (4 if imp > 0.5 else 0)),
                         "import_share": round(imp, 2), "tonnes_per_week": round(rng.uniform(5, 60) * shares[k], 1),
                         "material_buffer_wk": round(float(rng.uniform(1, 4)), 1)})
            sid += 1
    s = pd.DataFrame(rows)
    s["hazard"] = s["city"].map(HAZARD)
    return s


# --------------------------------------------------------------------------- your own supplier list
SUP_GUESS = {
    "supplier": r"^(supplier|supplier_name|vendor|tedarikci|tedarikci_adi|firma)$",
    "material": r"^(material|malzeme|item|component|hammadde|ambalaj|part)$",
    "city": r"^(city|sehir|il|location|konum|province)$",
    "spend": r"^(spend|spend_tl|annual_spend|harcama|ciro|tutar|value)$",
    "share": r"^(share|share_of_material|pay|oran|allocation)$",
    "financial_score": r"^(financial_score|finance|financial|financial_rating|finansal|finansal_puan|kredi_notu|rating|puan)$",
    "lead_time": r"^(lead_time|lead_time_wk|lt|tedarik_suresi|teslim_suresi)$",
    "import_share": r"^(import_share|import|ithalat|ithalat_payi)$",
    "tonnes": r"^(tonnes|tonnes_per_week|ton|tonaj|volume_t)$",
    "buffer": r"^(buffer|buffer_wk|material_buffer_wk|stock_weeks|stok_haftasi)$",
    "category": r"^(category|kategori|business|bolum)$",
    "hazard": r"^(hazard|earthquake_hazard|deprem|deprem_riski|risk_level)$",
}


def _norm_city(x):
    tr = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    return str(x).strip().translate(tr).title()


def suppliers_from_table(df, columns=None, default_buffer_wk=2.0):
    """Build the supplier base from your own list (any column names, Turkish or English).
    Needed: supplier, material, city. Optional: spend, share of the material, financial score (1-5, 5 = strong),
    lead time (weeks), import share (0-1), tonnes per week, material buffer (weeks), category, hazard (1-5)."""
    import re
    d = df.copy()
    d.columns = [str(c).strip() for c in d.columns]
    cols, taken = dict(columns or {}), set()
    for role, pat in SUP_GUESS.items():
        if role in cols:
            continue
        for c in d.columns:
            if c not in taken and re.match(pat, norm(c)):
                cols[role] = c; taken.add(c); break
    missing = [r for r in ("supplier", "material", "city") if r not in cols]
    if missing:
        raise ValueError(f"Could not find column(s) for {missing} in {list(d.columns)}")
    num = lambda r, default: to_number(d[cols[r]]).fillna(default) if r in cols else pd.Series(default, index=d.index, dtype=float)
    s = pd.DataFrame({"supplier": d[cols["supplier"]].astype(str).str.strip(),
                      "material": d[cols["material"]].astype(str).str.strip(),
                      "city": d[cols["city"]].map(_norm_city)})
    s["spend_tl_m"] = num("spend", 10.0)
    if "share" in cols:
        sh = num("share", np.nan)
        s["share_of_material"] = np.where(sh > 1, sh / 100, sh)
    else:
        s["share_of_material"] = s["spend_tl_m"] / s.groupby("material")["spend_tl_m"].transform("sum")
    s["share_of_material"] = s["share_of_material"].fillna(1 / s.groupby("material")["supplier"].transform("size"))
    s["single_source"] = s.groupby("material")["supplier"].transform("size") == 1
    s["financial_score"] = num("financial_score", 3).clip(1, 5)
    s["lead_time_wk"] = num("lead_time", 2).clip(lower=0)
    imp = num("import_share", 0.0)
    s["import_share"] = np.where(imp > 1, imp / 100, imp)
    s["tonnes_per_week"] = num("tonnes", 10.0)
    s["material_buffer_wk"] = num("buffer", default_buffer_wk)
    s["category"] = d[cols["category"]].astype(str).str.strip() if "category" in cols else "All"
    hz = num("hazard", np.nan)
    s["hazard"] = hz.where(hz.notna(), s["city"].map(HAZARD)).fillna(3).clip(1, 5)
    s.attrs["columns"] = cols
    s.attrs["hazard_from_table"] = int(s["city"].map(HAZARD).notna().sum())
    return s


def lanes_carbon(lanes, columns=None):
    """kg CO2e for your own transport lanes: origin, destination, tonnes per week, distance (km, or computed for
    known Turkish cities) and mode (truck / truck40 / rail / sea). Shows the saving from fuller trucks and rail."""
    import re
    L = lanes.copy()
    L.columns = [str(c).strip() for c in L.columns]
    pats = {"origin": r"^(origin|from|cikis|nereden)$", "destination": r"^(destination|to|varis|nereye)$",
            "tonnes": r"^(tonnes|tonnes_per_week|ton|tonaj)$", "km": r"^(km|distance|distance_km|mesafe)$",
            "mode": r"^(mode|tasima_modu|transport)$"}
    cols = dict(columns or {})
    for role, pat in pats.items():
        if role not in cols:
            for c in L.columns:
                if re.match(pat, norm(c)):
                    cols[role] = c; break
    t = pd.DataFrame({"origin": L[cols["origin"]].map(_norm_city), "destination": L[cols["destination"]].map(_norm_city),
                      "tonnes_wk": to_number(L[cols["tonnes"]])})
    if "km" in cols:
        t["km"] = to_number(L[cols["km"]])
    else:
        t["km"] = [km(a, b) if a in ALL_CITIES and b in ALL_CITIES else np.nan for a, b in zip(t["origin"], t["destination"])]
    t["mode"] = L[cols["mode"]].astype(str).str.lower() if "mode" in cols else "truck"
    ef = {"truck": EMISSION_FACTORS["truck <34t, average load"], "truck40": EMISSION_FACTORS["truck 34-40t, average load"],
          "rail": EMISSION_FACTORS["rail, electric, average load"], "sea": EMISSION_FACTORS["container ship, short sea"]}
    t["kg CO2e/wk"] = t["tonnes_wk"] * t["km"] * t["mode"].map(lambda m: ef.get(m.split()[0], ef["truck"]))
    t["if 34-40t trucks"] = np.where(t["mode"].str.startswith("truck"), t["tonnes_wk"] * t["km"] * ef["truck40"], t["kg CO2e/wk"])
    t["if rail (+40 km truck)"] = np.where(t["km"] > 300, t["tonnes_wk"] * ((t["km"] - 40) * ef["rail"] + 40 * ef["truck"]), t["kg CO2e/wk"])
    return t.round(1)


# --------------------------------------------------------------------------- 1. AHP risk score
def ahp_weights(M=AHP_MATRIX):
    vals, vecs = np.linalg.eig(M)
    i = int(np.argmax(vals.real))
    w = np.abs(vecs[:, i].real)
    w = w / w.sum()
    n = M.shape[0]
    ci = (vals.real[i] - n) / (n - 1)
    cr = ci / RANDOM_INDEX[n]
    return pd.Series(w, index=CRITERIA).round(3), round(float(cr), 3)


def risk_scores(s, weights=None):
    w = weights if weights is not None else ahp_weights()[0]
    x = pd.DataFrame({
        "earthquake hazard": (s["hazard"] - 1) / 4,
        "single source": np.where(s["single_source"], 1.0, np.where(s["share_of_material"] > .6, 0.5, 0.0)),
        "financial weakness": (5 - s["financial_score"]) / 4,
        "lead time": (s["lead_time_wk"] - s["lead_time_wk"].min()) / max(1, s["lead_time_wk"].max() - s["lead_time_wk"].min()),
        "import share": s["import_share"],
    })
    out = s.copy()
    out["risk_score"] = (100 * x[CRITERIA].values @ w[CRITERIA].values).round(1)
    out["risk_band"] = pd.cut(out["risk_score"], [-1, 30, 50, 101], labels=["low", "medium", "high"])
    return out.sort_values("risk_score", ascending=False)


# --------------------------------------------------------------------------- 2. stress test (TTS vs TTR)
FLEX = 0.5   # the remaining suppliers can raise their volume by 50% of their normal share at short notice


def _shortfall(lost_share):
    """Share of the material's supply that is missing when `lost_share` of it goes down."""
    return max(0.0, lost_share - FLEX * (1 - lost_share))


def _revenue_by_category(net=None):
    """Weekly revenue (TL m) that depends on each material category, from the network if given."""
    if net is not None and net.get("weekly_revenue_tl_m"):      # your own figure
        return {"All": float(net["weekly_revenue_tl_m"])}
    if net is None:
        return {"Home care": 70.0, "Personal care": 85.0, "Foods": 45.0, "All": 200.0}
    h = net["demand"][net["demand"]["period"] == "history"]
    last = h[h["week"] >= h["week"].max() - 12]
    v = net["sku"].set_index("sku")["case_value_tl"]
    rev = last.assign(r=last["cases"] * last["sku"].map(v)).merge(net["sku"][["sku", "category"]], on="sku")
    by = (rev.groupby("category")["r"].sum() / 13 / 1e6).to_dict()
    by["All"] = sum(by.values())
    return by


def stress_test(s, net=None, ttr_weeks=(2, 4, 8), fg_cover_wk=2.0):
    """For each supplier: time-to-survive (TTS) = weeks the plant keeps running on its own stock and the other
    suppliers' share; margin is lost when time-to-recover (TTR) exceeds TTS."""
    rev = _revenue_by_category(net)
    margin = COSTS["gross margin on lost sales, %"] / 100
    rows = []
    for _, r in s.iterrows():
        short = _shortfall(1.0 if r["single_source"] else r["share_of_material"])
        tts = (r["material_buffer_wk"] + fg_cover_wk) / max(short, 1e-9) if short > 0 else np.inf
        rec = {"supplier": r["supplier"], "material": r["material"], "city": r["city"],
               "single_source": r["single_source"], "TTS_weeks": round(min(tts, 99), 1)}
        for ttr in ttr_weeks:
            gap = max(0.0, ttr - tts)
            rec[f"lost margin TL m (TTR {ttr} wk)"] = round(gap * short * rev.get(r["category"], rev.get("All", 0)) * margin, 1)
        rows.append(rec)
    return pd.DataFrame(rows).sort_values(f"lost margin TL m (TTR {ttr_weeks[-1]} wk)", ascending=False)


QUAKE_2023 = ("Kahramanmaras", "Hatay", "Adiyaman", "Malatya", "Gaziantep", "Osmaniye", "Kilis", "Diyarbakir",
              "Sanliurfa", "Elazig", "Adana")   # the 11 provinces affected on 6 February 2023
REGIONS = {"Feb 2023 earthquake zone (11 provinces)": QUAKE_2023,
           "Marmara (Istanbul, Kocaeli, Bursa, Tekirdag)": ("Istanbul", "Kocaeli", "Bursa", "Tekirdag"),
           "Aegean (Izmir, Manisa, Denizli)": ("Izmir", "Manisa", "Denizli")}


def factory_node(net=None, ttr_weeks=(2, 4, 8), dc_cover_wk=1.5):
    """The factory itself (Kocaeli, hazard 5): if it stops, only DC stock protects sales."""
    rb = _revenue_by_category(net)
    rev = sum(v for k, v in rb.items() if k != "All") or rb.get("All", 0.0)
    margin = COSTS["gross margin on lost sales, %"] / 100
    return {f"TTR {t} wk": round(max(0, t - dc_cover_wk) * rev * margin, 1) for t in ttr_weeks} | {"TTS_weeks": dc_cover_wk}


def region_table(s, net=None, ttr=8, factory_ttr=None, dc_cover_wk=1.5):
    """Earthquake per region. If the region contains the factory, the factory stops too (for `factory_ttr` weeks,
    default the same as the suppliers). A stopped factory loses everything, so the larger of the two losses counts."""
    rows = []
    for name, cities in REGIONS.items():
        t, n = region_scenario(s, net, cities, ttr)
        sup = round(t["lost margin TL m"].sum(), 1) if len(t) else 0.0
        hit = FACTORY in cities
        w = factory_ttr if factory_ttr is not None else ttr
        fac = factory_node(net, (w,), dc_cover_wk)[f"TTR {w} wk"] if hit else 0.0
        rows.append({"earthquake region": name, "suppliers hit": n, "factory hit": hit,
                     "materials short": int((t["lost margin TL m"] > 0).sum()) if len(t) else 0,
                     "from suppliers TL m": sup, "from factory TL m": fac, "lost margin TL m": max(sup, fac)})
    return pd.DataFrame(rows).sort_values("lost margin TL m", ascending=False)


def region_scenario(s, net=None, cities=("Kocaeli", "Istanbul", "Bursa"), ttr=8, fg_cover_wk=2.0):
    """Earthquake: every supplier in the given cities is down for `ttr` weeks at once."""
    rev = _revenue_by_category(net)
    margin = COSTS["gross margin on lost sales, %"] / 100
    hit = s[s["city"].isin(cities)]
    rows = []
    for m, g in s.groupby("material"):
        lost_share = g.loc[g["city"].isin(cities), "share_of_material"].sum()
        if lost_share == 0:
            continue
        short = _shortfall(lost_share)
        buffer = g["material_buffer_wk"].mean()
        tts = (buffer + fg_cover_wk) / short if short > 0 else np.inf
        cat = g["category"].iloc[0]
        rows.append({"material": m, "share lost %": round(100 * lost_share), "TTS_weeks": round(min(tts, 99), 1),
                     "lost margin TL m": round(max(0, ttr - tts) * short * rev.get(cat, rev.get("All", 0)) * margin, 1)})
    t = pd.DataFrame(rows, columns=["material", "share lost %", "TTS_weeks", "lost margin TL m"])
    return t.sort_values("lost margin TL m", ascending=False), len(hit)


# --------------------------------------------------------------------------- 3. mitigation options
def mitigations(s, net=None, ttr=8):
    base = stress_test(s, net, (ttr,)).set_index("supplier")
    col = f"lost margin TL m (TTR {ttr} wk)"
    rows = []
    for sup, r in s.set_index("supplier").iterrows():
        before = base.loc[sup, col]
        if before <= 0:
            continue
        options = {}
        if r["single_source"]:
            t = s.copy(); t.loc[t["supplier"] == sup, ["single_source", "share_of_material"]] = [False, 0.5]
            options["Dual sourcing (50/50)"] = (stress_test(t, net, (ttr,)).set_index("supplier").loc[sup, col],
                                                r["spend_tl_m"] * COSTS["dual sourcing premium, % of spend"] / 100)
        t = s.copy(); t.loc[t["supplier"] == sup, "material_buffer_wk"] += 4
        options["Buffer stock +4 weeks"] = (stress_test(t, net, (ttr,)).set_index("supplier").loc[sup, col],
                                             r["spend_tl_m"] * 4 / 52 * COSTS["holding cost, % of value per year"] / 100)
        if r["hazard"] >= 4 or r["import_share"] > 0.5:
            t = s.copy(); t.loc[t["supplier"] == sup, ["single_source", "share_of_material"]] = [False, 0.5]
            options["Second local supplier in a low-hazard city"] = (
                stress_test(t, net, (ttr,)).set_index("supplier").loc[sup, col],
                r["spend_tl_m"] * 0.5 * COSTS["local supplier premium, % of spend"] / 100)
        for name, (after, cost) in options.items():
            rows.append({"supplier": sup, "material": r["material"], "city": r["city"], "action": name,
                         "annual cost TL m": round(cost, 2), "lost margin avoided TL m (one event)": round(before - after, 1),
                         "avoided per TL of cost": round((before - after) / max(cost, 1e-9), 1)})
    cols = ["supplier", "material", "city", "action", "annual cost TL m", "lost margin avoided TL m (one event)",
            "avoided per TL of cost"]
    return pd.DataFrame(rows, columns=cols).sort_values("avoided per TL of cost", ascending=False)


# --------------------------------------------------------------------------- 4. carbon
def carbon(net, plan, suppliers, rail_share=0.8):
    """kg CO2e per tonne delivered: inbound (suppliers -> factory), trunk (factory -> DCs), delivery (DCs -> regions)."""
    EF = EMISSION_FACTORS
    trunk_t = plan.groupby("site")["tonnes_wk"].sum()
    sites = {**DCS, "Izmir DC": "Izmir", "Istanbul e-com cross-dock": "Istanbul"}
    trunk_tkm = {s: t * km(FACTORY, sites[s]) for s, t in trunk_t.items()}
    deliv_tkm = (plan["tonnes_wk"] * plan["km"].clip(lower=15)).sum()
    sup = suppliers.copy()
    sup["road_km"] = [km(c, FACTORY) if c in ALL_CITIES else np.nan for c in sup["city"]]
    sup["road_km"] = sup["road_km"].fillna(sup["road_km"].median() if sup["road_km"].notna().any() else 400)
    inbound_road = (sup["tonnes_per_week"] * sup["road_km"] * (1 - sup["import_share"])).sum()
    inbound_sea = (sup["tonnes_per_week"] * sup["import_share"] * 2500).sum()   # assumed 2,500 km sea leg for imports
    tonnes = plan["tonnes_wk"].sum()

    def total(trunk_ef, deliv_ef, inbound_ef, rail_share_ankara=0.0, local_share=0.0):
        tr = 0.0
        for s, tkm in trunk_tkm.items():
            if sites[s] == "Ankara" and rail_share_ankara:
                rail = tkm * rail_share_ankara
                tr += rail * EF["rail, electric, average load"] + trunk_t[s] * rail_share_ankara * COSTS["rail first/last mile, km"] * trunk_ef
                tr += (tkm - rail) * trunk_ef
            else:
                tr += tkm * trunk_ef
        inbound = inbound_road * inbound_ef + inbound_sea * (1 - local_share) * EF["container ship, short sea"]
        return {"inbound": inbound, "trunk": tr, "delivery": deliv_tkm * deliv_ef}

    small, big = EF["truck <34t, average load"], EF["truck 34-40t, average load"]
    scen = {
        "Today: trunk <34t trucks": total(small, small, small),
        "Fuller trucks: 34-40t on trunk and inbound": total(big, small, big),
        f"Rail on Kocaeli-Ankara trunk ({rail_share:.0%})": total(small, small, small, rail_share_ankara=rail_share),
        "Fuller trucks + rail": total(big, small, big, rail_share_ankara=rail_share),
    }
    rows = []
    for k, v in scen.items():
        tot = sum(v.values())
        rows.append({"scenario": k, **{f"{a} (t CO2e/wk)": round(b / 1000, 1) for a, b in v.items()},
                     "total (t CO2e/wk)": round(tot / 1000, 1), "kg CO2e per tonne delivered": round(tot / tonnes, 1)})
    t = pd.DataFrame(rows).set_index("scenario")
    t["change vs today %"] = (100 * (t["kg CO2e per tonne delivered"] / t.iloc[0]["kg CO2e per tonne delivered"] - 1)).round(1)
    # cost of the rail option (trunk only)
    ank = trunk_tkm.get("Ankara DC", 0.0)
    rail_cost = ank * rail_share * (COSTS["rail trunk, TL per tonne-km"] - COSTS["truck trunk, TL per tonne-km"]) \
        + trunk_t.get("Ankara DC", 0) * rail_share * COSTS["rail first/last mile, km"] * COSTS["truck trunk, TL per tonne-km"]
    return t, {"rail option weekly cost change (TL)": round(rail_cost)}


# --------------------------------------------------------------------------- 5. trade-off
def tradeoff(mit, carbon_table, rail_cost):
    best = mit.sort_values("avoided per TL of cost", ascending=False).groupby("action").agg(
        **{"suppliers": ("supplier", "nunique"), "annual cost TL m": ("annual cost TL m", "sum"),
           "lost margin avoided TL m": ("lost margin avoided TL m (one event)", "sum")})
    best["CO2 change %"] = 0.0
    best.loc[best.index.str.contains("local"), "CO2 change %"] = np.nan
    today = carbon_table.iloc[0]["kg CO2e per tonne delivered"]
    for name in carbon_table.index[1:3]:                     # fuller trucks, rail
        best.loc[name] = {"suppliers": 0, "annual cost TL m": round(52 * rail_cost / 1e6, 2) if "Rail" in name else np.nan,
                          "lost margin avoided TL m": 0.0,
                          "CO2 change %": carbon_table.loc[name, "change vs today %"]}
    return best


def run_all(net=None, plan=None, seed=3, suppliers=None, net_seed=7, ttr=8, dc_cover_wk=1.5, rail_share=0.8, ahp_matrix=None):
    net = net or make_network(seed=net_seed)
    if plan is None:
        _, plans = distribution_options(net)
        plan = plans["A. 2 DCs (today)"]
    s = suppliers if suppliers is not None else make_suppliers(seed)
    w, cr = ahp_weights(AHP_MATRIX if ahp_matrix is None else ahp_matrix)
    ct, extra = carbon(net, plan, s, rail_share)
    mit = mitigations(s, net, ttr)
    return {"net": net, "suppliers": s, "weights": w, "consistency_ratio": cr, "risk": risk_scores(s, w), "ttr": ttr,
            "stress": stress_test(s, net, sorted({2, 4, ttr})), "regions": region_table(s, net, ttr, dc_cover_wk=dc_cover_wk),
            "factory": factory_node(net, sorted({2, 4, 8, ttr}), dc_cover_wk), "mitigations": mit, "carbon": ct,
            "carbon_extra": extra, "tradeoff": tradeoff(mit, ct, extra["rail option weekly cost change (TL)"])}


if __name__ == "__main__":
    pd.set_option("display.width", 220); pd.set_option("display.max_columns", 20)
    r = run_all()
    print(r["weights"], "CR", r["consistency_ratio"])
    print(r["risk"].head(8)); print(r["stress"].head(8)); print(r["regions"]); print(r["mitigations"].head(10))
    print(r["carbon"]); print(r["carbon_extra"]); print(r["tradeoff"])
