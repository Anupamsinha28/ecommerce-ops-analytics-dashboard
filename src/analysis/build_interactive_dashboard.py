"""Generate an interactive multi-page HTML dashboard preview mirroring the Power BI spec."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
REPORTS_DIR = PROJECT_ROOT / "reports"


def build_interactive_dashboard(
    processed_dir: Path = PROCESSED_DIR,
    output_path: Path = REPORTS_DIR / "dashboard_preview.html",
) -> Path:
    """Build a 4-page interactive HTML dashboard preview matching Power BI pages."""
    orders = pd.read_csv(processed_dir / "fact_orders.csv")
    items = pd.read_csv(processed_dir / "fact_order_items.csv")
    customers = pd.read_csv(processed_dir / "dim_customers.csv")
    sellers = pd.read_csv(processed_dir / "dim_sellers.csv")
    products = pd.read_csv(processed_dir / "dim_products.csv")
    dim_date = pd.read_csv(processed_dir / "dim_date.csv")

    stats_path = REPORTS_DIR / "statistical_findings.json"
    findings = json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.exists() else {}

    orders = orders.merge(
        dim_date[["date_key", "year_month"]], left_on="purchase_date_key", right_on="date_key", how="left"
    ).merge(
        customers[["customer_unique_id", "customer_region", "customer_state", "first_order_month"]],
        on="customer_unique_id",
        how="left",
    )
    delivered = orders[orders["is_delivered"] == 1].copy()

    # KPI values
    total_orders = len(orders)
    delivered_count = len(delivered)
    gmv = delivered["order_gmv"].sum()
    aov = delivered["order_gmv"].mean()
    on_time_rate = delivered["is_on_time"].mean() * 100
    freight_ratio = (delivered["order_freight_value"].sum() / gmv) * 100
    repeat_rate = customers["is_repeat_customer"].mean() * 100
    avg_review = orders["avg_review_score"].mean()
    cancel_rate = orders["is_canceled"].mean() * 100

    # --- Page 1 Charts: Executive Sales Overview ---
    monthly = (
        delivered.groupby("year_month", as_index=False)
        .agg(gmv=("order_gmv", "sum"), orders=("order_id", "count"), aov=("order_gmv", "mean"))
        .sort_values("year_month")
    )
    monthly = monthly[monthly["orders"] >= 100]
    monthly["rolling_3m"] = monthly["gmv"].rolling(3, min_periods=1).mean()

    fig_p1_trend = make_subplots(specs=[[{"secondary_y": True}]])
    fig_p1_trend.add_trace(
        go.Bar(x=monthly["year_month"], y=monthly["gmv"], name="Delivered GMV (R$)", marker_color="#2563EB"),
        secondary_y=False,
    )
    fig_p1_trend.add_trace(
        go.Scatter(
            x=monthly["year_month"],
            y=monthly["rolling_3m"],
            name="3M Rolling Avg GMV",
            line=dict(color="#0F766E", width=3),
        ),
        secondary_y=False,
    )
    fig_p1_trend.add_trace(
        go.Scatter(
            x=monthly["year_month"],
            y=monthly["orders"],
            name="Delivered Orders",
            line=dict(color="#F59E0B", width=2, dash="dot"),
        ),
        secondary_y=True,
    )
    fig_p1_trend.update_layout(
        title="Monthly Delivered GMV, 3M Rolling Average & Order Volume",
        height=380,
        margin=dict(l=40, r=40, t=50, b=40),
        legend=dict(orientation="h", y=1.12),
        template="plotly_white",
    )

    items_enriched = (
        items.merge(products[["product_id", "product_category_en"]], on="product_id", how="left")
        .merge(orders[["order_id", "is_delivered", "is_on_time", "avg_review_score"]], on="order_id", how="inner")
    )
    items_deliv = items_enriched[items_enriched["is_delivered"] == 1]

    top_cats = (
        items_deliv.groupby("product_category_en", as_index=False)
        .agg(gmv=("total_item_gmv", "sum"), avg_review=("avg_review_score", "mean"))
        .sort_values("gmv", ascending=False)
        .head(10)
        .sort_values("gmv", ascending=True)
    )
    fig_p1_cat = go.Figure(
        go.Bar(
            x=top_cats["gmv"],
            y=top_cats["product_category_en"].str.replace("_", " "),
            orientation="h",
            marker=dict(
                color=top_cats["avg_review"],
                colorscale="RdYlGn",
                cmin=3.5,
                cmax=4.5,
                colorbar=dict(title="Avg Review"),
            ),
            text=top_cats["gmv"].map(lambda v: f"R$ {v/1e3:,.0f}K"),
            textposition="outside",
        )
    )
    fig_p1_cat.update_layout(
        title="Top 10 Product Categories by GMV (Colored by Avg Review Score)",
        height=380,
        margin=dict(l=160, r=50, t=50, b=40),
        template="plotly_white",
    )

    reg_df = (
        delivered.groupby("customer_region", as_index=False)
        .agg(gmv=("order_gmv", "sum"), on_time=("is_on_time", lambda s: s.mean() * 100))
        .sort_values("gmv", ascending=False)
    )
    fig_p1_reg = go.Figure(
        go.Bar(
            x=reg_df["customer_region"],
            y=reg_df["gmv"],
            marker_color="#0284C7",
            text=reg_df["on_time"].map(lambda v: f"{v:.1f}% SLA"),
            textposition="outside",
        )
    )
    fig_p1_reg.update_layout(
        title="Delivered GMV & On-Time SLA by Brazilian Macro-Region",
        height=340,
        margin=dict(l=40, r=20, t=50, b=40),
        template="plotly_white",
    )

    # --- Page 2 Charts: Logistics SLA & Freight ---
    sla_df = delivered[delivered["delivery_delay_days"].notna() & delivered["avg_review_score"].notna()].copy()
    bins = [-999, -5, 0, 3, 7, 999]
    labels = ["Early (5+d)", "On-Time (0–4d)", "Late (1–3d)", "Late (4–7d)", "Late (8+d)"]
    sla_df["bucket"] = pd.cut(sla_df["delivery_delay_days"], bins=bins, labels=labels)
    sla_grp = sla_df.groupby("bucket", observed=True, as_index=False).agg(
        low_pct=("has_low_review", lambda s: s.mean() * 100),
        avg_score=("avg_review_score", "mean"),
        orders=("order_id", "count"),
    )
    fig_p2_sla = make_subplots(specs=[[{"secondary_y": True}]])
    fig_p2_sla.add_trace(
        go.Bar(x=sla_grp["bucket"].astype(str), y=sla_grp["low_pct"], name="Low Review Rate (%)", marker_color="#DC2626"),
        secondary_y=False,
    )
    fig_p2_sla.add_trace(
        go.Scatter(
            x=sla_grp["bucket"].astype(str),
            y=sla_grp["avg_score"],
            name="Avg Review Score",
            line=dict(color="#0F172A", width=3),
            marker=dict(size=9),
        ),
        secondary_y=True,
    )
    fig_p2_sla.update_layout(
        title="Delivery Delay Severity vs. Low Review Rate & Avg Score",
        height=380,
        margin=dict(l=40, r=40, t=50, b=40),
        template="plotly_white",
    )

    cat_freight = (
        items_deliv.groupby("product_category_en", as_index=False)
        .agg(
            gmv=("total_item_gmv", "sum"),
            freight_pct=("freight_ratio", lambda s: s.mean() * 100),
            avg_review=("avg_review_score", "mean"),
        )
        .sort_values("gmv", ascending=False)
        .head(20)
    )
    fig_p2_freight = go.Figure(
        go.Scatter(
            x=cat_freight["freight_pct"],
            y=cat_freight["avg_review"],
            mode="markers+text",
            text=cat_freight["product_category_en"].str.slice(0, 14),
            textposition="top center",
            marker=dict(
                size=np.clip(cat_freight["gmv"] / 35000, 10, 48),
                color=cat_freight["avg_review"],
                colorscale="RdYlGn",
                showscale=True,
            ),
        )
    )
    fig_p2_freight.update_layout(
        title="Top 20 Categories: Freight Burden (%) vs. Customer Satisfaction",
        xaxis_title="Average Freight Ratio (%)",
        yaxis_title="Average Review Score",
        height=380,
        margin=dict(l=50, r=30, t=50, b=40),
        template="plotly_white",
    )

    # --- Page 3 Charts: Payments, Cancellations & Cohort Retention ---
    valid_pay = orders[orders["primary_payment_type"].isin(["credit_card", "boleto", "voucher", "debit_card"])]
    pay_grp = valid_pay.groupby("primary_payment_type", as_index=False).agg(
        orders=("order_id", "count"),
        cancel_pct=("is_canceled", lambda s: s.mean() * 100),
        avg_gmv=("order_gmv", "mean"),
    )
    fig_p3_pay = go.Figure(
        go.Bar(
            x=pay_grp["primary_payment_type"],
            y=pay_grp["cancel_pct"],
            marker_color=["#DC2626" if x > 1.5 else "#2563EB" for x in pay_grp["cancel_pct"]],
            text=pay_grp["cancel_pct"].map(lambda v: f"{v:.2f}%"),
            textposition="outside",
        )
    )
    fig_p3_pay.update_layout(
        title="Cancellation Rate (%) by Primary Payment Method",
        yaxis_title="Cancellation Rate (%)",
        height=360,
        margin=dict(l=40, r=20, t=50, b=40),
        template="plotly_white",
    )

    active_orders = orders[orders["order_status"].isin(["delivered", "shipped", "invoiced", "processing", "approved"])].copy()
    active_orders["order_month"] = pd.to_datetime(active_orders["order_purchase_timestamp"]).dt.to_period("M")
    cust_c = customers[["customer_unique_id", "first_order_month"]].copy()
    cust_c["cohort_period"] = pd.PeriodIndex(cust_c["first_order_month"], freq="M")
    coh = active_orders[["customer_unique_id", "order_month"]].drop_duplicates().merge(
        cust_c[["customer_unique_id", "cohort_period"]], on="customer_unique_id", how="inner"
    )
    coh["offset"] = (coh["order_month"] - coh["cohort_period"]).apply(lambda x: x.n)
    coh_counts = coh.groupby(["cohort_period", "offset"])["customer_unique_id"].nunique().unstack(fill_value=0)
    coh_ret = (coh_counts.divide(coh_counts[0], axis=0) * 100).loc[
        coh_counts[0] >= 500, [c for c in range(1, 7) if c in coh_counts.columns]
    ]
    fig_p3_coh = go.Figure(
        go.Heatmap(
            z=coh_ret.values.round(2),
            x=[f"Month +{c}" for c in coh_ret.columns],
            y=coh_ret.index.astype(str),
            colorscale="YlGnBu",
            text=np.vectorize(lambda v: f"{v:.2f}%")(coh_ret.values),
            texttemplate="%{text}",
        )
    )
    fig_p3_coh.update_layout(
        title="Customer Cohort Retention Rate (%) — Months 1 to 6",
        height=420,
        margin=dict(l=80, r=30, t=50, b=40),
        template="plotly_white",
    )

    # --- Page 4: Top Sellers Table (Interactive Drill-Through Preview) ---
    seller_stats = (
        items_deliv.groupby("seller_id", as_index=False)
        .agg(
            orders=("order_id", "nunique"),
            items=("order_item_id", "count"),
            gmv=("total_item_gmv", "sum"),
            freight_ratio=("freight_ratio", lambda s: s.mean() * 100),
            on_time=("is_on_time", lambda s: s.mean() * 100),
            avg_review=("avg_review_score", "mean"),
        )
        .merge(sellers[["seller_id", "seller_city", "seller_state", "seller_region"]], on="seller_id", how="left")
        .sort_values("gmv", ascending=False)
        .head(25)
    )
    seller_rows_html = "\n".join(
        f"<tr><td><code>{r.seller_id[:12]}...</code></td><td>{r.seller_city}</td><td>{r.seller_state}</td>"
        f"<td>{r.seller_region}</td><td>{r.orders:,}</td><td>R$ {r.gmv:,.2f}</td>"
        f"<td>{r.on_time:.1f}%</td><td>{r.freight_ratio:.1f}%</td><td>{r.avg_review:.2f}</td></tr>"
        for r in seller_stats.itertuples()
    )

    recs_html = ""
    if "business_recommendations" in findings:
        recs_html = "\n".join(
            f"<div class='rec-card'><strong>Finding:</strong> {item['finding']}<br>"
            f"<strong>Recommendation:</strong> {item['recommendation']}</div>"
            for item in findings["business_recommendations"]
        )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Olist E-Commerce Operations & Customer Analytics Dashboard</title>
<script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>
<style>
  body {{ font-family: 'Segoe UI', system-ui, sans-serif; margin: 0; background: #F8FAFC; color: #0F172A; }}
  header {{ background: #0F172A; color: #FFFFFF; padding: 18px 28px; display: flex; justify-content: space-between; align-items: center; }}
  header h1 {{ margin: 0; font-size: 20px; }}
  header span {{ color: #94A3B8; font-size: 13px; }}
  nav {{ background: #FFFFFF; border-bottom: 1px solid #E2E8F0; padding: 0 28px; display: flex; gap: 8px; }}
  nav button {{ background: none; border: none; padding: 14px 18px; font-size: 14px; font-weight: 600; color: #475569; cursor: pointer; border-bottom: 3px solid transparent; }}
  nav button.active {{ color: #2563EB; border-bottom-color: #2563EB; }}
  main {{ max-width: 1320px; margin: 22px auto; padding: 0 24px 40px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 14px; margin-bottom: 20px; }}
  .kpi-card {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; padding: 14px 16px; box-shadow: 0 1px 2px rgba(15,23,42,0.04); }}
  .kpi-label {{ font-size: 12px; color: #64748B; text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi-value {{ font-size: 24px; font-weight: 700; margin-top: 6px; color: #0F172A; }}
  .chart-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(520px, 1fr)); gap: 18px; }}
  .panel {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; padding: 14px; }}
  .page {{ display: none; }}
  .page.active {{ display: block; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #E2E8F0; text-align: left; }}
  th {{ background: #F1F5F9; font-weight: 600; }}
  .rec-card {{ background: #EFF6FF; border-left: 4px solid #2563EB; padding: 12px 16px; border-radius: 6px; margin-bottom: 12px; font-size: 14px; line-height: 1.5; }}
</style>
</head>
<body>
<header>
  <div>
    <h1>Olist E-Commerce Operations & Customer Analytics</h1>
    <span>Interactive Star-Schema Preview (Mirroring Power BI Multi-Page Spec)</span>
  </div>
  <span>~100K Orders | 9 Relational Tables | Brazil (2016–2018)</span>
</header>
<nav>
  <button class="active" onclick="showPage('p1', this)">1. Executive Sales Overview</button>
  <button onclick="showPage('p2', this)">2. Logistics SLA & Freight</button>
  <button onclick="showPage('p3', this)">3. Retention, Payments & Reviews</button>
  <button onclick="showPage('p4', this)">4. Top Sellers & Recommendations</button>
</nav>
<main>
  <div class="kpi-grid">
    <div class="kpi-card"><div class="kpi-label">Delivered GMV</div><div class="kpi-value">R$ {gmv/1e6:,.2f}M</div></div>
    <div class="kpi-card"><div class="kpi-label">Delivered Orders</div><div class="kpi-value">{delivered_count:,}</div></div>
    <div class="kpi-card"><div class="kpi-label">AOV (Delivered)</div><div class="kpi-value">R$ {aov:,.2f}</div></div>
    <div class="kpi-card"><div class="kpi-label">On-Time Delivery</div><div class="kpi-value">{on_time_rate:.2f}%</div></div>
    <div class="kpi-card"><div class="kpi-label">Freight Ratio</div><div class="kpi-value">{freight_ratio:.2f}%</div></div>
    <div class="kpi-card"><div class="kpi-label">Repeat Purchase</div><div class="kpi-value">{repeat_rate:.2f}%</div></div>
    <div class="kpi-card"><div class="kpi-label">Avg Review Score</div><div class="kpi-value">{avg_review:.2f} / 5</div></div>
    <div class="kpi-card"><div class="kpi-label">Cancellation Rate</div><div class="kpi-value">{cancel_rate:.2f}%</div></div>
  </div>

  <section id="p1" class="page active">
    <div class="chart-grid">
      <div class="panel" id="chart_p1_trend"></div>
      <div class="panel" id="chart_p1_cat"></div>
      <div class="panel" id="chart_p1_reg" style="grid-column: 1 / -1;"></div>
    </div>
  </section>

  <section id="p2" class="page">
    <div class="chart-grid">
      <div class="panel" id="chart_p2_sla"></div>
      <div class="panel" id="chart_p2_freight"></div>
    </div>
  </section>

  <section id="p3" class="page">
    <div class="chart-grid">
      <div class="panel" id="chart_p3_pay"></div>
      <div class="panel" id="chart_p3_coh"></div>
    </div>
  </section>

  <section id="p4" class="page">
    <div class="panel" style="margin-bottom: 18px;">
      <h3 style="margin-top:0;">Statistical Findings & Business Recommendations</h3>
      {recs_html}
    </div>
    <div class="panel">
      <h3 style="margin-top:0;">Top 25 Sellers by Delivered GMV (Drill-Through Candidate Metrics)</h3>
      <table>
        <thead>
          <tr>
            <th>Seller ID</th><th>City</th><th>State</th><th>Region</th>
            <th>Orders</th><th>GMV</th><th>On-Time SLA</th><th>Freight Ratio</th><th>Avg Review</th>
          </tr>
        </thead>
        <tbody>{seller_rows_html}</tbody>
      </table>
    </div>
  </section>
</main>
<script>
const p1Trend = {fig_p1_trend.to_json()};
const p1Cat = {fig_p1_cat.to_json()};
const p1Reg = {fig_p1_reg.to_json()};
const p2Sla = {fig_p2_sla.to_json()};
const p2Freight = {fig_p2_freight.to_json()};
const p3Pay = {fig_p3_pay.to_json()};
const p3Coh = {fig_p3_coh.to_json()};

Plotly.newPlot('chart_p1_trend', p1Trend.data, p1Trend.layout, {{responsive: true}});
Plotly.newPlot('chart_p1_cat', p1Cat.data, p1Cat.layout, {{responsive: true}});
Plotly.newPlot('chart_p1_reg', p1Reg.data, p1Reg.layout, {{responsive: true}});
Plotly.newPlot('chart_p2_sla', p2Sla.data, p2Sla.layout, {{responsive: true}});
Plotly.newPlot('chart_p2_freight', p2Freight.data, p2Freight.layout, {{responsive: true}});
Plotly.newPlot('chart_p3_pay', p3Pay.data, p3Pay.layout, {{responsive: true}});
Plotly.newPlot('chart_p3_coh', p3Coh.data, p3Coh.layout, {{responsive: true}});

function showPage(id, btn) {{
  document.querySelectorAll('.page').forEach(el => el.classList.remove('active'));
  document.querySelectorAll('nav button').forEach(el => el.classList.remove('active'));
  document.getElementById(id).classList.add('active');
  btn.classList.add('active');
  window.dispatchEvent(new Event('resize'));
}}
</script>
</body>
</html>
"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    print(f"Interactive dashboard preview saved to {output_path}")
    return output_path


if __name__ == "__main__":
    build_interactive_dashboard()
