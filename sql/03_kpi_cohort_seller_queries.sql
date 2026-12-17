-- ============================================================================
-- Core Analytical SQL Queries (CTEs + Window Functions)
-- Covers: Revenue Trends, Seller Rankings, Customer Cohort Retention, SLA & Payments
-- ============================================================================

-- 1. Monthly Revenue Trends, Rolling 3-Month GMV, and MoM Growth (CTEs + Window Functions)
WITH monthly_revenue AS (
    SELECT
        d.year_month,
        COUNT(DISTINCT fo.order_id) AS delivered_orders,
        SUM(fo.order_gmv) AS gmv,
        SUM(fo.order_items_price) AS net_sales,
        SUM(fo.order_freight_value) AS total_freight,
        AVG(fo.order_gmv) AS aov
    FROM fact_orders fo
    JOIN dim_date d ON fo.purchase_date_key = d.date_key
    WHERE fo.is_delivered = 1
    GROUP BY d.year_month
)
SELECT
    year_month,
    delivered_orders,
    ROUND(gmv, 2) AS gmv,
    ROUND(aov, 2) AS aov,
    ROUND(total_freight / NULLIF(gmv, 0), 4) AS freight_ratio,
    ROUND(
        AVG(gmv) OVER (ORDER BY year_month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW),
        2
    ) AS rolling_3m_avg_gmv,
    ROUND(
        SUM(gmv) OVER (ORDER BY year_month),
        2
    ) AS cumulative_gmv,
    ROUND(
        100.0 * (gmv - LAG(gmv) OVER (ORDER BY year_month))
        / NULLIF(LAG(gmv) OVER (ORDER BY year_month), 0),
        2
    ) AS mom_growth_pct
FROM monthly_revenue
ORDER BY year_month;


-- 2. Top Seller Rankings by Region (DENSE_RANK + Pareto Revenue Share)
WITH seller_metrics AS (
    SELECT
        ds.seller_id,
        ds.seller_state,
        ds.seller_region,
        COUNT(DISTINCT foi.order_id) AS order_count,
        SUM(foi.total_item_gmv) AS seller_gmv,
        AVG(fo.is_on_time) AS on_time_rate,
        AVG(fo.avg_review_score) AS avg_review_score
    FROM fact_order_items foi
    JOIN dim_sellers ds ON foi.seller_id = ds.seller_id
    JOIN fact_orders fo ON foi.order_id = fo.order_id
    WHERE fo.is_delivered = 1
    GROUP BY ds.seller_id, ds.seller_state, ds.seller_region
    HAVING COUNT(DISTINCT foi.order_id) >= 20
),
ranked_sellers AS (
    SELECT
        *,
        DENSE_RANK() OVER (PARTITION BY seller_region ORDER BY seller_gmv DESC) AS region_rank,
        DENSE_RANK() OVER (ORDER BY seller_gmv DESC) AS national_rank,
        ROUND(
            100.0 * seller_gmv / SUM(seller_gmv) OVER (),
            3
        ) AS national_gmv_share_pct,
        ROUND(
            100.0 * SUM(seller_gmv) OVER (ORDER BY seller_gmv DESC)
            / SUM(seller_gmv) OVER (),
            2
        ) AS cumulative_gmv_pct
    FROM seller_metrics
)
SELECT
    national_rank,
    region_rank,
    seller_id,
    seller_state,
    seller_region,
    order_count,
    ROUND(seller_gmv, 2) AS seller_gmv,
    ROUND(on_time_rate, 4) AS on_time_rate,
    ROUND(avg_review_score, 2) AS avg_review_score,
    national_gmv_share_pct,
    cumulative_gmv_pct
FROM ranked_sellers
WHERE region_rank <= 5
ORDER BY seller_region, region_rank;


