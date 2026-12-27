-- Analysis queries. "Latest 12 months" = 2025-12-01 to 2026-11-30 (SYNTHETIC).
-- Queries named real_* use REAL UCI data only (no costs, so no profit).

-- name: annual_summary
-- Question: how are revenue, profit and margin moving year on year? (2026 = Jan-Nov)
WITH sales_year AS (
    SELECT substr(year_month, 1, 4) AS year, SUM(revenue) AS revenue, SUM(gross_profit) AS gross_profit,
           COUNT(DISTINCT order_id) AS orders
    FROM v_sales GROUP BY 1
),
spend AS (SELECT substr(month, 1, 4) AS year, SUM(spend) AS marketing FROM marketing GROUP BY 1)
SELECT s.year, ROUND(s.revenue, 2) AS revenue, ROUND(s.gross_profit, 2) AS gross_profit,
       ROUND(m.marketing, 2) AS marketing_spend,
       ROUND(s.gross_profit - m.marketing, 2) AS net_profit,
       ROUND(100 * (s.gross_profit - m.marketing) / s.revenue, 2) AS net_margin_pct,
       s.orders, ROUND(s.revenue / s.orders, 2) AS avg_order_value
FROM sales_year s INNER JOIN spend m ON m.year = s.year ORDER BY s.year;

-- name: monthly_growth
-- Question: how are sales moving month to month and against last year?
WITH monthly AS (SELECT year_month, SUM(revenue) AS revenue FROM v_sales GROUP BY year_month)
SELECT year_month, ROUND(revenue, 2) AS revenue,
       ROUND(100 * (revenue / LAG(revenue) OVER w - 1), 2) AS mom_pct,
       ROUND(100 * (revenue / LAG(revenue, 12) OVER w - 1), 2) AS yoy_pct,
       ROUND(SUM(revenue) OVER (PARTITION BY substr(year_month, 1, 4) ORDER BY year_month), 2) AS year_to_date,
       ROUND(100 * (LEAD(revenue) OVER w / revenue - 1), 2) AS next_month_change_pct
FROM monthly
WINDOW w AS (ORDER BY year_month)
ORDER BY year_month;

-- name: top_and_low_products
-- Question: which products make the most and least gross profit (latest 12 months)?
WITH profit AS (
    SELECT p.product_id, p.product_name, p.category,
           COALESCE(SUM(v.revenue), 0) AS revenue, COALESCE(SUM(v.gross_profit), 0) AS gross_profit
    FROM products p
    LEFT JOIN v_sales v ON v.product_id = p.product_id AND v.order_date BETWEEN '2025-12-01' AND '2026-11-30'
    GROUP BY p.product_id
),
ranked AS (
    SELECT *, RANK() OVER (ORDER BY gross_profit DESC) AS best,
           RANK() OVER (ORDER BY gross_profit ASC) AS worst
    FROM profit
)
SELECT CASE WHEN best <= 10 THEN 'Top 10' ELSE 'Bottom 10' END AS list, product_name, category,
       ROUND(revenue, 2) AS revenue, ROUND(gross_profit, 2) AS gross_profit, best AS profit_rank
FROM ranked WHERE best <= 10 OR worst <= 10 ORDER BY profit_rank;

-- name: category_comparison
-- Question: which categories earn profit, and at what margin (latest 12 months)?
SELECT category, ROUND(SUM(revenue), 2) AS revenue, ROUND(SUM(gross_profit), 2) AS gross_profit,
       ROUND(100 * SUM(gross_profit) / SUM(revenue), 2) AS gross_margin_pct,
       ROUND(100 * SUM(gross_profit) / (SELECT SUM(gross_profit) FROM v_sales
             WHERE order_date BETWEEN '2025-12-01' AND '2026-11-30'), 1) AS share_of_profit_pct
FROM v_sales WHERE order_date BETWEEN '2025-12-01' AND '2026-11-30'
GROUP BY category ORDER BY gross_profit DESC;

-- name: top_products_per_category
-- Question: what are the three best sellers inside each category?
WITH totals AS (
    SELECT category, product_name, SUM(revenue) AS revenue FROM v_sales GROUP BY category, product_name
),
numbered AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY category ORDER BY revenue DESC, product_name) AS position
    FROM totals
)
SELECT category, position, product_name, ROUND(revenue, 2) AS revenue
FROM numbered WHERE position <= 3 ORDER BY category, position;

-- name: region_performance
-- Question: which regions underperform against target (latest 12 months)?
WITH actual AS (
    SELECT region_id, SUM(revenue) AS revenue, SUM(gross_profit) AS gross_profit
    FROM v_sales WHERE order_date BETWEEN '2025-12-01' AND '2026-11-30' GROUP BY region_id
),
goal AS (
    SELECT region_id, SUM(target_revenue) AS target FROM targets
    WHERE month BETWEEN '2025-12-01' AND '2026-11-30' GROUP BY region_id
),
spend AS (
    SELECT region_id, SUM(spend) AS marketing, SUM(conversions) AS conversions FROM marketing
    WHERE month BETWEEN '2025-12-01' AND '2026-11-30' GROUP BY region_id
)
SELECT r.sales_region, ROUND(a.revenue, 2) AS revenue, ROUND(g.target, 2) AS target,
       ROUND(100 * a.revenue / g.target, 2) AS attainment_pct,
       ROUND(a.gross_profit - s.marketing, 2) AS net_profit,
       ROUND(s.marketing / s.conversions, 2) AS cost_per_conversion,
       CASE WHEN a.revenue >= g.target THEN 'On target'
            WHEN a.revenue >= 0.95 * g.target THEN 'Slightly below' ELSE 'Underperforming' END AS status,
       DENSE_RANK() OVER (ORDER BY a.revenue / g.target DESC) AS attainment_rank
