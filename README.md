# Business Performance Intelligence System

## Project overview
A retail analytics pipeline that cleans raw files, loads SQLite, runs SQL analysis, segments customers, forecasts the next quarter and feeds a seven-page Power BI report, Excel and PDF outputs.

> **Data notice.** Dashboard pages 1-6, the Excel summary and most reports use **SYNTHETIC** data about a fictional retailer. Nothing from them is a finding about a real company.
> Page 7 and the sections marked **REAL** use public data: UCI Online Retail II. The two are never combined.

## Business problem
Retail management wants to know which products make the most profit, which regions underperform, which customers bring the most revenue, how sales are moving and what next quarter may bring.

## Project objectives
- Find the most and least profitable products and the regions behind target
- Group customers by how recently, how often and how much they buy
- Forecast next quarter's revenue and test the forecast against a simple baseline
- Report every data-cleaning rule with the number of rows it changed

## Main features
- One command from raw files to reports
- Seven report pages: executive, sales, products, customers, regions, forecast, and the REAL case study
- KPI switch, previous month and year, year-to-date and running totals
- Customer segmentation with a justified cluster count
- Forecast tested on unseen months against a simple baseline
- [Business insights report (PDF)](reports/business_insights_report.pdf), [Excel summary](reports/business_summary.xlsx), [data-quality report](reports/data_quality.md)
- 37 KPIs verified three ways: [KPI_VERIFICATION](documentation/KPI_VERIFICATION.md)

## Technology stack
SQL (SQLite), Python (pandas, NumPy, scikit-learn, statsmodels, matplotlib, ReportLab, openpyxl), Power BI (PBIP, TMDL, PBIR), DAX, Power Query, Excel.

## Technical architecture
```mermaid
flowchart LR
  G[generate_data.py<br>SYNTHETIC] --> R[(raw CSV and Excel<br>with deliberate errors)]
  U[UCI Online Retail II<br>REAL] --> C
  R --> C[Pandas cleaning<br>and validation]
  C --> DB[(SQLite)]
  DB --> Q[SQL analysis]
  DB --> K[K-means segments]
  DB --> F[Holt-Winters forecast]
  Q --> O[PDF, Excel,<br>data-quality report]
  K --> CSV[processed CSVs]
  F --> CSV
  C --> CSV
  CSV --> PQ[Power Query] --> M[Star schema + DAX] --> P[Power BI, 7 pages]
```

