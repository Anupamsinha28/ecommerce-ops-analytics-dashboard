-- ============================================================================
-- Analytical Views for Power BI & Executive Reporting
-- ============================================================================

CREATE OR REPLACE VIEW vw_executive_monthly_kpis AS
WITH delivered_orders AS (
    SELECT
        d.year_month,
        d.year,
        d.month,
        COUNT(DISTINCT fo.order_id) AS total_orders,
        COUNT(DISTINCT CASE WHEN fo.is_delivered = 1 THEN fo.order_id END) AS delivered_orders,
        COUNT(DISTINCT CASE WHEN fo.is_canceled = 1 THEN fo.order_id END) AS canceled_orders,
        SUM(CASE WHEN fo.is_delivered = 1 THEN fo.order_gmv ELSE 0 END) AS gmv,
        SUM(CASE WHEN fo.is_delivered = 1 THEN fo.order_items_price ELSE 0 END) AS net_sales,
        SUM(CASE WHEN fo.is_delivered = 1 THEN fo.order_freight_value ELSE 0 END) AS freight_revenue,
        AVG(CASE WHEN fo.is_delivered = 1 THEN fo.order_gmv END) AS aov,
        AVG(CASE WHEN fo.is_delivered = 1 THEN fo.is_on_time END) AS on_time_delivery_rate,
        AVG(CASE WHEN fo.is_delivered = 1 THEN fo.avg_review_score END) AS avg_review_score
    FROM fact_orders fo
    JOIN dim_date d ON fo.purchase_date_key = d.date_key
    GROUP BY d.year_month, d.year, d.month
)
SELECT
    year_month,
    year,
    month,
    total_orders,
    delivered_orders,
    canceled_orders,
    ROUND(gmv, 2) AS gmv,
    ROUND(net_sales, 2) AS net_sales,
    ROUND(freight_revenue, 2) AS freight_revenue,
    ROUND(aov, 2) AS aov,
    ROUND(CASE WHEN gmv > 0 THEN freight_revenue / gmv ELSE 0 END, 4) AS freight_ratio,
    ROUND(on_time_delivery_rate, 4) AS on_time_delivery_rate,
    ROUND(avg_review_score, 2) AS avg_review_score,
    ROUND(
        100.0 * (gmv - LAG(gmv) OVER (ORDER BY year_month))
        / NULLIF(LAG(gmv) OVER (ORDER BY year_month), 0),
        2
    ) AS mom_gmv_growth_pct
FROM delivered_orders
ORDER BY year_month;


CREATE OR REPLACE VIEW vw_seller_performance AS
SELECT
    ds.seller_id,
    ds.seller_city,
    ds.seller_state,
    ds.seller_region,
    COUNT(DISTINCT foi.order_id) AS total_orders,
    COUNT(*) AS total_items_sold,
    ROUND(SUM(foi.price), 2) AS net_sales,
    ROUND(SUM(foi.total_item_gmv), 2) AS total_gmv,
    ROUND(AVG(foi.freight_ratio), 4) AS avg_freight_ratio,
    ROUND(AVG(foi.seller_customer_distance_km), 1) AS avg_shipping_distance_km,
    ROUND(AVG(fo.is_on_time), 4) AS on_time_delivery_rate,
    ROUND(AVG(fo.avg_review_score), 2) AS avg_review_score,
    ROUND(
        SUM(CASE WHEN fo.has_low_review = 1 THEN 1 ELSE 0 END)::NUMERIC
        / NULLIF(COUNT(fo.avg_review_score), 0),
        4
    ) AS low_review_rate
FROM fact_order_items foi
JOIN dim_sellers ds ON foi.seller_id = ds.seller_id
JOIN fact_orders fo ON foi.order_id = fo.order_id
WHERE fo.is_delivered = 1
GROUP BY ds.seller_id, ds.seller_city, ds.seller_state, ds.seller_region;


CREATE OR REPLACE VIEW vw_category_region_summary AS
SELECT
    dp.product_category_en AS category,
    dc.customer_region AS region,
    dc.customer_state AS state,
    COUNT(DISTINCT foi.order_id) AS orders_count,
    COUNT(*) AS items_sold,
    ROUND(SUM(foi.total_item_gmv), 2) AS gmv,
    ROUND(AVG(foi.price), 2) AS avg_item_price,
    ROUND(AVG(foi.freight_ratio), 4) AS avg_freight_ratio,
    ROUND(AVG(fo.is_on_time), 4) AS on_time_rate,
    ROUND(AVG(fo.delivery_delay_days), 2) AS avg_delay_days,
    ROUND(AVG(fo.avg_review_score), 2) AS avg_review_score
FROM fact_order_items foi
JOIN dim_products dp ON foi.product_id = dp.product_id
JOIN dim_customers dc ON foi.customer_unique_id = dc.customer_unique_id
JOIN fact_orders fo ON foi.order_id = fo.order_id
WHERE fo.is_delivered = 1
GROUP BY dp.product_category_en, dc.customer_region, dc.customer_state;
