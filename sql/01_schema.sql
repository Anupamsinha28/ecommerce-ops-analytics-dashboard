-- ============================================================================
-- Olist E-Commerce Operations & Customer Analytics - PostgreSQL Star Schema
-- ============================================================================

DROP TABLE IF EXISTS fact_reviews CASCADE;
DROP TABLE IF EXISTS fact_payments CASCADE;
DROP TABLE IF EXISTS fact_order_items CASCADE;
DROP TABLE IF EXISTS fact_orders CASCADE;
DROP TABLE IF EXISTS dim_products CASCADE;
DROP TABLE IF EXISTS dim_sellers CASCADE;
DROP TABLE IF EXISTS dim_customers CASCADE;
DROP TABLE IF EXISTS dim_geolocation CASCADE;
DROP TABLE IF EXISTS dim_date CASCADE;

-- ----------------------------------------------------------------------------
-- Dimensions
-- ----------------------------------------------------------------------------

CREATE TABLE dim_date (
    date_key      INTEGER PRIMARY KEY,
    full_date     DATE NOT NULL UNIQUE,
    year          SMALLINT NOT NULL,
    quarter       SMALLINT NOT NULL,
    month         SMALLINT NOT NULL,
    month_name    VARCHAR(3) NOT NULL,
    year_month    CHAR(7) NOT NULL,
    week_of_year  SMALLINT NOT NULL,
    day_of_week   SMALLINT NOT NULL,
    day_name      VARCHAR(3) NOT NULL,
    is_weekend    SMALLINT NOT NULL
);

CREATE TABLE dim_geolocation (
    zip_code_prefix CHAR(5) PRIMARY KEY,
    latitude        NUMERIC(10, 6) NOT NULL,
    longitude       NUMERIC(10, 6) NOT NULL,
    city            VARCHAR(100),
    state           CHAR(2),
    region          VARCHAR(20) NOT NULL
);

CREATE TABLE dim_customers (
    customer_unique_id       VARCHAR(64) PRIMARY KEY,
    customer_zip_code_prefix CHAR(5),
    customer_city            VARCHAR(100),
    customer_state           CHAR(2),
    customer_region          VARCHAR(20) NOT NULL,
    first_order_timestamp    TIMESTAMP NOT NULL,
    last_order_timestamp     TIMESTAMP NOT NULL,
    total_orders             INTEGER NOT NULL,
    first_order_date         DATE NOT NULL,
    first_order_month        CHAR(7) NOT NULL,
    is_repeat_customer       SMALLINT NOT NULL,
    customer_lat             NUMERIC(10, 6),
    customer_lng             NUMERIC(10, 6)
);

CREATE TABLE dim_sellers (
    seller_id              VARCHAR(64) PRIMARY KEY,
    seller_zip_code_prefix CHAR(5),
    seller_city            VARCHAR(100),
    seller_state           CHAR(2),
    seller_region          VARCHAR(20) NOT NULL,
    seller_lat             NUMERIC(10, 6),
    seller_lng             NUMERIC(10, 6)
);

CREATE TABLE dim_products (
    product_id                 VARCHAR(64) PRIMARY KEY,
    product_category_pt        VARCHAR(100),
    product_category_en        VARCHAR(100) NOT NULL,
    product_name_length        INTEGER,
    product_description_length INTEGER,
    product_photos_qty         INTEGER,
    product_weight_g           NUMERIC(12, 2),
    product_length_cm          NUMERIC(10, 2),
    product_height_cm          NUMERIC(10, 2),
    product_width_cm           NUMERIC(10, 2),
    product_volume_cm3         NUMERIC(14, 2)
);

-- ----------------------------------------------------------------------------
-- Fact Tables
-- ----------------------------------------------------------------------------

