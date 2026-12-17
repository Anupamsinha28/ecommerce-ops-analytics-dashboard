# Interview Preparation Guide — E-Commerce Operations & Customer Analytics Dashboard

This guide maps every resume bullet to the exact implementation, numbers, SQL/DAX logic, statistical assumptions, and likely follow-up interview questions.

---

## 1. 60-Second Project Pitch (STAR Summary)

> "I built an end-to-end marketplace analytics solution on the **Olist Brazilian E-Commerce dataset**—99,441 orders across 9 relational tables (`R$ 15.42M` delivered GMV). First, I wrote a modular Python ETL pipeline using Pandas and NumPy to clean multi-grain data, deduplicate 1M+ geolocation coordinates to 19,011 zip-prefix centroids, and model a **PostgreSQL star schema** separating order-grain facts (`fact_orders`) from item-grain (`fact_order_items`), payment-grain (`fact_payments`), and review-grain (`fact_reviews`) tables to prevent double-counting. Next, I wrote PostgreSQL queries with **CTEs and window functions** for MoM GMV trends, regional seller rankings, and cohort retention (`3.12%` overall repeat purchase rate). Using **SciPy**, I ran Chi-Square and Welch’s t-tests and proved that **late deliveries drive a 62.36% low-review rate vs. 9.23% on-time (6.75x risk, $\chi^2 = 15,086.67$, Cramér's $V = 0.397$)**, whereas freight ratio has a statistically significant but small effect ($d = 0.053$). Finally, I designed a 4-page Power BI star-schema model and DAX suite (plus an interactive HTML preview) covering Executive Sales, Logistics SLA, Retention & Reviews, and Seller Drill-Through."

---

## 2. Verified Key Numbers to Memorize

- **Dataset Scale:** `99,441` total orders | `96,478` delivered | `1,234` canceled/unavailable (`1.24%`) | `112,650` order items | `96,096` unique customers | `3,095` sellers | `32,951` products.
- **Executive KPIs:**
  - Delivered GMV: **R$ 15.42M** (`R$ 15,419,773.75`) | Net Sales: **R$ 13.22M** | Freight: **R$ 2.20M**
  - AOV (Delivered): **R$ 159.83**
  - Overall Freight Ratio: **14.26%** (mean order-level ratio ~20.8% due to small-ticket items)
  - On-Time Delivery Rate: **93.23%** | Avg Delivery Time: **12.56 days**
  - Repeat Purchase Rate: **3.12%** (`2,997` repeat customers out of `96,096`)
  - Average Review Score: **4.09 / 5** overall (**4.16 / 5** on delivered orders)
- **Statistical Test Results:**
  - **Chi-Square (Delivery SLA vs. 1–2 Star Review):** $\chi^2 = 15,086.67$, $p < 10^{-300}$, Cramér's $V = 0.3968$. Late orders = **62.36%** low review vs. On-time = **9.23%** (**6.75x relative risk**).
  - **Welch's t-test (Delivery Delay Days: 1–2 Star vs. 4–5 Star):** $t = 56.12$, $p < 10^{-300}$, Cohen's $d = 0.6451$. Mean delay vs. estimate = **-5.12 days** (SD `15.44`) for 1–2 stars vs. **-13.13 days** (SD `8.40`) for 4–5 stars.
  - **Welch's t-test (Freight Ratio: 1–2 Star vs. 4–5 Star):** $t = 5.41$, $p = 6.35 \times 10^{-8}$, Cohen's $d = 0.0534$ (`21.39%` vs. `20.72%`).
  - **Chi-Square (Payment Type vs. Cancellation):** $\chi^2 = 153.06$, $p = 5.76 \times 10^{-33}$, Cramér's $V = 0.0388$. Cancellation rates: **voucher `3.62%`**, **boleto `1.24%`**, **credit_card `1.15%`**, **debit_card `0.85%`**.

---

## 3. Data Engineering & Star-Schema Modeling Q&A

