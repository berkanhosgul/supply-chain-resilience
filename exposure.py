"""Which bought items can stop a supply chain, and what does it cost to protect them?
Works on results/items.csv, which evidence/build_items.py derives from 38 real supply chains (Willems, 2008)."""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DAYS = 260              # working days a year, as in the data set
CONSUMER = {5: "Food", 9: "Breakfast cereals (A)", 12: "Breakfast cereals (B)", 15: "Soap and detergents", 21: "Cosmetics and toiletries (A)", 32: "Cosmetics and toiletries (B)"}


def load():
    c = pd.read_csv(HERE / "results/chains.csv").set_index("chain")
    i = pd.read_csv(HERE / "results/items.csv")
    return c.loc[sorted(i["chain"].unique())], i


def outage(items, value_per_day, days, stock_days=0.0):
    """One item is missing for `days` working days; `stock_days` of it are in stock.
    Value stopped = product value that cannot be made, at cost, not at selling price."""
    x = items.copy()
    x["value stopped"] = max(0.0, days - stock_days) * value_per_day * x["exposure"]
    return x.sort_values(["value stopped", "spend_share"], ascending=[False, True])


def buffer_cost(items, stock_days, holding=0.25):
    """Yearly cost of keeping `stock_days` of each item in stock."""
    return items["spend_day"] * stock_days * holding


def plan(items, by):
    """Protect items one after another. by='exposure per money' or 'largest spend first'.
    Returns the share of total exposure covered against the share of the full buffer cost."""
    key = items["exposure"] / items["spend_day"] if by == "exposure per money" else items["spend_day"]
    x = items.loc[key.sort_values(ascending=False).index]
    return pd.DataFrame({"item": x["item"].values, "cost share": (x["spend_day"].cumsum() / x["spend_day"].sum()).values,
                         "covered": (x["exposure"].cumsum() / x["exposure"].sum()).values})


def cost_to_cover(items, share=0.8, by="exposure per money"):
    p = plan(items, by)
    return float(p.loc[p["covered"] >= share - 1e-9, "cost share"].iloc[0])


def summary():
    c, i = load()
    rows = []
    for n, d in i.groupby("chain"):
        cheap = d[(d["exposure"] >= .5) & (d["spend_share"] < .05)]
        rows.append({"chain": n, "industry": c.loc[n, "industry"], "bought items": len(d), "products": c.loc[n, "products"],
                     "cheap but critical": len(cheap), "smart order": cost_to_cover(d),
                     "largest spend first": cost_to_cover(d, by="largest spend first")})
    return pd.DataFrame(rows).set_index("chain")


if __name__ == "__main__":
    s = summary()
    print(s.round(3).to_string())
    print("cost share needed to cover 80% of the exposure, medians:", s[["smart order", "largest spend first"]].median().round(3).to_dict())
    print("chains with a cheap but critical item:", int((s["cheap but critical"] > 0).sum()), "of", len(s))