FROM v_region r
INNER JOIN actual a ON a.region_id = r.region_id
INNER JOIN goal g ON g.region_id = r.region_id
INNER JOIN spend s ON s.region_id = r.region_id
ORDER BY attainment_rank;

-- name: top_customers
-- Question: which customers bring in the most revenue?
SELECT v.customer_id, c.segment, COUNT(DISTINCT v.order_id) AS orders,
       ROUND(SUM(v.revenue), 2) AS lifetime_revenue, ROUND(SUM(v.gross_profit), 2) AS lifetime_gross_profit,
       RANK() OVER (ORDER BY SUM(v.revenue) DESC) AS revenue_rank
FROM v_sales v INNER JOIN customers c ON c.customer_id = v.customer_id
GROUP BY v.customer_id ORDER BY revenue_rank LIMIT 15;

-- name: segment_value
-- Question: how do customer segments differ in repeat buying and lifetime value?
WITH per_customer AS (
    SELECT segment, customer_id, COUNT(DISTINCT order_id) AS orders,
           SUM(revenue) AS revenue, SUM(gross_profit) AS gross_profit
    FROM v_sales GROUP BY segment, customer_id
)
SELECT segment, COUNT(*) AS customers,
       ROUND(100.0 * SUM(CASE WHEN orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_pct,
       ROUND(AVG(revenue), 2) AS avg_lifetime_revenue,
       ROUND(AVG(gross_profit), 2) AS avg_lifetime_profit
FROM per_customer GROUP BY segment HAVING COUNT(*) >= 10 ORDER BY avg_lifetime_revenue DESC;

-- name: yearly_retention
-- Question: what share of one year's customers buy again the next year? (2026 is Jan-Nov)
WITH active AS (SELECT DISTINCT customer_id, CAST(substr(order_date, 1, 4) AS INTEGER) AS year FROM v_sales)
SELECT a.year, COUNT(*) AS customers, COUNT(b.customer_id) AS bought_again_next_year,
       ROUND(100.0 * COUNT(b.customer_id) / COUNT(*), 2) AS retention_pct
FROM active a LEFT JOIN active b ON b.customer_id = a.customer_id AND b.year = a.year + 1
WHERE a.year < 2026 GROUP BY a.year ORDER BY a.year;

-- name: days_between_orders
-- Question: how long do customers wait between orders?
WITH ordered AS (
    SELECT DISTINCT customer_id, order_id, order_date FROM v_sales
),
gaps AS (
    SELECT julianday(order_date) - julianday(LAG(order_date) OVER (PARTITION BY customer_id ORDER BY order_date, order_id)) AS days
    FROM ordered
)
SELECT CASE WHEN days <= 30 THEN '0-30' WHEN days <= 90 THEN '31-90'
            WHEN days <= 180 THEN '91-180' ELSE '181+' END AS gap_days,
       COUNT(*) AS repeat_orders
FROM gaps WHERE days IS NOT NULL GROUP BY gap_days ORDER BY MIN(days);

-- name: delivery_time
-- Question: how long does delivery take by region?
SELECT r.sales_region, COUNT(*) AS delivered_orders,
       ROUND(AVG(julianday(o.delivery_date) - julianday(o.order_date)), 2) AS avg_delivery_days
FROM orders o
INNER JOIN customers c ON c.customer_id = o.customer_id
INNER JOIN v_region r ON r.region_id = c.region_id
WHERE o.status = 'Delivered' AND o.delivery_date IS NOT NULL
GROUP BY r.sales_region ORDER BY avg_delivery_days DESC;

-- name: real_monthly_sales
-- Question (REAL): how did sales move month by month? (Dec 2011 has only 9 days)
WITH monthly AS (
    SELECT substr(invoice_date, 1, 7) AS year_month, SUM(revenue) AS revenue,
           COUNT(*) AS invoices, COUNT(DISTINCT customer_id) AS identified_customers
    FROM real_invoice GROUP BY 1
)
SELECT year_month, ROUND(revenue, 2) AS revenue, invoices, identified_customers,
       ROUND(100 * (revenue / LAG(revenue, 12) OVER (ORDER BY year_month) - 1), 2) AS yoy_pct
FROM monthly ORDER BY year_month;

-- name: real_countries
-- Question (REAL): which countries bring the most revenue?
SELECT country, ROUND(SUM(revenue), 2) AS revenue, COUNT(*) AS invoices,
       ROUND(100 * SUM(revenue) / (SELECT SUM(revenue) FROM real_invoice), 2) AS share_pct
FROM real_invoice GROUP BY country HAVING COUNT(*) >= 50 ORDER BY revenue DESC LIMIT 10;

-- name: real_rfm_segments
-- Question (REAL): how much revenue does each RFM segment bring?
SELECT segment, COUNT(*) AS customers, ROUND(SUM(monetary), 2) AS revenue,
       ROUND(100 * SUM(monetary) / (SELECT SUM(monetary) FROM real_rfm), 2) AS revenue_share_pct,
       ROUND(AVG(recency_days), 1) AS avg_recency_days, ROUND(AVG(frequency), 1) AS avg_orders
FROM real_rfm GROUP BY segment ORDER BY revenue DESC;

-- name: real_retention
-- Question (REAL): how many customers come back 1, 3, 6 and 12 months after their first purchase?
SELECT months_since, COUNT(*) AS cohorts, SUM(customers) AS returned, SUM(cohort_size) AS starting_customers,
       ROUND(100.0 * SUM(customers) / SUM(cohort_size), 2) AS retention_pct
FROM real_cohort WHERE months_since IN (1, 3, 6, 12) GROUP BY months_since ORDER BY months_since;
