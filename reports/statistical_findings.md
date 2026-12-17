# Olist Statistical Findings & Business Recommendations

## Headline KPIs
- **total_orders**: `99441`
- **delivered_orders**: `96478`
- **canceled_or_unavailable_orders**: `1234`
- **cancellation_rate_pct**: `1.24`
- **total_order_items**: `112650`
- **unique_customers**: `96096`
- **repeat_customers**: `2997`
- **repeat_purchase_rate_pct**: `3.12`
- **delivered_gmv_brl**: `15419773.75`
- **delivered_net_sales_brl**: `13221498.11`
- **delivered_freight_brl**: `2198275.64`
- **aov_brl**: `159.83`
- **overall_freight_ratio_pct**: `14.26`
- **on_time_delivery_rate_pct**: `93.23`
- **avg_delivery_time_days**: `12.56`
- **avg_review_score**: `4.09`
- **delivered_avg_review_score**: `4.16`

## Hypothesis Tests & Recommendations

### 1. Finding
Late deliveries trigger a 62.36% low-review rate (1–2 stars) vs. 9.23% for on-time orders (6.75x higher risk; chi2=15,086.6731, p=0.00e+00, Cramér's V=0.3968).

**Business Recommendation:** Introduce dynamic carrier SLA buffers by destination state/distance and automated proactive delay alerts plus partial freight vouchers before estimated delivery dates are breached.

### 2. Finding
Low-review orders (1–2 stars) average -5.12 days relative to estimated delivery vs. -13.13 days for 4–5 star orders (Welch's t=56.1167, p=0.00e+00, Cohen's d=0.6451).

**Business Recommendation:** Penalize chronic late-shipping sellers in search ranking and enforce a 48-hour dispatch SLA; re-calibrate overly optimistic estimated delivery dates on long-haul South-to-Northeast routes.

### 3. Finding
Low-review orders carry a significantly higher freight ratio (21.39%) than 4–5 star orders (20.72%, Welch's t=5.4112, p=6.35e-08).

**Business Recommendation:** Deploy regional fulfillment / seller micro-hubs for heavy, low-ASP categories and introduce cart-level free-shipping thresholds to raise AOV while compressing perceived freight burden.

### 4. Finding
Cancellation rates differ significantly across payment methods (chi2=153.0603, p=5.76e-33, Cramér's V=0.0388): {'boleto': 1.238, 'credit_card': 1.146, 'debit_card': 0.851, 'voucher': 3.618}.

**Business Recommendation:** Add automated PIX/WhatsApp expiry reminders for unpaid boleto/voucher checkouts and instant fallback to credit card or Pix on declined authorizations to recover high-intent orders.