### Q1: Why did you separate `fact_orders` and `fact_order_items` instead of flattening everything into one wide table?
**Answer:** Olist has multiple distinct grains:
- One order can have **multiple items** (`112,650` items across `99,441` orders), **multiple payment splits** (`103,886` payment rows, e.g., voucher + credit card), and occasionally **multiple reviews**.
- If you join orders $\times$ items $\times$ payments into a single flat table, order-level metrics (`order_gmv`, `is_late`, `review_score`) get **multiplied (fan-out)** by the number of items or payments.
- By modeling a Kimball **multi-fact star schema** (`fact_orders` at order grain, `fact_order_items` at item grain, `fact_payments` at payment-sequence grain, `fact_reviews` at review grain) linked via conformed dimensions (`dim_date`, `dim_customers`, `dim_products`, `dim_sellers`), every metric sums cleanly at its exact grain.

### Q2: What was the trickiest data quality issue in Olist?
**Answer:** Three classic traps:
1. **`customer_id` vs `customer_unique_id`:** `olist_customers_dataset` generates a brand-new `customer_id` for *every single order*. If you group by `customer_id`, repeat purchase rate looks like **0%**. You must resolve `customer_id` to `customer_unique_id` in `dim_customers` to find the true **3.12%** repeat purchase rate and build accurate cohorts.
2. **Geolocation fan-out:** `olist_geolocation_dataset.csv` has ~1M rows with multiple noisy coordinates (including points outside Brazil!) per 5-digit zip prefix. Joining directly causes a massive many-to-many blowup. I filtered to Brazil's lat/lng bounding box (`lat [-34, 6]`, `lng [-74, -32]`) and aggregated by `median` to `19,011` clean zip-prefix centroids before computing Haversine seller-to-customer shipping distances.
3. **Midnight-truncated estimated dates & source typos:** `order_estimated_delivery_date` is stored at `00:00:00`, so comparing timestamps makes a package delivered at `14:00` on the promised day look "late." I normalized both delivered and estimated timestamps to calendar dates (`dt.normalize()`) before computing `delivery_delay_days`. I also fixed source typos (`product_name_lenght` -> `product_name_length`) and translated Portuguese categories with fallbacks for unmapped values like `pc_gamer`.

---

## 4. PostgreSQL & Advanced SQL Q&A

### Q3: Walk me through how you wrote Customer Cohort Retention in PostgreSQL.
**Answer:** In `sql/03_kpi_cohort_seller_queries.sql`:
1. **`customer_cohorts` CTE:** Pulls each unique customer's `first_order_date` truncated to month (`DATE_TRUNC('month', first_order_date)`).
2. **`customer_activity` CTE:** Pulls distinct `(customer_unique_id, activity_month)` pairs excluding canceled/unavailable orders.
3. **`cohort_offsets` CTE:** Computes exact integer month offset: `(EXTRACT(YEAR ...) * 12 + EXTRACT(MONTH ...))` difference between activity month and cohort month.
4. **`FIRST_VALUE(active_customers) OVER (PARTITION BY cohort_month ORDER BY month_number)`:** Uses a window function to grab Month 0 cohort size as the denominator without needing an extra self-join, yielding `retention_pct`.

### Q4: How did you rank sellers fairly and compute Pareto revenue concentration?
**Answer:** In Query 2 of `sql/03_kpi_cohort_seller_queries.sql`, I filtered out low-volume noise (`HAVING COUNT(DISTINCT foi.order_id) >= 20`), then used:
- `DENSE_RANK() OVER (PARTITION BY seller_region ORDER BY seller_gmv DESC)` for regional leaderboards.
- `SUM(seller_gmv) OVER (ORDER BY seller_gmv DESC) / SUM(seller_gmv) OVER ()` for cumulative Pareto GMV percentage.