CREATE TABLE fact_orders (
    order_id                      VARCHAR(64) PRIMARY KEY,
    customer_unique_id            VARCHAR(64) NOT NULL REFERENCES dim_customers(customer_unique_id),
    customer_id                   VARCHAR(64) NOT NULL,
    purchase_date_key             INTEGER NOT NULL REFERENCES dim_date(date_key),
    order_status                  VARCHAR(32) NOT NULL,
    is_delivered                  SMALLINT NOT NULL,
    is_canceled                   SMALLINT NOT NULL,
    order_purchase_timestamp      TIMESTAMP NOT NULL,
    order_approved_at             TIMESTAMP,
    order_delivered_carrier_date  TIMESTAMP,
    order_delivered_customer_date TIMESTAMP,
    order_estimated_delivery_date TIMESTAMP,
    approval_time_hours           NUMERIC(10, 2),
    delivery_time_days            NUMERIC(10, 2),
    estimated_time_days           NUMERIC(10, 2),
    delivery_delay_days           NUMERIC(10, 2),
    is_late                       NUMERIC(3, 1),
    is_on_time                    NUMERIC(3, 1),
    order_item_count              INTEGER NOT NULL,
    order_items_price             NUMERIC(12, 2),
    order_freight_value           NUMERIC(12, 2),
    order_gmv                     NUMERIC(12, 2),
    order_freight_ratio           NUMERIC(8, 4),
    total_payment_value           NUMERIC(12, 2),
    primary_payment_type          VARCHAR(32),
    max_payment_installments      INTEGER,
    avg_review_score              NUMERIC(4, 2),
    has_low_review                INTEGER
);

CREATE TABLE fact_order_items (
    order_id                    VARCHAR(64) NOT NULL REFERENCES fact_orders(order_id),
    order_item_id               INTEGER NOT NULL,
    product_id                  VARCHAR(64) NOT NULL REFERENCES dim_products(product_id),
    seller_id                   VARCHAR(64) NOT NULL REFERENCES dim_sellers(seller_id),
    customer_unique_id          VARCHAR(64) NOT NULL REFERENCES dim_customers(customer_unique_id),
    purchase_date_key           INTEGER NOT NULL REFERENCES dim_date(date_key),
    shipping_limit_date         TIMESTAMP,
    price                       NUMERIC(12, 2) NOT NULL,
    freight_value               NUMERIC(12, 2) NOT NULL,
    total_item_gmv              NUMERIC(12, 2) NOT NULL,
    freight_ratio               NUMERIC(8, 4) NOT NULL,
    seller_customer_distance_km NUMERIC(10, 2),
    PRIMARY KEY (order_id, order_item_id)
);

CREATE TABLE fact_payments (
    order_id             VARCHAR(64) NOT NULL REFERENCES fact_orders(order_id),
    payment_sequential   INTEGER NOT NULL,
    customer_unique_id   VARCHAR(64) NOT NULL REFERENCES dim_customers(customer_unique_id),
    purchase_date_key    INTEGER NOT NULL REFERENCES dim_date(date_key),
    payment_type         VARCHAR(32) NOT NULL,
    payment_installments INTEGER NOT NULL,
    payment_value        NUMERIC(12, 2) NOT NULL,
    PRIMARY KEY (order_id, payment_sequential)
);

CREATE TABLE fact_reviews (
    review_id               VARCHAR(64) NOT NULL,
    order_id                VARCHAR(64) NOT NULL REFERENCES fact_orders(order_id),
    customer_unique_id      VARCHAR(64) NOT NULL REFERENCES dim_customers(customer_unique_id),
    review_date_key         INTEGER REFERENCES dim_date(date_key),
    review_score            SMALLINT NOT NULL,
    is_low_review           SMALLINT NOT NULL,
    has_comment_title       SMALLINT NOT NULL,
    has_comment_message     SMALLINT NOT NULL,
    comment_length          INTEGER NOT NULL,
    review_creation_date    TIMESTAMP,
    review_answer_timestamp TIMESTAMP,
    PRIMARY KEY (review_id, order_id)
);

-- ----------------------------------------------------------------------------
-- Analytical Indexes
-- ----------------------------------------------------------------------------

CREATE INDEX idx_fact_orders_purchase_date ON fact_orders(purchase_date_key);
CREATE INDEX idx_fact_orders_customer ON fact_orders(customer_unique_id);
CREATE INDEX idx_fact_orders_status ON fact_orders(order_status);
CREATE INDEX idx_fact_order_items_product ON fact_order_items(product_id);
CREATE INDEX idx_fact_order_items_seller ON fact_order_items(seller_id);
CREATE INDEX idx_fact_order_items_date ON fact_order_items(purchase_date_key);
CREATE INDEX idx_fact_payments_type ON fact_payments(payment_type);
CREATE INDEX idx_fact_reviews_order ON fact_reviews(order_id);
CREATE INDEX idx_dim_customers_cohort ON dim_customers(first_order_month);
