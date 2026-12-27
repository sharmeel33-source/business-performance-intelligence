"""Create and execute notebooks/eda.ipynb from the cleaned SQLite database.

Run after run_pipeline.py:  python src/build_notebook.py
"""
from __future__ import annotations

import sys

import nbformat
from nbclient import NotebookClient
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

from run_pipeline import DB, ROOT

CELLS = [
    ("md", "# Exploratory data analysis\n\n**SYNTHETIC** data (fictional retailer) in sections 1-5. "
           "**REAL** UCI Online Retail II data in section 6. The two are never combined."),
    ("code", "import sqlite3\nimport sys\nimport pandas as pd\nimport numpy as np\nimport matplotlib.pyplot as plt\n"
             "sys.path.insert(0, '../src')\nimport analytics\n\n"
             "db = sqlite3.connect('../data/processed/business.db')\n"
             "sales = pd.read_sql('SELECT * FROM v_sales', db, parse_dates=['order_date'])\nsales.shape"),
    ("md", "## 1. What is in the data (SYNTHETIC)"),
    ("code", "sales[['quantity', 'revenue', 'gross_profit']].describe().round(2)"),
    ("code", "quality = pd.read_csv('../reports/data_quality.csv')\nquality[quality.dataset == 'SYNTHETIC']"),
    ("md", "## 2. Seasonality\nNovember and December are the peak months, so a forecast must model the season."),
    ("code", "monthly = sales.groupby(sales.order_date.dt.to_period('M')).revenue.sum()\n"
             "monthly.plot(figsize=(10, 3), title='Monthly revenue (SYNTHETIC, USD)')\nplt.show()"),
    ("code", "by_month = monthly.groupby(monthly.index.month).mean()\n(by_month / by_month.mean()).round(2)"),
    ("md", "## 3. Where profit comes from"),
    ("code", "cat = sales.groupby('category')[['revenue', 'gross_profit']].sum()\n"
             "cat['margin'] = cat.gross_profit / cat.revenue\ncat.sort_values('gross_profit', ascending=False).round(3)"),
    ("code", "product = sales.groupby('product_name').gross_profit.sum().sort_values(ascending=False)\n"
             "print('Share of gross profit from the best 20 products:', round(product.head(20).sum() / product.sum(), 3))"),
    ("md", "## 4. Customer segmentation with K-means\nFeatures: recency, frequency, monetary value; "
           "log-scaled (all three are skewed) and standardised."),
    ("code", "features = analytics.customer_features(sales, sales.order_date.max() + pd.Timedelta(days=1))\n"
             "segments, scores, k = analytics.segment_customers(features)\nscores.round(3)"),
    ("code", "fig, axes = plt.subplots(1, 2, figsize=(10, 3))\n"
             "axes[0].plot(scores.k, scores.inertia, marker='o'); axes[0].set_title('Inertia (elbow)')\n"
             "axes[1].plot(scores.k, scores.silhouette, marker='o'); axes[1].set_title('Silhouette')\nplt.show()"),
    ("md", "Two clusters have the highest silhouette, but they only split customers into 'more' and 'less'. "
           "Among 3 to 6 clusters, **4** has the best silhouette and each group needs a different action."),
    ("code", "segments.groupby('cluster_name')[['recency_days', 'frequency', 'monetary']].median().round(1)"),
    ("md", "## 5. Forecast test\nThe last 6 months are hidden from the model, then compared with a simple baseline."),
    ("code", "series = sales.groupby(sales.order_date.dt.to_period('M').dt.to_timestamp()).revenue.sum()\n"
             "series.index.freq = 'MS'\nforecast, result = analytics.forecast(series)\nresult"),
    ("code", "forecast.tail(9)[['month', 'actual', 'forecast', 'baseline', 'lower', 'upper', 'period_type']].round(0)"),
    ("md", "December, the hardest month, is not in the 6 test months, so the real error for a December "
           "forecast may be larger than shown."),
    ("md", "## 6. REAL data: UCI Online Retail II"),
    ("code", "quality[quality.dataset == 'REAL']"),
    ("code", "real = pd.read_sql('SELECT * FROM real_invoice', db)\n"
             "print('Share of revenue outside the UK:', round(1 - real[real.country == 'United Kingdom'].revenue.sum() / real.revenue.sum(), 3))\n"
             "real.revenue.describe().round(2)"),
    ("md", "The mean invoice is far above the median: a few very large (wholesale) orders drive revenue."),
]


def main() -> int:
    """Command-line entry point."""
    if not DB.exists():
        print("Run python src/run_pipeline.py first")
        return 1
    notebook = new_notebook(cells=[new_markdown_cell(t) if kind == "md" else new_code_cell(t) for kind, t in CELLS])
    for number, cell in enumerate(notebook.cells):
        cell["id"] = f"cell-{number}"
    notebook.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    folder = ROOT / "notebooks"
    folder.mkdir(exist_ok=True)
    NotebookClient(notebook, timeout=300, resources={"metadata": {"path": str(folder)}}).execute()
    nbformat.write(notebook, folder / "eda.ipynb")
    print("Executed notebooks/eda.ipynb")
    return 0


if __name__ == "__main__":
    sys.exit(main())
