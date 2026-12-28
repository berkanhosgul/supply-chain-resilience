"""Do the conclusions hold when items do not all fail equally often or for equally long?

python evidence/robustness.py      (uses results/items.csv only, about a minute)

Order rules, all of them known before anything fails:
  largest spend first    the usual ABC view
  single product view    items used in the most products first
  exposure per money     the rule of this project
  exposure x lead time   the same rule, with the item's own lead time as the length of the outage
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import exposure as E  # noqa: E402

SPREADS = {"every item fails equally often": 0.0, "moderate differences": 0.7, "large differences": 1.5}   # sigma of a lognormal failure rate


def orders(d):
    s, x, lt = d["spend_day"].to_numpy(), d["exposure"].to_numpy(), np.maximum(d["lead_time"].to_numpy(), 1)
    return {"largest spend first": -s, "most products first": -d["products"].to_numpy() - 1e-9 * s, "exposure per money": -x / s, "exposure x lead time per money": -x * lt / (s * lt)}


def cost_share(risk, cost, key, share=.8):
    """Share of the full buffer cost needed to cover `share` of the risk. risk: draws x items."""
    o = np.argsort(key, kind="stable")
    c, r = np.cumsum(cost[o]) / cost.sum(), np.cumsum(risk[:, o], 1) / risk.sum(1, keepdims=True)
    return c[(r >= share - 1e-9).argmax(1)]


def covered(risk, cost, key, budget):
    """Share of the risk covered with `budget` of the full buffer cost. Items that no longer fit are skipped."""
    left, take = budget * cost.sum(), np.zeros(len(cost), bool)
    for i in np.argsort(key, kind="stable"):
        if cost[i] <= left:
            take[i], left = True, left - cost[i]
    return risk[:, take].sum(1) / risk.sum(1)


def main(draws=500):
    chains, items = E.load()
    rng, out = np.random.default_rng(7), {"draws": draws, "chains": int(items["chain"].nunique()), "cases": {}}
    for length in ("same outage for every item", "outage as long as the lead time"):
        for name, sd in SPREADS.items():
            res = {}
            for n, d in items.groupby("chain"):
                x, s = d["exposure"].to_numpy(), d["spend_day"].to_numpy()
                lt = np.maximum(d["lead_time"].to_numpy(), 1) if length.startswith("outage") else np.ones(len(d))
                rate = np.exp(rng.normal(-sd * sd / 2, sd, (draws if sd else 1, len(d))))
                risk, cost = rate * x * lt, s * lt            # a buffer must last as long as the outage
                keys = orders(d)
                keys.pop("exposure x lead time per money")    # lead time cancels: risk and cost grow together
                keys["best possible, failure rates known"] = None
                for k, v in keys.items():
                    a = [cost_share(risk[i:i + 1], cost, -risk[i] / cost)[0] for i in range(min(len(risk), 100))] if v is None else cost_share(risk, cost, v)
                    b = [covered(risk[i:i + 1], cost, -risk[i] / cost, .25)[0] for i in range(min(len(risk), 100))] if v is None else covered(risk, cost, v, .25)
                    res.setdefault(k, []).append((np.mean(a), np.mean(b)))
            out["cases"][f"{length}, {name}"] = {k: {"cost to cover 80%": round(float(np.median([a for a, _ in v])), 3), "covered with 25% of the cost": round(float(np.median([b for _, b in v])), 3)} for k, v in res.items()}
            mine, spend = np.array(res["exposure per money"]), np.array(res["largest spend first"])
            out["cases"][f"{length}, {name}"]["chains where exposure per money covers more"] = int((mine[:, 1] > spend[:, 1] + 1e-9).sum())
    long_ = items[(items["exposure"] >= .5) & (items["spend_share"] < .05)]
    out["cheap but critical items"] = {"items": len(long_), "of": len(items), "chains": int(long_["chain"].nunique()),
                                       "median lead time, working days": float(long_["lead_time"].median()), "lead time above 20 working days": int((long_["lead_time"] > 20).sum())}
    (ROOT / "results/robustness.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