### Q5: How did you ensure PostgreSQL query performance on 100K+ rows?
**Answer:** Created explicit B-tree indexes on foreign keys and high-selectivity filter columns (`purchase_date_key`, `customer_unique_id`, `order_status`, `product_id`, `seller_id`, `first_order_month`), and materialized reusable monthly/seller summaries as views (`vw_executive_monthly_kpis`, `vw_seller_performance`, `vw_category_region_summary`).

---

## 5. Statistics & Hypothesis Testing Q&A

### Q6: Why did you use Welch's t-test instead of Student's t-test?
**Answer:** Student's t-test assumes **equal population variances** and is sensitive to unequal group sizes. In Olist:
- Group sizes are highly imbalanced (`12,236` low-review orders vs. `75,619` high-review orders).
- Group standard deviations differ substantially (`15.44` days for low-review orders vs. `8.40` days for high-review orders—nearly double the variance because late orders have a heavy right tail).
- **Welch's t-test** (`scipy.stats.ttest_ind(..., equal_var=False)`) uses unpooled variances and the Welch–Satterthwaite degrees-of-freedom approximation, making it robust here.

### Q7: With ~96,000 rows, almost any tiny difference gives $p < 0.05$. How did you avoid over-interpreting p-values?
**Answer:** That's exactly why I paired every hypothesis test with an **effect size** metric:
- For **Chi-Square**, I computed **bias-corrected Cramér's V** and **Relative Risk**. Delivery SLA vs. low reviews had $V = 0.3968$ (strong practical effect; `6.75x` risk), whereas Payment Type vs. Cancellation had $p = 5.76 \times 10^{-33}$ but $V = 0.0388$ (meaningful operational insight for vouchers at `3.62%` vs credit cards `1.15%`, yet small overall variance explained).
- For **Welch's t-test**, I computed **Cohen's d**. Delivery delay had $d = 0.6451$ (medium-to-large practical impact), whereas freight ratio had $p = 6.35 \times 10^{-8}$ but $d = 0.0534$ (`21.39%` vs `20.72%`).
- **Business takeaway:** Fixing late deliveries is a far higher-ROI lever for customer satisfaction than across-the-board shipping subsidies, while freight subsidies should be targeted only at heavy, low-ASP categories.

---

## 6. Power BI & DAX Q&A

### Q8: How do you avoid ambiguous filter propagation in Power BI when you have multiple fact tables?
**Answer:**
- Keep relationships **one-to-many, single-directional** from dimensions (`dim_date`, `dim_customers`, `dim_products`, `dim_sellers`) down to facts.
- Connect `fact_order_items`, `fact_payments`, and `fact_reviews` to `fact_orders` on `order_id` rather than joining fact tables directly to each other.
- Use `DIVIDE(numerator, denominator, 0)` instead of `/` to safely handle zero-denominator slicers, and mark `dim_date[full_date]` as the official Date Table for `DATEADD` and `DATESINPERIOD`.

### Q9: What is the difference between row context and filter context in your DAX measures?
**Answer:**
- Measures like `GMV (Delivered) = CALCULATE(SUM(fact_order_items[total_item_gmv]), fact_orders[is_delivered] = 1)` evaluate inside the active **filter context** (slicers + visual axes) and override/add a filter via `CALCULATE`.
- Iterator functions like `AVERAGEX(DATESINPERIOD(...), [GMV (Delivered)])` create a **row context** over each date in the 3-month window and trigger **context transition** when invoking the `[GMV (Delivered)]` measure.

---

## 7. Follow-Up & Production Readiness Questions

### Q10: How would you deploy or scale this in production?
1. Schedule incremental ingestion (Airflow / dbt) partitioned by `purchase_date_key` instead of full `TRUNCATE`/`COPY`.
2. Switch Power BI to **Incremental Refresh** on `fact_orders` / `fact_order_items` or use PostgreSQL materialized views for sub-second dashboard loads.
3. Add automated data-quality assertions (e.g., `order_gmv >= 0`, `delivered >= purchase`, foreign-key completeness) in CI via `pytest`.
