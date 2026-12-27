"""KPIs verified three ways: independent Python, SQL and DAX.

Each case: (name, definition, expected from plain Python, SQL, DAX expression).
"""
from __future__ import annotations

from datetime import date

import independent as ind

Y24, Y25, Y26 = ind.year(2024), ind.year(2025), ind.year(2026)
ALL = (date(2023, 1, 1), date(2026, 11, 30))
Y26TD = (date(2026, 1, 1), date(2026, 11, 30))
PY = (date(2025, 1, 1), date(2025, 11, 30))
NOV26, OCT26 = (date(2026, 11, 1), date(2026, 11, 30)), (date(2026, 10, 1), date(2026, 10, 31))
D25, D26 = "Dim_Date[Year] = 2025", "Dim_Date[Year] = 2026"


def w(window, column: str = "order_date") -> str:
    return f"{column} BETWEEN '{window[0]}' AND '{window[1]}'"


def s(expression: str, window, extra: str = "1=1") -> str:
    return f"SELECT {expression} FROM v_sales WHERE {w(window)} AND {extra}"


def spend(window) -> str:
    return f"(SELECT SUM(spend) FROM marketing WHERE {w(window, 'month')})"


def gp(window) -> str:
    return f"({s('SUM(gross_profit)', window)})"


def rev(window) -> str:
    return f"({s('SUM(revenue)', window)})"


def per_customer(window) -> str:
    return f"(SELECT customer_id, COUNT(DISTINCT order_id) AS n FROM v_sales WHERE {w(window)} GROUP BY customer_id)"


def net(window) -> float:
    return ind.total(window, "revenue") - ind.total(window, "cost") - ind.marketing(window, 2)


def lifetime_value() -> float:
    return (ind.total(ALL, "revenue") - ind.total(ALL, "cost")) / len(ind.buyers(ALL))


def delivery_days() -> float:
    values = [x["days"] for x in ind.lines(Y25, sale=False) if x["days"] is not None]
    return sum(values) / len(values)


def mape(column: str) -> str:
    return (f"SELECT AVG(ABS(actual - {column}) / actual) FROM forecast WHERE period_type = 'Test'")


def forecast_values(column: str) -> float:
    """MAPE with actuals taken from the independent monthly totals."""
    import pandas as pd

    rows = pd.read_csv(ind.ROOT / "data" / "processed" / "synthetic" / "forecast.csv")
    monthly = ind.monthly_revenue()
    test = rows[rows.period_type == "Test"]
    return sum(abs(monthly[m[:7]] - f) / monthly[m[:7]] for m, f in zip(test.month, test[column])) / len(test)


def next_quarter() -> float:
    import pandas as pd

    rows = pd.read_csv(ind.ROOT / "data" / "processed" / "synthetic" / "forecast.csv")
    return float(rows.forecast[rows.period_type == "Forecast"].sum())


def c(measure: str, *filters: str) -> str:
    return f"CALCULATE([{measure}], {', '.join(filters)})" if filters else f"[{measure}]"


