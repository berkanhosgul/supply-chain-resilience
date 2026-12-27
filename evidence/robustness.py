"""Repeat the study on 40 different synthetic networks and supplier bases, so no conclusion rests on one lucky draw.
Run from the repository root:  python evidence/robustness.py"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import resilience as R  # noqa: E402


def one(seed):
    r = R.run_all(seed=seed, net_seed=seed)
    c, m, st = r["carbon"], r["mitigations"], r["stress"]
    return {"seed": seed, "suppliers": len(r["risk"]), "high_risk": int((r["risk"]["risk_band"] == "high").sum()),
            "factory_4wk_tl_m": r["factory"]["TTR 4 wk"], "worst_supplier_8wk_tl_m": st["lost margin TL m (TTR 8 wk)"].max(),
            "suppliers_with_loss": int((st["lost margin TL m (TTR 8 wk)"] > 0).sum()),
            "best_action": m.iloc[0]["action"] if len(m) else "none needed",
            "worst_region": r["regions"].iloc[0]["earthquake region"],
            "kg_co2_per_tonne": c.iloc[0]["kg CO2e per tonne delivered"],
            "trucks": c.iloc[1]["change vs today %"], "rail": c.iloc[2]["change vs today %"], "both": c.iloc[3]["change vs today %"]}


if __name__ == "__main__":
    with ProcessPoolExecutor() as e:
        t = pd.DataFrame(e.map(one, range(1, 41)))
    t.to_csv(HERE / "robustness.csv", index=False)
    print(t.describe(percentiles=[.1, .5, .9]).round(2).to_string())
    for c in ("best_action", "worst_region"):
        print(t[c].value_counts())
