"""
suppliers.py: risk screening for your own supplier list
=======================================================
  1. Risk score: five criteria weighted with AHP (analytic hierarchy process), with a consistency check
  2. Stress test: time to survive against time to recover, after Simchi-Levi
  3. Regions: every supplier in an earthquake region stops at once
  4. Actions: extra stock, a second supplier, a second local supplier
  5. Transport lanes: CO2 with GLEC Framework emission factors

The 1-5 hazard scale is a simplified guide. Use the official AFAD hazard map (tdth.afad.gov.tr) for real work.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from cities import CITIES, km
from tables import norm, to_number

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
         "local supplier premium, % of spend": 6.0,
         "gross margin on lost sales, %": 35.0}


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
        t["km"] = [km(a, b) if a in CITIES and b in CITIES else np.nan for a, b in zip(t["origin"], t["destination"])]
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


def stress_test(s, revenue_wk=200.0, ttr_weeks=(2, 4, 8), fg_cover_wk=2.0):
    """For each supplier: time-to-survive (TTS) = weeks the plant keeps running on its own stock and the other
    suppliers' share; margin is lost when time-to-recover (TTR) exceeds TTS."""
    margin = COSTS["gross margin on lost sales, %"] / 100
    rows = []
    for _, r in s.iterrows():
        short = _shortfall(1.0 if r["single_source"] else r["share_of_material"])
        tts = (r["material_buffer_wk"] + fg_cover_wk) / max(short, 1e-9) if short > 0 else np.inf
        rec = {"supplier": r["supplier"], "material": r["material"], "city": r["city"],
               "single_source": r["single_source"], "TTS_weeks": round(min(tts, 99), 1)}
        for ttr in ttr_weeks:
            gap = max(0.0, ttr - tts)
            rec[f"lost margin TL m (TTR {ttr} wk)"] = round(gap * short * revenue_wk * margin, 1)
        rows.append(rec)
    return pd.DataFrame(rows).sort_values(f"lost margin TL m (TTR {ttr_weeks[-1]} wk)", ascending=False)


QUAKE_2023 = ("Kahramanmaras", "Hatay", "Adiyaman", "Malatya", "Gaziantep", "Osmaniye", "Kilis", "Diyarbakir",
              "Sanliurfa", "Elazig", "Adana")   # the 11 provinces affected on 6 February 2023
REGIONS = {"Feb 2023 earthquake zone (11 provinces)": QUAKE_2023,
           "Marmara (Istanbul, Kocaeli, Bursa, Tekirdag)": ("Istanbul", "Kocaeli", "Bursa", "Tekirdag"),
           "Aegean (Izmir, Manisa, Denizli)": ("Izmir", "Manisa", "Denizli")}


def region_table(s, revenue_wk, ttr=8):
    rows = []
    for name, cities in REGIONS.items():
        t, n = region_scenario(s, revenue_wk, cities, ttr)
        rows.append({"region": name, "suppliers there": n, "lost margin TL m": round(t["lost margin TL m"].sum(), 1) if len(t) else 0.0})
    return pd.DataFrame(rows).sort_values("lost margin TL m", ascending=False)


def region_scenario(s, revenue_wk=200.0, cities=("Kocaeli", "Istanbul", "Bursa"), ttr=8, fg_cover_wk=2.0):
    """Earthquake: every supplier in the given cities is down for `ttr` weeks at once."""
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
        rows.append({"material": m, "share lost %": round(100 * lost_share), "TTS_weeks": round(min(tts, 99), 1),
                     "lost margin TL m": round(max(0, ttr - tts) * short * revenue_wk * margin, 1)})
    t = pd.DataFrame(rows, columns=["material", "share lost %", "TTS_weeks", "lost margin TL m"])
    return t.sort_values("lost margin TL m", ascending=False), len(hit)


# --------------------------------------------------------------------------- 3. mitigation options
def mitigations(s, revenue_wk=200.0, ttr=8):
    base = stress_test(s, revenue_wk, (ttr,)).set_index("supplier")
    col = f"lost margin TL m (TTR {ttr} wk)"
    rows = []
    for sup, r in s.set_index("supplier").iterrows():
        before = base.loc[sup, col]
        if before <= 0:
            continue
        options = {}
        if r["single_source"]:
            t = s.copy(); t.loc[t["supplier"] == sup, ["single_source", "share_of_material"]] = [False, 0.5]
            options["Dual sourcing (50/50)"] = (stress_test(t, revenue_wk, (ttr,)).set_index("supplier").loc[sup, col],
                                                r["spend_tl_m"] * COSTS["dual sourcing premium, % of spend"] / 100)
        t = s.copy(); t.loc[t["supplier"] == sup, "material_buffer_wk"] += 4
        options["Buffer stock +4 weeks"] = (stress_test(t, revenue_wk, (ttr,)).set_index("supplier").loc[sup, col],
                                             r["spend_tl_m"] * 4 / 52 * COSTS["holding cost, % of value per year"] / 100)
        if r["hazard"] >= 4 or r["import_share"] > 0.5:
            t = s.copy(); t.loc[t["supplier"] == sup, ["single_source", "share_of_material"]] = [False, 0.5]
            options["Second local supplier in a low-hazard city"] = (
                stress_test(t, revenue_wk, (ttr,)).set_index("supplier").loc[sup, col],
                r["spend_tl_m"] * 0.5 * COSTS["local supplier premium, % of spend"] / 100)
        for name, (after, cost) in options.items():
            rows.append({"supplier": sup, "material": r["material"], "city": r["city"], "action": name,
                         "annual cost TL m": round(cost, 2), "lost margin avoided TL m (one event)": round(before - after, 1),
                         "avoided per TL of cost": round((before - after) / max(cost, 1e-9), 1)})
    cols = ["supplier", "material", "city", "action", "annual cost TL m", "lost margin avoided TL m (one event)",
            "avoided per TL of cost"]
    return pd.DataFrame(rows, columns=cols).sort_values("avoided per TL of cost", ascending=False)