CASES = [
    ("Revenue 2025", "Delivered and shipped revenue after discount", lambda: ind.total(Y25, "revenue"),
     s("SUM(revenue)", Y25), c("Revenue", D25)),
    ("COGS 2025", "Quantity x cost of sold lines", lambda: ind.total(Y25, "cost"), s("SUM(cost)", Y25), c("COGS", D25)),
    ("Gross profit 2025", "Revenue - COGS", lambda: ind.total(Y25, "revenue") - ind.total(Y25, "cost"),
     s("SUM(gross_profit)", Y25), c("Gross Profit", D25)),
    ("Gross margin 2025", "Gross profit / revenue",
     lambda: 1 - ind.total(Y25, "cost") / ind.total(Y25, "revenue"),
     s("SUM(gross_profit) / SUM(revenue)", Y25), c("Gross Margin %", D25)),
    ("Marketing spend 2025", "Campaign spend", lambda: ind.marketing(Y25, 2), f"SELECT {spend(Y25)}",
     c("Marketing Spend", D25)),
    ("Net profit 2025", "Gross profit - marketing spend", lambda: net(Y25), f"SELECT {gp(Y25)} - {spend(Y25)}",
     c("Net Profit", D25)),
    ("Net margin 2025", "Net profit / revenue", lambda: net(Y25) / ind.total(Y25, "revenue"),
     f"SELECT ({gp(Y25)} - {spend(Y25)}) / {rev(Y25)}", c("Net Margin %", D25)),
    ("Orders 2025", "Distinct orders with a sale", lambda: ind.orders(Y25), s("COUNT(DISTINCT order_id)", Y25),
     c("Orders", D25)),
    ("Average order value 2025", "Revenue / orders", lambda: ind.total(Y25, "revenue") / ind.orders(Y25),
     s("SUM(revenue) / COUNT(DISTINCT order_id)", Y25), c("Average Order Value", D25)),
    ("Units 2025", "Units sold", lambda: ind.total(Y25, "qty"), s("SUM(quantity)", Y25), c("Units", D25)),
    ("Return rate 2025", "Returned lines / all lines",
     lambda: sum(x["status"] == "Returned" for x in ind.lines(Y25, sale=False)) / len(ind.lines(Y25, sale=False)),
     f"SELECT AVG(o.status = 'Returned') FROM sales s JOIN orders o USING (order_id) WHERE {w(Y25, 'o.order_date')}",
     c("Return Rate %", D25)),
    ("Average delivery days 2025", "Order to delivery, per delivered line", delivery_days,
     f"""SELECT AVG(julianday(o.delivery_date) - julianday(o.order_date)) FROM sales s JOIN orders o USING (order_id)
         WHERE o.status = 'Delivered' AND o.delivery_date IS NOT NULL AND {w(Y25, 'o.order_date')}""",
     c("Avg Delivery Days", D25)),
    ("Customers 2025", "Distinct buying customers", lambda: len(ind.buyers(Y25)),
     s("COUNT(DISTINCT customer_id)", Y25), c("Customers", D25)),
    ("Repeat customers 2025", "Two or more orders in the year", lambda: ind.repeat_customers(Y25),
     f"SELECT COUNT(*) FROM {per_customer(Y25)} WHERE n >= 2", c("Repeat Customers", D25)),
    ("Repeat rate 2025", "Repeat / buying customers",
     lambda: ind.repeat_customers(Y25) / len(ind.buyers(Y25)),
     f"SELECT AVG(n >= 2) FROM {per_customer(Y25)}", c("Repeat Rate %", D25)),
    ("Retention 2025", "2024 customers who bought again in 2025",
     lambda: len(ind.buyers(Y24) & ind.buyers(Y25)) / len(ind.buyers(Y24)),
     f"""SELECT COUNT(b.customer_id) * 1.0 / COUNT(*) FROM
         (SELECT DISTINCT customer_id FROM v_sales WHERE {w(Y24)}) a LEFT JOIN
         (SELECT DISTINCT customer_id FROM v_sales WHERE {w(Y25)}) b USING (customer_id)""",
     c("Retention %", D25)),
    ("Average lifetime gross profit", "All-time gross profit per customer", lifetime_value,
     "SELECT SUM(gross_profit) / COUNT(DISTINCT customer_id) FROM v_sales", c("Avg Lifetime Value")),
    ("Revenue previous year, 2026 to date", "Same days in 2025", lambda: ind.total(PY, "revenue"),
     s("SUM(revenue)", PY), c("Revenue PY", D26)),
    ("Revenue YoY 2026 to date", "Growth on the same days",
     lambda: ind.total(Y26TD, "revenue") / ind.total(PY, "revenue") - 1,
     f"SELECT {rev(Y26TD)} / {rev(PY)} - 1", c("Revenue YoY %", D26)),
    ("Revenue MoM Nov 2026", "Nov against Oct",
     lambda: ind.total(NOV26, "revenue") / ind.total(OCT26, "revenue") - 1,
     f"SELECT {rev(NOV26)} / {rev(OCT26)} - 1", c("Revenue MoM %", 'Dim_Date[YearMonth] = "2026-11"')),
    ("Revenue YTD June 2026", "January to June 2026",
     lambda: ind.total((date(2026, 1, 1), date(2026, 6, 30)), "revenue"),
     s("SUM(revenue)", (date(2026, 1, 1), date(2026, 6, 30))),
     c("Revenue YTD", 'Dim_Date[YearMonth] = "2026-06"')),
    ("Running total to end 2024", "All revenue up to 31 Dec 2024",
     lambda: ind.total((date(2023, 1, 1), date(2024, 12, 31)), "revenue"),
     "SELECT SUM(revenue) FROM v_sales WHERE order_date <= '2024-12-31'",
     c("Revenue Running Total", "Dim_Date[Year] = 2024")),
    ("Electronics revenue 2025", "Category filter", lambda: ind.total(Y25, "revenue", category="Electronics"),
     s("SUM(revenue)", Y25, "category = 'Electronics'"),
     c("Revenue", D25, 'Dim_Product[category] = "Electronics"')),
    ("Electronics share of gross profit 2025", "Category / all products",
     lambda: (ind.total(Y25, "revenue", category="Electronics") - ind.total(Y25, "cost", category="Electronics"))
     / (ind.total(Y25, "revenue") - ind.total(Y25, "cost")),
     f"""SELECT ({s('SUM(gross_profit)', Y25, "category = 'Electronics'")}) / {gp(Y25)}""",
     c("Share of Gross Profit", D25, 'Dim_Product[category] = "Electronics"')),
    ("Best product gross profit 2025", "Highest single product",
     lambda: max(ind.profit_by_product(Y25).values()),
     f"SELECT SUM(gross_profit) FROM v_sales WHERE {w(Y25)} GROUP BY product_id ORDER BY 1 DESC LIMIT 1",
     f"CALCULATE(MAXX(ALL(Dim_Product[product_name]), [Gross Profit]), {D25})"),
    ("Target to date 2026", "Targets of months that have happened", lambda: ind.target(Y26TD),
     f"SELECT SUM(target_revenue) FROM targets WHERE {w(Y26TD, 'month')}", c("Actual to Date Target", D26)),
    ("Northeast attainment 2026", "Revenue / target to date",
     lambda: ind.total(Y26TD, "revenue", region="Northeast") / ind.target(Y26TD, "Northeast"),
     f"""SELECT (SELECT SUM(revenue) FROM v_sales WHERE {w(Y26TD)} AND region_id IN
             (SELECT region_id FROM regions WHERE sales_region = 'Northeast'))
         / (SELECT SUM(target_revenue) FROM targets WHERE {w(Y26TD, 'month')} AND region_id IN
             (SELECT region_id FROM regions WHERE sales_region = 'Northeast'))""",
     c("Target Attainment %", D26, 'Dim_Region[sales_region] = "Northeast"')),
    ("Cost per conversion 2025", "Spend / conversions", lambda: ind.marketing(Y25, 2) / ind.marketing(Y25, 3),
     f"SELECT SUM(spend) / SUM(conversions) FROM marketing WHERE {w(Y25, 'month')}", c("Cost per Conversion", D25)),
    ("Next quarter forecast", "Sum of the three forecast months", next_quarter,
     "SELECT SUM(forecast) FROM forecast WHERE period_type = 'Forecast'", c("Next Quarter Forecast")),
    ("Forecast error (6 test months)", "Mean absolute percentage error", lambda: forecast_values("forecast"),
     mape("forecast"), c("Forecast Error %")),
    ("Baseline error (6 test months)", "Same month last year", lambda: forecast_values("baseline"),
     mape("baseline"), c("Baseline Error %")),
    ("REAL revenue (GBP)", "Valid product lines", ind.real_revenue, "SELECT SUM(revenue) FROM real_invoice",
     c("Real Revenue")),
    ("REAL invoices", "Valid invoices", lambda: len(ind.real()), "SELECT COUNT(*) FROM real_invoice",
     c("Real Invoices")),
    ("REAL identified customers", "Distinct customer IDs", ind.real_customers,
     "SELECT COUNT(DISTINCT customer_id) FROM real_invoice", c("Real Customers")),
    ("REAL average invoice", "Revenue / invoices", lambda: ind.real_revenue() / len(ind.real()),
     "SELECT SUM(revenue) / COUNT(*) FROM real_invoice", c("Real Average Invoice")),
    ("REAL 1-month retention", "Back one month after first purchase month", lambda: ind.real_retention(1),
     "SELECT SUM(customers) * 1.0 / SUM(cohort_size) FROM real_cohort WHERE months_since = 1",
     c("Real Retention %", "Real_Cohort[months_since] = 1")),
    ("REAL 12-month retention", "Back twelve months after first purchase month", lambda: ind.real_retention(12),
     "SELECT SUM(customers) * 1.0 / SUM(cohort_size) FROM real_cohort WHERE months_since = 12",
     c("Real Retention %", "Real_Cohort[months_since] = 12")),
]
