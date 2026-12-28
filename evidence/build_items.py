"""Rebuild results/items.csv and results/chains.csv from the original workbook (not redistributed here).

Data: Sean P. Willems, "Data Set: Real-World Multiechelon Supply Chains Used for Inventory Optimization",
Manufacturing & Service Operations Management 10(1), 2008, 19-23, https://doi.org/10.1287/msom.1070.0176
Download the Excel workbook from the journal's online supplement, then:
    python evidence/build_items.py "MSOM-06-038-R2 Data Set in Excel.xls"      (needs: pip install xlrd)

For every bought item (a stage labelled Part) the script follows the real chain structure to the finished products:
  unit cost of a product  = its own stage cost + the cost of everything that flows into it
  exposure of an item     = share of the chain's daily product value that cannot be made without it
  lead time of an item    = the stage time in the data: working days to get the item again
  spend share of an item  = its share of all money spent on bought items
Check: the unit cost must match the figure published in the paper (Table 6) within 1%. Chains that fail are left out.
"""
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def chain(stages, links):
    s = stages.set_index("Stage Name")
    succ, pred = defaultdict(list), defaultdict(list)
    for a, b in links.itertuples(index=False):
        succ[a].append(b)
        pred[b].append(a)
    wait, ready, order = {k: len(pred[k]) for k in s.index}, [k for k in s.index if not pred[k]], []
    while ready:                                        # suppliers first, customers last
        k = ready.pop()
        order.append(k)
        for b in succ[k]:
            wait[b] -= 1
            if not wait[b]:
                ready.append(b)
    own = s["stageCost"].astype(float).fillna(0)
    demand = s["avgDemand"].astype(float).fillna(0)
    lead = s["stageTime"].astype(float).fillna(0) if "stageTime" in s else pd.Series(0.0, index=s.index)
    cost, flow, reach = {}, {}, {}
    for k in order:
        cost[k] = own[k] + sum(cost[p] for p in pred[k])
    for k in reversed(order):
        flow[k] = demand[k] + sum(flow[b] for b in succ[k])
        reach[k] = set().union(*(reach[b] for b in succ[k])) if succ[k] else set()
        if demand[k] > 0:
            reach[k].add(k)
    value = {k: demand[k] * cost[k] for k in order if demand[k] > 0}
    total = sum(value.values())
    items = [{"item": k, "unit_cost": round(cost[k], 4), "products": len(reach[k]), "spend_day": flow[k] * cost[k],
              "lead_time": float(lead[k]),
              "exposure": sum(value[j] for j in reach[k]) / total}
             for k in order if str(s["stageClassification"][k]).startswith("Part") and cost[k] > 0 and reach[k]]
    return pd.DataFrame(items), total, total / demand.sum(), len(value), len(s)


if __name__ == "__main__":
    book = pd.read_excel(sys.argv[1], sheet_name=None)
    rows = [[v for v in r if pd.notna(v)] for _, r in book["Summary Tables"].iterrows()]
    industry = {int(r[0]): (int(r[1]), str(r[3]).strip()) for r in rows[2:40]}
    published = {int(r[0]): float(r[-1]) for r in rows[148:186]}
    chains, items = [], []
    for n in range(1, 39):
        d, value, unit, products, stages = chain(book[f"{n:02d}_SD"], book[f"{n:02d}_LL"])
        ok = abs(unit / published[n] - 1) < .01
        chains.append({"chain": n, "company": industry[n][0], "industry": industry[n][1], "stages": stages, "bought_items": len(d),
                       "products": products, "value_per_day": round(value), "unit_cost": round(unit, 2),
                       "unit_cost_published": round(published[n], 2), "cost_check": "ok" if ok else "differs"})
        if ok and len(d) >= 10:
            d.insert(0, "chain", n)
            d["spend_share"] = d["spend_day"] / d["spend_day"].sum()
            items.append(d.sort_values("exposure", ascending=False))
    pd.DataFrame(chains).to_csv(ROOT / "results/chains.csv", index=False)
    x = pd.concat(items).round({"spend_day": 2, "exposure": 5, "spend_share": 6})
    x.to_csv(ROOT / "results/items.csv", index=False)
    print(pd.DataFrame(chains).to_string())
    print(len(x), "bought items in", x["chain"].nunique(), "chains")
