# Supply Chain Resilience Lab

One bought item goes missing. Which products stop, and what does it cost to be ready? The app answers this for 26 real supply chains, from detergents and food to aircraft engines.

![Risk against spend](screenshots/risk.png)

## Results on real data

| Question | Result |
|---|---|
| Which item is the most dangerous in the detergent chain? | One item with a unit cost of **$0.54** is needed by **all 56 products** |
| What does a 20-day outage of it stop? | **$7.3 million** of product, valued at cost, if none is in stock |
| What does protection cost? | Ten working days of stock cost about **$54,000 a year** to hold |
| Is this normal? | In **23 of 26 chains**, an item with less than 5% of the spend can stop at least half of the product value |
| Where should a company start? | Protecting items by risk per money covers 80% of the risk for a median **34%** of the full cost. Starting with the largest spend needs **97%** |

## How it works

1. The data describes every stage of a chain: its cost, its demand and its links.
2. The model follows each bought item to all products that need it. Their daily value is the exposure of that item.
3. Extra stock is the protection. Its yearly cost is its value times the holding cost (25%, adjustable).
4. **Check:** the unit cost calculated for each chain must match the figure published in the paper within 1%. This holds for 35 of 38 chains; the other three are left out.

There is also a page for your own supplier list: risk score (AHP), outage test, earthquake regions, actions, and CO₂ for transport lanes.

## Run it

```bash
git clone https://github.com/berkanhosgul/supply-chain-resilience
cd supply-chain-resilience
pip install -r requirements.txt
streamlit run app.py
```

Tests: `pip install pytest && python -m pytest tests`

## Data

Sean P. Willems, *Data Set: Real-World Multiechelon Supply Chains Used for Inventory Optimization*, Manufacturing & Service Operations Management 10(1), 2008, 19–23, [doi.org/10.1287/msom.1070.0176](https://doi.org/10.1287/msom.1070.0176).

The 38 chains were used in practice. The author hid the names and changed each cost, time and demand figure by up to 20% to protect the companies. The original workbook is not included here. `results/` holds the calculated results, and `evidence/build_items.py` rebuilds them.

## Limits

- The data shows no second source, stock level or selling price. The model assumes one source per item, takes stock as your input, and values products at cost.
- The chains are from before 2008.
- Every item is treated as equally likely to fail, because the data has no outage history.
- The earthquake scale and cost rates on the supplier page are rough guides, not official figures.

## How it was built

I chose the problems, the data and the tests. The code was written together with Claude (Anthropic) and checked with the automated tests in `tests/`.

Aziz Berkan Hoşgül, Industrial Engineering, Izmir University of Economics. [github.com/berkanhosgul](https://github.com/berkanhosgul)
