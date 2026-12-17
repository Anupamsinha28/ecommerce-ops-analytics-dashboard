# Power BI Multi-Page Dashboard & Star Schema Specification

Because Power BI Desktop is not yet installed in this environment, this folder provides every modeling, DAX, theming, and layout specification needed to assemble and save `Olist_Ops_Analytics.pbix` in Power BI Desktop in under 15 minutes—pointing either to the local **PostgreSQL (`olist_ecommerce`)** database or directly to `data/processed/*.csv`.

---

## 1. Star-Schema Data Model & Relationships

Load these 9 tables (`dim_date`, `dim_customers`, `dim_sellers`, `dim_products`, `dim_geolocation`, `fact_orders`, `fact_order_items`, `fact_payments`, `fact_reviews`).

| From (Many) | Column | To (One) | Column | Cardinality | Cross-Filter | Active |
|---|---|---|---|---|---|---|
| `fact_orders` | `purchase_date_key` | `dim_date` | `date_key` | Many-to-One | Single | Yes |
| `fact_orders` | `customer_unique_id` | `dim_customers` | `customer_unique_id` | Many-to-One | Single | Yes |
| `fact_order_items` | `order_id` | `fact_orders` | `order_id` | Many-to-One | Single (or Both for item→order filters) | Yes |
| `fact_order_items` | `product_id` | `dim_products` | `product_id` | Many-to-One | Single | Yes |
| `fact_order_items` | `seller_id` | `dim_sellers` | `seller_id` | Many-to-One | Single | Yes |
| `fact_payments` | `order_id` | `fact_orders` | `order_id` | Many-to-One | Single | Yes |
| `fact_reviews` | `order_id` | `fact_orders` | `order_id` | Many-to-One | Single | Yes |

> **Why this model avoids double-counting:**
> - `fact_orders` is at **order grain** (1 row per `order_id`), while `fact_order_items` is at **line-item grain** (`order_id + order_item_id`).
> - GMV/Price/Freight measures sum `fact_order_items`, while Order Count, On-Time Delivery Rate, and Cancellation Rate use `DISTINCTCOUNT(fact_orders[order_id])`.
> - `dim_date` connects to `fact_orders[purchase_date_key]` and filters downstream order items, payments, and reviews cleanly without ambiguous circular paths.

Mark `dim_date` as the **Date Table** (`dim_date[full_date]`) so time-intelligence DAX (`DATEADD`, `DATESINPERIOD`) works accurately.

---

## 2. Dashboard Pages & Visual Layout

Import `powerbi/olist_theme.json` via **View -> Themes -> Browse for themes**, and create a `_Measures` table containing all measures from `powerbi/dax_measures.dax`.

### Page 1: Executive Sales & Marketplace Overview
- **Global Slicers (top/left panel):** Date Range (`dim_date[full_date]`), Customer Region (`dim_customers[customer_region]`), Product Category (`dim_products[product_category_en]`), Order Status (`fact_orders[order_status]`).
- **KPI Cards (top row):** `GMV (Delivered)`, `Delivered Orders`, `AOV (Delivered)`, `On-Time Delivery Rate %`, `Freight Ratio %`, `Avg Review Score`.
- **Visuals:**
  - Combo Line & Clustered Column Chart: Monthly `GMV (Delivered)` + `GMV Rolling 3M Avg` by `dim_date[year_month]`.
  - Horizontal Bar Chart: Top 10 Categories by `GMV (Delivered)` with `Avg Review Score` color saturation.
  - Filled Map / Shape Map: `GMV (Delivered)` and `AOV` by `dim_customers[customer_state]`.
  - Donut Chart: Order Share by `fact_orders[primary_payment_type]`.

### Page 2: Logistics SLA & Freight Economics
- **KPI Cards:** `On-Time Delivery Rate %`, `Late Delivered Orders`, `Avg Delivery Time (Days)`, `Avg Delay vs Estimate (Days)`, `Avg Shipping Distance (km)`, `Freight Ratio %`.
- **Visuals:**
  - Combo Chart: Delivery SLA Bucket vs `Low Review Rate %` & `Avg Review Score`.
  - Scatter Plot: Product Category `Freight Ratio %` (X) vs `Avg Review Score` (Y), bubble size = `GMV (Delivered)`.
  - Matrix: `customer_region` x `seller_region` showing `Avg Delivery Time (Days)`, `On-Time Delivery Rate %`, and `Avg Shipping Distance (km)`.
  - Line Chart: Monthly `On-Time Delivery Rate %` trend to highlight peak-season congestion (Nov 2017 Black Friday / Q1 2018 carrier strikes).

### Page 3: Customer Satisfaction, Payments & Cohort Retention
- **KPI Cards:** `Active Unique Customers`, `Repeat Purchase Rate %`, `Avg Review Score`, `Low Review Rate %`, `Cancellation Rate %`, `SLA Review Score Penalty`.
- **Visuals:**
  - Clustered Bar Chart: `Cancellation Rate %` by `fact_orders[primary_payment_type]`.
  - Ribbon / Clustered Column Chart: `Avg Review Score` comparison — `On-Time Orders` vs `Late Orders` across top categories.
  - Matrix (Heatmap conditional formatting): Acquisition Cohort (`dim_customers[first_order_month]`) x Months Since First Purchase showing retention %.
  - Bar Chart: Review Score Distribution (1 to 5 stars).

### Page 4: Seller Performance (Drill-Through Page)
- **Drill-Through Field:** `dim_sellers[seller_id]` (allows right-clicking any seller on Pages 1–2 to inspect their individual SLA & catalog).
- **Header Banner:** Seller ID, City, State, Region + Back Button.
- **KPI Cards:** Seller `GMV (Delivered)`, `Delivered Orders`, `On-Time Delivery Rate %`, `Avg Review Score`, `Low Review Rate %`, `Freight Ratio %`.
- **Visuals:**
  - Line Chart: Seller Monthly GMV & On-Time % trend.
  - Table: Seller's Top Products (`product_category_en`, Units Sold, Price, Freight Ratio %, Avg Review Score).
  - Table: Recent Late / Low-Review Orders for root-cause inspection.
