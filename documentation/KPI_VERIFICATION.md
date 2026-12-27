# KPI verification

Expected values: plain Python loops over the simulation truth (SYNTHETIC) or over the UCI rows (REAL). SQL: `data/processed/business.db`. DAX: `tests/dax/run_dax_tests.ps1` run against the model refreshed in Power BI Desktop. Rows starting with REAL use real data; all others are SYNTHETIC.

| KPI | Definition | Expected | SQL | DAX | Result |
|---|---|---|---|---|---|
| Revenue 2025 | Delivered and shipped revenue after discount | 3,956,360.9345 | 3,956,360.9345 | 3,956,360.9345 | PASS |
| COGS 2025 | Quantity x cost of sold lines | 2,814,740.05 | 2,814,740.05 | 2,814,740.05 | PASS |
| Gross profit 2025 | Revenue - COGS | 1,141,620.8845 | 1,141,620.8845 | 1,141,620.8845 | PASS |
| Gross margin 2025 | Gross profit / revenue | 0.288553 | 0.288553 | 0.288553 | PASS |
| Marketing spend 2025 | Campaign spend | 269,241.05 | 269,241.05 | 269,241.05 | PASS |
| Net profit 2025 | Gross profit - marketing spend | 872,379.8345 | 872,379.8345 | 872,379.8345 | PASS |
| Net margin 2025 | Net profit / revenue | 0.220501 | 0.220501 | 0.220501 | PASS |
| Orders 2025 | Distinct orders with a sale | 7,533 | 7,533 | 7,533 | PASS |
| Average order value 2025 | Revenue / orders | 525.203894 | 525.203894 | 525.203894 | PASS |
| Units 2025 | Units sold | 41,607 | 41,607 | 41,607 | PASS |
| Return rate 2025 | Returned lines / all lines | 0.042246 | 0.042246 | 0.042246 | PASS |
| Average delivery days 2025 | Order to delivery, per delivered line | 3.540936 | 3.540936 | 3.540936 | PASS |
| Customers 2025 | Distinct buying customers | 1,498 | 1,498 | 1,498 | PASS |
| Repeat customers 2025 | Two or more orders in the year | 1,104 | 1,104 | 1,104 | PASS |
| Repeat rate 2025 | Repeat / buying customers | 0.736983 | 0.736983 | 0.736983 | PASS |
| Retention 2025 | 2024 customers who bought again in 2025 | 0.613323 | 0.613323 | 0.613323 | PASS |
| Average lifetime gross profit | All-time gross profit per customer | 1,439.705566 | 1,439.705566 | 1,439.705566 | PASS |
| Revenue previous year, 2026 to date | Same days in 2025 | 3,474,287.711 | 3,474,287.711 | 3,474,287.711 | PASS |
| Revenue YoY 2026 to date | Growth on the same days | 0.032852 | 0.032852 | 0.032852 | PASS |
| Revenue MoM Nov 2026 | Nov against Oct | 0.136317 | 0.136317 | 0.136317 | PASS |
| Revenue YTD June 2026 | January to June 2026 | 1,744,503.39 | 1,744,503.39 | 1,744,503.39 | PASS |
| Running total to end 2024 | All revenue up to 31 Dec 2024 | 6,961,961.3995 | 6,961,961.3995 | 6,961,961.3995 | PASS |
| Electronics revenue 2025 | Category filter | 1,975,392.8315 | 1,975,392.8315 | 1,975,392.8315 | PASS |
| Electronics share of gross profit 2025 | Category / all products | 0.357052 | 0.357052 | 0.357052 | PASS |
| Best product gross profit 2025 | Highest single product | 67,543.0795 | 67,543.0795 | 67,543.0795 | PASS |
| Target to date 2026 | Targets of months that have happened | 3,737,000 | 3,737,000 | 3,737,000 | PASS |
| Northeast attainment 2026 | Revenue / target to date | 0.84541 | 0.84541 | 0.84541 | PASS |
| Cost per conversion 2025 | Spend / conversions | 34.254587 | 34.254587 | 34.254587 | PASS |
| Next quarter forecast | Sum of the three forecast months | 1,039,916.340047 | 1,039,916.340047 | 1,039,916.340047 | PASS |
| Forecast error (6 test months) | Mean absolute percentage error | 0.049325 | 0.049325 | 0.049325 | PASS |
| Baseline error (6 test months) | Same month last year | 0.060367 | 0.060367 | 0.060367 | PASS |
| REAL revenue (GBP) | Valid product lines | 19,642,692.15 | 19,642,692.15 | 19,642,692.15 | PASS |
| REAL invoices | Valid invoices | 39,516 | 39,516 | 39,516 | PASS |
| REAL identified customers | Distinct customer IDs | 5,852 | 5,852 | 5,852 | PASS |
| REAL average invoice | Revenue / invoices | 497.081996 | 497.081996 | 497.081996 | PASS |
| REAL 1-month retention | Back one month after first purchase month | 0.230426 | 0.230426 | 0.230426 | PASS |
| REAL 12-month retention | Back twelve months after first purchase month | 0.22387 | 0.22387 | 0.22387 | PASS |

37 KPIs, 0 failures, 37 with a DAX result.
