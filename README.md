# Supply Chain Resilience Lab

What happens when a supplier, a whole region or the factory stops? And how much CO₂ does greener transport save? The app tests a supply network, ranks the actions that protect it, and compares transport options.

![Stress test](screenshots/stress-test.png)

## Results on 40 synthetic networks

| Question | Result |
|---|---|
| What does a four-week factory stop cost? | Median **TL 119 million** lost margin; 107 to 140 for 8 of 10 networks |
| Which action protects the most per lira? | **Four extra weeks of stock** for one critical material, in all 40 networks |
| How much CO₂ per tonne can transport save? | **24% less** with fuller trucks and 80% rail to Ankara (trucks alone 12%, rail alone 16%) |

These numbers come from made-up suppliers and costs. They show how the method behaves, not the risk of a real company.

## How it works

1. **Risk score:** earthquake hazard, single sourcing, finances, lead time and imports, weighted with AHP and checked for consistency.
2. **Stress test:** time to survive against time to recover, after Simchi-Levi. Margin is lost when stock runs out before the outage ends.
3. **Actions:** extra buffer stock, a second supplier or a local supplier, with yearly cost against margin protected.
4. **Carbon:** tonne-kilometres multiplied by GLEC Framework emission factors.

You can change the outage length, stock level, rail share and risk weights, or upload your own supplier list.

## Run it

```bash
git clone https://github.com/berkanhosgul/supply-chain-resilience
cd supply-chain-resilience
pip install -r requirements.txt
streamlit run app.py
```

Tests: `pip install pytest && python -m pytest tests`

## Data

Suppliers, spend, costs and demand are synthetic. The 1 to 5 earthquake scale is illustrative; use the official AFAD hazard map for real work. Road and rail emission factors are GLEC Framework defaults; the sea factor is an assumption. `evidence/robustness.py` repeats the 40 networks.

## Limits

- Sales lost to one outage are counted once. The app does not estimate how likely an outage is.
- A regional earthquake that includes the factory assumes the factory is out as long as the suppliers.
- Rail cost and capacity on the Kocaeli to Ankara line are assumptions.

## How it was built

I chose the problems, the data and the tests. The code was written together with Claude (Anthropic) and checked with the automated tests in `tests/`.

Aziz Berkan Hoşgül, Industrial Engineering, Izmir University of Economics. [github.com/berkanhosgul](https://github.com/berkanhosgul)
