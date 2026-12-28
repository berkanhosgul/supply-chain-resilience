import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE / "evidence")]
import exposure as E  # noqa: E402
import suppliers as R  # noqa: E402
from build_items import chain  # noqa: E402

CHAINS, ITEMS = E.load()


def test_a_small_chain_by_hand():
    # items A ($1) and B ($2) make product X; B alone makes product Y; assembly adds $1
    stages = pd.DataFrame({"Stage Name": ["A", "B", "X", "Y"], "stageCost": [1, 2, 1, 1], "stageClassification": ["Part", "Part", "Manuf", "Manuf"],
                           "avgDemand": [np.nan, np.nan, 10, 20]})
    d, value, unit, products, _ = chain(stages, pd.DataFrame({"a": ["A", "B", "B"], "b": ["X", "X", "Y"]}))
    d = d.set_index("item")
    assert value == 10 * 4 + 20 * 3 and products == 2
    assert d.loc["B", "exposure"] == 1 and d.loc["A", "exposure"] == pytest.approx(40 / 100)
    assert d.loc["B", "spend_day"] == 60 and d.loc["A", "spend_day"] == 10


def test_unit_costs_match_the_paper():
    ok = pd.read_csv(HERE / "results/chains.csv").query("cost_check == 'ok'")
    assert len(ok) == 35
    assert ((ok["unit_cost"] / ok["unit_cost_published"] - 1).abs() < .01).all()


def test_items_are_consistent():
    assert ITEMS["exposure"].between(0, 1.00001).all() and len(CHAINS) == 26
    assert ITEMS.groupby("chain")["spend_share"].sum().sub(1).abs().max() < 1e-3


def test_detergent_chain():
    top = ITEMS[ITEMS["chain"] == 15].iloc[0]
    assert (top["products"], top["unit_cost"], top["exposure"]) == (56, .54, 1)


def test_stock_reduces_the_loss():
    d = ITEMS[ITEMS["chain"] == 15]
    a, b, c = (E.outage(d, 1000, 20, s)["value stopped"].sum() for s in (0, 10, 20))
    assert a == pytest.approx(2 * b) and c == 0


def test_better_order_never_costs_more():
    s = E.summary()
    assert (s["smart order"] <= s["largest spend first"] + 1e-9).all()
    p = E.plan(ITEMS[ITEMS["chain"] == 15], "exposure per money")
    assert p["covered"].iloc[-1] == pytest.approx(1) and p["cost share"].iloc[-1] == pytest.approx(1)


def test_ranking_survives_unequal_failure_rates():
    import json
    r = json.loads((HERE / "results/robustness.json").read_text())
    assert len(r["cases"]) == 6
    for c in r["cases"].values():
        rule, spend, best = (c[k]["covered with 25% of the cost"] for k in ("exposure per money", "largest spend first", "best possible, failure rates known"))
        assert best >= rule - .01 and rule > 4 * spend


def test_budget_is_respected():
    import robustness as B
    risk, cost = np.array([[5., 4., 1.]]), np.array([5., 1., 1.])
    assert B.covered(risk, cost, -risk[0] / cost, .3)[0] == pytest.approx(.5)       # 2.1 to spend: the two small items
    assert B.cost_share(risk, cost, -risk[0] / cost, .4)[0] == pytest.approx(1 / 7)


def test_ahp():
    w, cr = R.ahp_weights()
    assert cr < .1 and w.sum() == pytest.approx(1, abs=2e-3)


def test_own_supplier_list_and_lanes():
    s = R.suppliers_from_table(pd.read_csv(HERE / "templates/suppliers.csv"))
    t = R.stress_test(s, 100, (4, 16))
    assert len(s) == 3 and (t["lost margin TL m (TTR 16 wk)"] >= t["lost margin TL m (TTR 4 wk)"]).all()
    assert (R.mitigations(s, 100, 16)["lost margin avoided TL m (one event)"] >= 0).all()
    assert len(R.region_table(s, 100, 16)) == len(R.REGIONS)
    lanes = R.lanes_carbon(pd.read_csv(HERE / "templates/lanes.csv"))
    assert (lanes["if 34-40t trucks"] < lanes["kg CO2e/wk"]).all()


def test_turkish_supplier_columns():
    s = R.suppliers_from_table(pd.DataFrame({"Tedarikçi": ["A", "B"], "Malzeme": ["Koli", "Koli"], "Şehir": ["İzmir", "Konya"], "Harcama": ["12,5", "8,0"]}))
    assert s["city"].tolist() == ["Izmir", "Konya"] and s["spend_tl_m"].tolist() == [12.5, 8.0]


@pytest.mark.parametrize("page", ["Real supply chains", "All 26 chains", "My supplier list"])
def test_app(page):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(HERE / "app.py"), default_timeout=120).run()
    at.sidebar.radio[0].set_value(page).run()
    assert not at.exception and not at.error
