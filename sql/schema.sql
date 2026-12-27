-- Business performance database (SQLite), loaded from the cleaned files.
-- SYNTHETIC: regions, products, customers, orders, sales, marketing, targets
-- REAL (UCI Online Retail II): real_invoice, real_rfm, real_cohort  -- never joined to synthetic

CREATE TABLE regions (
    region_id    INTEGER NOT NULL,
    country      TEXT NOT NULL,
    state        TEXT PRIMARY KEY,
    sales_region TEXT NOT NULL
);

CREATE TABLE products (
    product_id   TEXT PRIMARY KEY,
    product_name TEXT NOT NULL,
    category     TEXT NOT NULL,
    cost         REAL NOT NULL,
    price        REAL NOT NULL
);

CREATE TABLE customers (
    customer_id TEXT PRIMARY KEY,
    state       TEXT NOT NULL,
    segment     TEXT NOT NULL,
    region_id   INTEGER NOT NULL
);

CREATE TABLE orders (
    order_id      TEXT PRIMARY KEY,
    customer_id   TEXT NOT NULL REFERENCES customers(customer_id),
    order_date    TEXT NOT NULL,
    delivery_date TEXT,
    status        TEXT NOT NULL
);

CREATE TABLE sales (
    transaction_id TEXT PRIMARY KEY,
    order_id       TEXT NOT NULL REFERENCES orders(order_id),
    product_id     TEXT NOT NULL REFERENCES products(product_id),
    quantity       INTEGER NOT NULL CHECK (quantity > 0),
    discount       REAL NOT NULL
);

CREATE TABLE marketing (
    campaign_id TEXT PRIMARY KEY,
    month       TEXT NOT NULL,
    region_id   INTEGER NOT NULL,
    channel     TEXT NOT NULL,
    spend       REAL NOT NULL,
    conversions INTEGER NOT NULL
);

CREATE TABLE targets (
    month          TEXT NOT NULL,
    region_id      INTEGER NOT NULL,
    target_revenue REAL NOT NULL,
    PRIMARY KEY (month, region_id)
);

-- One row per valid sales line. Cancelled and returned orders are not sales.
CREATE VIEW v_sales AS
SELECT s.transaction_id, s.order_id, o.order_date, substr(o.order_date, 1, 7) AS year_month,
       o.customer_id, c.segment, c.region_id, s.product_id, p.product_name, p.category,
       s.quantity,
       s.quantity * p.price * (1 - s.discount) AS revenue,
       s.quantity * p.cost                     AS cost,
       s.quantity * p.price * (1 - s.discount) - s.quantity * p.cost AS gross_profit
FROM sales s
INNER JOIN orders o    ON o.order_id = s.order_id
INNER JOIN products p  ON p.product_id = s.product_id
INNER JOIN customers c ON c.customer_id = o.customer_id
WHERE o.status IN ('Delivered', 'Shipped');

CREATE VIEW v_region AS SELECT DISTINCT region_id, sales_region FROM regions;
