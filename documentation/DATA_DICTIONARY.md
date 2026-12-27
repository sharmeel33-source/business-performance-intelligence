# Data dictionary

## SYNTHETIC (fictional retailer, Jan 2023 - Nov 2026, USD)
Raw files in `data/raw/synthetic`, cleaned files in `data/processed/synthetic`, SQLite tables of the same names.

| Table | Column | Meaning |
|---|---|---|
| sales | transaction_id | One sales line |
| sales | order_id, product_id | Links to orders and products |
| sales | quantity | Units (must be above zero) |
| sales | discount | 0, 0.05, 0.10 or 0.20 |
| orders | order_id, customer_id | Order and buyer |
| orders | order_date, delivery_date | Delivery is blank for cancelled or not yet delivered orders |
| orders | status | Delivered, Shipped, Returned, Cancelled |
| customers | customer_id, state, segment | Segment: Consumer, Small Business, Corporate |
| customers | region_id, cluster_name | Added by the pipeline |
| products | product_id, product_name, category, cost, price | Unit cost and list price |
| regions | region_id, country, state, sales_region | State to sales region |
| marketing | campaign_id, month, region_id, channel, spend, conversions | One row per month, region and channel |
| targets | month, region_id, target_revenue | Monthly revenue target |
| forecast | month, actual, forecast, baseline, lower, upper, period_type | History, Test or Forecast |

## REAL (UCI Online Retail II, Dec 2009 - Dec 2011, GBP)
Source: Chen, D. (2012). Online Retail II. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D. Licence CC BY 4.0.
Original columns used: Invoice, StockCode, Quantity, InvoiceDate, Price, Customer ID, Country.
The data published here is aggregated from those rows (changes: cleaning and aggregation).

| Table | Columns |
|---|---|
| real_invoice | invoice, invoice_date, customer_id (blank if unknown), country, items, revenue |
| real_rfm | customer_id (the anonymous number in the source), recency_days, frequency, monetary, r, f, m, segment |
| real_cohort | cohort_month, months_since, customers, cohort_size, retention |

## Transformations
Synthetic: duplicates removed; category and segment spelling standardised; dates read as yyyy-mm-dd or dd/mm/yyyy, impossible dates removed with their lines; delivery before order blanked; missing or non-positive quantity removed; missing state becomes Unknown.

Real: two yearly sheets appended; exact duplicates, cancellations (invoice starts with C), zero or negative quantity or price, and codes that are not products (not starting with five digits) removed; lines without a customer ID kept for sales totals only. Row counts: `reports/data_quality.md`.

RFM segments use quintile scores (5 is best): Champions r>=4 and f>=4; Loyal r>=3 and f>=3; Recent r>=4; At risk r<=2 and f>=3; Hibernating the rest.
