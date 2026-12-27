import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import network as N  # noqa: E402
import resilience as R  # noqa: E402


@pytest.fixture(scope="module")
def r():
    return R.run_all()


def test_ahp_weights_are_consistent(r):
    assert r["consistency_ratio"] < 0.1
    assert abs(r["weights"].sum() - 1) < 2e-3
    assert R.ahp_weights(np.ones((5, 5)))[0].tolist() == pytest.approx([.2] * 5)


def test_longer_outages_cost_more(r):
    f, s = r["factory"], r["stress"]
    assert f["TTR 8 wk"] > f["TTR 4 wk"] > f["TTR 2 wk"]
    assert (s["lost margin TL m (TTR 8 wk)"] >= s["lost margin TL m (TTR 4 wk)"]).all()


def test_an_earthquake_in_marmara_stops_the_factory(r):
    t = r["regions"].set_index("earthquake region")
    m = t[t["factory hit"]]
    assert len(m) == 1 and m.index[0].startswith("Marmara")
    assert m["lost margin TL m"].iloc[0] >= r["factory"]["TTR 8 wk"]


def test_actions_reduce_the_loss(r):
    assert (r["mitigations"]["lost margin avoided TL m (one event)"] >= 0).all()


def test_carbon_options_reduce_emissions(r):
    c = r["carbon"]["change vs today %"]
    assert (c.iloc[1:] < 0).all() and c.iloc[3] == c.min()


def test_supplier_cities_are_not_sales_regions():
    assert len(N.make_network(seed=1)["regions"]) == 15
    assert "Hatay" in N.ALL_CITIES and "Hatay" not in N.CITIES


def test_own_supplier_list_and_lanes(r):
    s = R.suppliers_from_table(pd.read_csv(HERE / "templates/suppliers.csv"))
    x = R.run_all(net={**r["net"], "weekly_revenue_tl_m": 100}, suppliers=s)
    assert len(x["risk"]) == 3
    assert x["factory"]["TTR 8 wk"] == pytest.approx((8 - 1.5) * 100 * .35, abs=.1)
    lanes = R.lanes_carbon(pd.read_csv(HERE / "templates/lanes.csv"))
    assert (lanes["if 34-40t trucks"] < lanes["kg CO2e/wk"]).all()


def test_turkish_supplier_columns():
    s = R.suppliers_from_table(pd.DataFrame({"Tedarikçi": ["A", "B"], "Malzeme": ["Koli", "Koli"], "Şehir": ["İzmir", "Konya"], "Harcama": ["12,5", "8,0"]}))
    assert s["city"].tolist() == ["Izmir", "Konya"] and s["spend_tl_m"].tolist() == [12.5, 8.0]


def test_app_pages():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(HERE / "app.py"), default_timeout=120).run()
    assert not at.exception and not at.error
    at.sidebar.slider[0].set_value(12).run()
    assert not at.exception and not at.error
    at.sidebar.radio[0].set_value("Evidence").run()
    assert not at.exception and at.title[0].value == "Does it hold up?"