## Data sources
| Data | Type | Source and terms |
|---|---|---|
| Retail sales, customers, products, orders, regions, marketing, targets | SYNTHETIC | `src/generate_data.py`, fixed seed |
| Online retail transactions, 2009-2011 | REAL | Chen, D. (2012). Online Retail II. UCI Machine Learning Repository. [doi:10.24432/C5CG6D](https://doi.org/10.24432/C5CG6D), CC BY 4.0. Changes: cleaned and aggregated. |

## Methodology
1. **Cleaning:** pandas rules remove duplicates and unusable rows and record each change in the data-quality report.
2. **Analysis:** named SQL queries on SQLite cover sales, products, regions, marketing, targets and cohorts.
3. **Segmentation:** K-means on log-scaled, standardised recency, frequency and monetary value (synthetic data), with four clusters chosen from the silhouette scores for three to six. Rule-based RFM scores are used on the real data.
4. **Forecast:** Holt-Winters is compared with "same month last year" on six held-out months.
5. **Reporting:** the cleaned and aggregated tables feed Power BI, Excel and PDF.

## Screenshots
![Executive summary](screenshots/1_executive_summary.png)
![Real case study](screenshots/7_real_uci_case_study.png)
![Sales](screenshots/2_sales_analytics.png)
![Products](screenshots/3_product_analytics.png)
![Customers](screenshots/4_customer_analytics.png)
![Regions](screenshots/5_regional_analytics.png)
![Forecasting](screenshots/6_forecasting_insights.png)

## Installation (Windows)
Needs Python 3.10+, Git, internet for the first run, and Power BI Desktop for the dashboard.

```powershell
git clone https://github.com/sharmeel33-source/business-performance-intelligence.git
cd business-performance-intelligence
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## How to run
**Quickest look:** download [`dashboard/BusinessPerformance.pbix`](dashboard/BusinessPerformance.pbix) and open it in Power BI Desktop. It already holds the data, so nothing needs to be set up or refreshed.

```powershell
.venv\Scripts\python src\run_pipeline.py     # downloads UCI (about 45 MB) once, then takes a few minutes
.venv\Scripts\python src\build_notebook.py   # re-runs notebooks\eda.ipynb
```

Dashboard:
1. Open `dashboard\BusinessPerformance.pbip` in Power BI Desktop.
2. **Home > Transform data (arrow) > Edit parameters** and set `DataFolder` to the full path of this repo's `data` folder.
3. Select **Apply changes**, then **Refresh**.

## Testing and validation
```powershell
.venv\Scripts\python src\verify.py           # KPI verification
.venv\Scripts\python -m pytest -q
```

- Automated tests cover cleaning, customer features, forecasting, repeatable data generation, and the SQL and DAX results.
- [37 KPIs](documentation/KPI_VERIFICATION.md) are compared across Python, SQL and DAX. The DAX values are run with `tests\dax\run_dax_tests.ps1` while the report is open in Power BI Desktop.

## Results and outputs
### Key findings: SYNTHETIC
The patterns were built into the simulation; they show what the system can reveal.
- January to November 2026: revenue **3.59M USD** (+3.3% on the same days of 2025), net profit 792K, net margin 22.1%.
- **Northeast** reached 86.1% and Canada 89.6% of target in the latest 12 months; Midwest (103.7%) and Southeast (102.2%) beat it.
- **Electronics** brought 36.2% of gross profit but had the lowest margin, 20.7%.
- The "active, high spend" cluster is 14.9% of customers and 44.5% of revenue.
- Next quarter (Dec 2026 - Feb 2027) forecast: **1.04M USD**. Test error 4.9% against 6.0% for the baseline.

### Key findings: REAL (UCI, GBP)
- 19.6M GBP revenue from 39,516 invoices; 5,852 identified customers.
- **Champions** (1,464 customers) bring **69.0%** of identified-customer revenue.
- 23.0% of customers buy again the month after their first purchase month; 22.4% are active 12 months later.
- The United Kingdom is 85.5% of revenue.

### Outputs
- Power BI project in `dashboard/`
- [Business insights report (PDF)](reports/business_insights_report.pdf)
- [Excel summary](reports/business_summary.xlsx)
- [Data-quality report](reports/data_quality.md)

## Documentation
[Technical guide](documentation/TECHNICAL_GUIDE.md) · [Data dictionary](documentation/DATA_DICTIONARY.md) · [Decisions](documentation/DECISIONS.md) · [KPI verification](documentation/KPI_VERIFICATION.md) · [EDA notebook](notebooks/eda.ipynb)

## Limitations
- Synthetic findings are not evidence about any real business.
- The forecast was tested on one 6-month window that does not include December, the peak month. The same window was used to choose between Holt-Winters and the baseline, so 4.9% is likely a little optimistic. The range is 1.96 times the typical fitting error, not a statistical prediction interval.
- The customer clusters overlap: the silhouette score is 0.38 with four clusters. Treat them as a useful grouping, not as natural classes.
- REAL revenue is gross: cancelled lines and returns are removed, not netted against the original sale. Exact duplicate rows are treated as errors, although some may be real repeat scans.
- The recommendation text on page 6 is fixed when the report is generated and does not react to filters.
- Net profit covers product cost and marketing only, and is blank when filtered by product or customer.
- Lifetime value is historical profit, not a prediction.
- In the REAL data, the first cohort (December 2009) includes customers who already bought before the data starts, and lines without a customer ID cannot be used for customer analysis.
- The slicers and the KPI switch were exercised in Power BI Desktop 2.161 by an automated script. The owner has also checked the loaded report by hand. The report has not been published to the Power BI service. This project has no drill-through.

## Project ownership
Owner and maintainer: Mohammed Sharmeel