-- 3. Customer Cohort Retention Analysis (Monthly Cohorts + Month Offset)
WITH customer_cohorts AS (
    SELECT
        dc.customer_unique_id,
        DATE_TRUNC('month', dc.first_order_date)::DATE AS cohort_month
    FROM dim_customers dc
),
customer_activity AS (
    SELECT DISTINCT
        fo.customer_unique_id,
        DATE_TRUNC('month', fo.order_purchase_timestamp)::DATE AS activity_month
    FROM fact_orders fo
    WHERE fo.order_status NOT IN ('canceled', 'unavailable')
),
cohort_offsets AS (
    SELECT
        cc.cohort_month,
        ca.customer_unique_id,
        (
            (EXTRACT(YEAR FROM ca.activity_month) - EXTRACT(YEAR FROM cc.cohort_month)) * 12
            + (EXTRACT(MONTH FROM ca.activity_month) - EXTRACT(MONTH FROM cc.cohort_month))
        )::INTEGER AS month_number
    FROM customer_cohorts cc
    JOIN customer_activity ca ON cc.customer_unique_id = ca.customer_unique_id
),
cohort_counts AS (
    SELECT
        cohort_month,
        month_number,
        COUNT(DISTINCT customer_unique_id) AS active_customers
    FROM cohort_offsets
    GROUP BY cohort_month, month_number
)
SELECT
    TO_CHAR(cohort_month, 'YYYY-MM') AS cohort,
    MAX(CASE WHEN month_number = 0 THEN active_customers END) AS cohort_size,
    month_number,
    active_customers,
    ROUND(
        100.0 * active_customers
        / NULLIF(FIRST_VALUE(active_customers) OVER (PARTITION BY cohort_month ORDER BY month_number), 0),
        2
    ) AS retention_pct
FROM cohort_counts
WHERE month_number BETWEEN 0 AND 12
GROUP BY cohort_month, month_number, active_customers
ORDER BY cohort_month, month_number;


-- 4. Repeat Purchase Rate & Inter-Order Interval Summary
WITH order_gaps AS (
    SELECT
        customer_unique_id,
        order_id,
        order_purchase_timestamp,
        LAG(order_purchase_timestamp) OVER (
            PARTITION BY customer_unique_id ORDER BY order_purchase_timestamp
        ) AS prev_order_ts
    FROM fact_orders
    WHERE order_status NOT IN ('canceled', 'unavailable')
)
SELECT
    COUNT(DISTINCT customer_unique_id) AS active_customers,
    COUNT(DISTINCT CASE WHEN prev_order_ts IS NOT NULL THEN customer_unique_id END) AS repeat_customers,
    ROUND(
        100.0 * COUNT(DISTINCT CASE WHEN prev_order_ts IS NOT NULL THEN customer_unique_id END)
        / NULLIF(COUNT(DISTINCT customer_unique_id), 0),
        2
    ) AS repeat_purchase_rate_pct,
    ROUND(
        AVG(EXTRACT(EPOCH FROM (order_purchase_timestamp - prev_order_ts)) / 86400.0),
        1
    ) AS avg_days_between_orders
FROM order_gaps;


-- 5. Delivery Delay Buckets vs Review Scores & Category Performance
WITH delay_buckets AS (
    SELECT
        fo.order_id,
        fo.avg_review_score,
        fo.has_low_review,
        fo.order_freight_ratio,
        CASE
            WHEN fo.delivery_delay_days <= -5 THEN '1_Early_5+_Days'
            WHEN fo.delivery_delay_days BETWEEN -4 AND 0 THEN '2_On_Time_0_to_4d'
            WHEN fo.delivery_delay_days BETWEEN 1 AND 3 THEN '3_Late_1_to_3_Days'
            WHEN fo.delivery_delay_days BETWEEN 4 AND 7 THEN '4_Late_4_to_7_Days'
            ELSE '5_Late_8+_Days'
        END AS delivery_sla_bucket
    FROM fact_orders fo
    WHERE fo.is_delivered = 1
      AND fo.delivery_delay_days IS NOT NULL
      AND fo.avg_review_score IS NOT NULL
)
SELECT
    delivery_sla_bucket,
    COUNT(*) AS order_count,
    ROUND(AVG(avg_review_score), 2) AS avg_review_score,
    ROUND(100.0 * AVG(has_low_review), 2) AS low_review_pct,
    ROUND(100.0 * AVG(order_freight_ratio), 2) AS avg_freight_ratio_pct
FROM delay_buckets
GROUP BY delivery_sla_bucket
ORDER BY delivery_sla_bucket;


-- 6. Payment Method Breakdown vs Cancellation Rate & Review Score
SELECT
    COALESCE(primary_payment_type, 'unknown') AS payment_type,
    COUNT(*) AS total_orders,
    SUM(is_canceled) AS canceled_orders,
    ROUND(100.0 * AVG(is_canceled), 2) AS cancellation_rate_pct,
    ROUND(AVG(order_gmv), 2) AS avg_order_gmv,
    ROUND(AVG(max_payment_installments), 2) AS avg_installments,
    ROUND(AVG(avg_review_score), 2) AS avg_review_score
FROM fact_orders
GROUP BY COALESCE(primary_payment_type, 'unknown')
ORDER BY total_orders DESC;
