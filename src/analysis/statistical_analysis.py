"""Exploratory analysis, SciPy hypothesis testing, and chart generation for Olist."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy import stats

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
FIGURES_DIR = PROJECT_ROOT / "reports" / "figures"
REPORTS_DIR = PROJECT_ROOT / "reports"


def _cramers_v(chi2: float, contingency_table: np.ndarray) -> float:
    """Compute bias-corrected Cramér's V effect size for a contingency table."""
    n = contingency_table.sum()
    if n == 0:
        return 0.0
    r, k = contingency_table.shape
    phi2 = chi2 / n
    phi2corr = max(0.0, phi2 - ((k - 1) * (r - 1)) / max(1, (n - 1)))
    rcorr = r - ((r - 1) ** 2) / max(1, (n - 1))
    kcorr = k - ((k - 1) ** 2) / max(1, (n - 1))
    denom = min(kcorr - 1, rcorr - 1)
    return float(np.sqrt(phi2corr / denom)) if denom > 0 else 0.0


def _cohens_d_welch(a: pd.Series, b: pd.Series) -> float:
    """Compute standardized mean difference (Cohen's d using pooled SD)."""
    s1, s2 = a.std(ddof=1), b.std(ddof=1)
    pooled_sd = np.sqrt((s1**2 + s2**2) / 2.0)
    return float((a.mean() - b.mean()) / pooled_sd) if pooled_sd > 0 else 0.0


def run_chi_square_delivery_vs_review(orders: pd.DataFrame) -> dict[str, Any]:
    """Test independence between late delivery and low review scores (1-2 stars)."""
    df = orders[
        (orders["is_delivered"] == 1)
        & orders["is_late"].notna()
        & orders["avg_review_score"].notna()
    ].copy()
    df["delivery_group"] = np.where(df["is_late"] == 1, "Late", "On-Time")
    df["review_group"] = np.where(df["avg_review_score"] <= 2.0, "Low (1-2)", "Satisfied/Neutral (3-5)")

    ct = pd.crosstab(df["delivery_group"], df["review_group"])
    chi2, p_val, dof, _ = stats.chi2_contingency(ct)
    cramers_v = _cramers_v(chi2, ct.to_numpy())

    late_low_rate = float(
        ct.loc["Late", "Low (1-2)"] / ct.loc["Late"].sum()
    )
    ontime_low_rate = float(
        ct.loc["On-Time", "Low (1-2)"] / ct.loc["On-Time"].sum()
    )

    return {
        "test": "Chi-Square Test of Independence: Delivery SLA vs Low Review Score (1-2 stars)",
        "n_orders": int(len(df)),
        "chi2_statistic": round(float(chi2), 4),
        "p_value": float(p_val),
        "dof": int(dof),
        "cramers_v": round(cramers_v, 4),
        "late_low_review_rate_pct": round(late_low_rate * 100, 2),
        "ontime_low_review_rate_pct": round(ontime_low_rate * 100, 2),
        "relative_risk_late_vs_ontime": round(late_low_rate / max(ontime_low_rate, 1e-9), 2),
        "contingency_table": ct.to_dict(),
    }


def run_chi_square_payment_vs_cancellation(orders: pd.DataFrame) -> dict[str, Any]:
    """Test independence between primary payment type and order cancellation."""
    valid_types = ["credit_card", "boleto", "voucher", "debit_card"]
    df = orders[orders["primary_payment_type"].isin(valid_types)].copy()
    df["cancel_group"] = np.where(df["is_canceled"] == 1, "Canceled/Unavailable", "Not Canceled")

    ct = pd.crosstab(df["primary_payment_type"], df["cancel_group"])
    chi2, p_val, dof, _ = stats.chi2_contingency(ct)
    cramers_v = _cramers_v(chi2, ct.to_numpy())

    cancel_rates = {
        ptype: round(float(ct.loc[ptype, "Canceled/Unavailable"] / ct.loc[ptype].sum() * 100), 3)
        for ptype in ct.index
    }
    return {
        "test": "Chi-Square Test of Independence: Primary Payment Type vs Cancellation",
        "n_orders": int(len(df)),
        "chi2_statistic": round(float(chi2), 4),
        "p_value": float(p_val),
        "dof": int(dof),
        "cramers_v": round(cramers_v, 4),
        "cancellation_rate_by_payment_pct": cancel_rates,
        "contingency_table": ct.to_dict(),
    }


def run_welch_delay_on_reviews(orders: pd.DataFrame) -> dict[str, Any]:
    """Welch's t-test comparing delivery delay days between 1-2 star and 4-5 star orders."""
    df = orders[
        (orders["is_delivered"] == 1)
        & orders["delivery_delay_days"].notna()
        & orders["avg_review_score"].notna()
    ].copy()

    low = df[df["avg_review_score"] <= 2.0]["delivery_delay_days"]
    high = df[df["avg_review_score"] >= 4.0]["delivery_delay_days"]

    t_stat, p_val = stats.ttest_ind(low, high, equal_var=False, alternative="greater")
    return {
        "test": "Welch's t-test: Delivery Delay Days (Low 1-2 Stars vs High 4-5 Stars)",
        "n_low_review": int(len(low)),
        "n_high_review": int(len(high)),
        "mean_delay_low_review_days": round(float(low.mean()), 2),
        "sd_delay_low_review_days": round(float(low.std(ddof=1)), 2),
        "mean_delay_high_review_days": round(float(high.mean()), 2),
        "sd_delay_high_review_days": round(float(high.std(ddof=1)), 2),
        "t_statistic": round(float(t_stat), 4),
        "p_value": float(p_val),
        "cohens_d": round(_cohens_d_welch(low, high), 4),
    }


def run_welch_freight_on_reviews(orders: pd.DataFrame) -> dict[str, Any]:
    """Welch's t-test comparing freight ratio between 1-2 star and 4-5 star orders."""
    df = orders[
        (orders["is_delivered"] == 1)
        & orders["order_freight_ratio"].notna()
        & orders["avg_review_score"].notna()
    ].copy()

    low = df[df["avg_review_score"] <= 2.0]["order_freight_ratio"]
    high = df[df["avg_review_score"] >= 4.0]["order_freight_ratio"]

    t_stat, p_val = stats.ttest_ind(low, high, equal_var=False, alternative="two-sided")
    return {
        "test": "Welch's t-test: Freight Ratio (Low 1-2 Stars vs High 4-5 Stars)",
        "n_low_review": int(len(low)),
        "n_high_review": int(len(high)),
        "mean_freight_ratio_low_pct": round(float(low.mean() * 100), 2),
        "sd_freight_ratio_low_pct": round(float(low.std(ddof=1) * 100), 2),
        "mean_freight_ratio_high_pct": round(float(high.mean() * 100), 2),
        "sd_freight_ratio_high_pct": round(float(high.std(ddof=1) * 100), 2),
        "t_statistic": round(float(t_stat), 4),
        "p_value": float(p_val),
        "cohens_d": round(_cohens_d_welch(low, high), 4),
    }


def compute_core_kpis(
    orders: pd.DataFrame, customers: pd.DataFrame, items: pd.DataFrame
) -> dict[str, Any]:
    """Compute headline executive KPIs across the Olist dataset."""
    delivered = orders[orders["is_delivered"] == 1]
    return {
        "total_orders": int(len(orders)),
        "delivered_orders": int(len(delivered)),
        "canceled_or_unavailable_orders": int(orders["is_canceled"].sum()),
        "cancellation_rate_pct": round(float(orders["is_canceled"].mean() * 100), 2),
        "total_order_items": int(len(items)),
        "unique_customers": int(len(customers)),
        "repeat_customers": int(customers["is_repeat_customer"].sum()),
        "repeat_purchase_rate_pct": round(float(customers["is_repeat_customer"].mean() * 100), 2),
        "delivered_gmv_brl": round(float(delivered["order_gmv"].sum()), 2),
        "delivered_net_sales_brl": round(float(delivered["order_items_price"].sum()), 2),
        "delivered_freight_brl": round(float(delivered["order_freight_value"].sum()), 2),
        "aov_brl": round(float(delivered["order_gmv"].mean()), 2),
        "overall_freight_ratio_pct": round(
            float(delivered["order_freight_value"].sum() / delivered["order_gmv"].sum() * 100), 2
        ),
        "on_time_delivery_rate_pct": round(float(delivered["is_on_time"].mean() * 100), 2),
        "avg_delivery_time_days": round(float(delivered["delivery_time_days"].mean()), 2),
        "avg_review_score": round(float(orders["avg_review_score"].mean()), 2),
        "delivered_avg_review_score": round(float(delivered["avg_review_score"].mean()), 2),
    }


def generate_figures(
    orders: pd.DataFrame,
    items: pd.DataFrame,
    customers: pd.DataFrame,
    products: pd.DataFrame,
    dim_date: pd.DataFrame,
    figures_dir: Path = FIGURES_DIR,
) -> list[Path]:
    """Create publication-ready EDA and diagnostic charts."""
    figures_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", palette="deep")
    created: list[Path] = []

    orders_dated = orders.merge(
        dim_date[["date_key", "year_month"]], left_on="purchase_date_key", right_on="date_key", how="left"
    )
    delivered = orders_dated[orders_dated["is_delivered"] == 1].copy()

    # 1. Monthly GMV & On-Time Delivery Rate
    monthly = (
        delivered.groupby("year_month", as_index=False)
        .agg(gmv=("order_gmv", "sum"), on_time_rate=("is_on_time", "mean"), orders=("order_id", "count"))
        .sort_values("year_month")
    )
    # Filter partial edge months with tiny volume (< 100 orders) for clean trend line
    monthly_plot = monthly[monthly["orders"] >= 100].copy()

    fig, ax1 = plt.subplots(figsize=(12, 5))
    ax1.bar(monthly_plot["year_month"], monthly_plot["gmv"] / 1e3, color="#2563EB", alpha=0.82, label="GMV (R$ K)")
    ax1.set_ylabel("Delivered GMV (Thousand BRL)", color="#1E3A8A", fontweight="bold")
    ax1.tick_params(axis="x", rotation=45)

    ax2 = ax1.twinx()
    ax2.plot(
        monthly_plot["year_month"],
        monthly_plot["on_time_rate"] * 100,
        color="#DC2626",
        marker="o",
        linewidth=2.2,
        label="On-Time Delivery %",
    )
    ax2.set_ylabel("On-Time Delivery Rate (%)", color="#991B1B", fontweight="bold")
    ax2.set_ylim(75, 100)
    plt.title("Monthly Delivered GMV vs. On-Time Delivery SLA Rate (2017–2018)", fontweight="bold")
    fig.tight_layout()
    p1 = figures_dir / "01_monthly_gmv_and_sla.png"
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    created.append(p1)

    # 2. Delivery Delay Buckets vs Review Scores
    sla_df = delivered[delivered["delivery_delay_days"].notna() & delivered["avg_review_score"].notna()].copy()
    bins = [-999, -5, 0, 3, 7, 999]
    labels = ["Early (5+ days)", "On-Time (0 to 4d early)", "Late (1-3 days)", "Late (4-7 days)", "Late (8+ days)"]
    sla_df["sla_bucket"] = pd.cut(sla_df["delivery_delay_days"], bins=bins, labels=labels)
    sla_summary = sla_df.groupby("sla_bucket", observed=True, as_index=False).agg(
        avg_score=("avg_review_score", "mean"),
        low_review_pct=("has_low_review", lambda s: s.mean() * 100),
        orders=("order_id", "count"),
    )

    fig, ax1 = plt.subplots(figsize=(10, 5))
    sns.barplot(data=sla_summary, x="sla_bucket", y="low_review_pct", color="#EF4444", alpha=0.85, ax=ax1)
    ax1.set_ylabel("Low Review Rate (1–2 Stars %)", color="#991B1B", fontweight="bold")
    ax1.set_xlabel("Delivery SLA Bucket")
    ax2 = ax1.twinx()
    ax2.plot(
        range(len(sla_summary)),
        sla_summary["avg_score"],
        color="#0F172A",
        marker="D",
        linewidth=2.2,
        label="Avg Review Score",
    )
    ax2.set_ylabel("Average Review Score (1–5)", color="#0F172A", fontweight="bold")
    ax2.set_ylim(1, 5)
    plt.title("Impact of Delivery Delay Severity on Customer Review Scores", fontweight="bold")
    fig.tight_layout()
    p2 = figures_dir / "02_delay_vs_review_score.png"
    fig.savefig(p2, dpi=150)
    plt.close(fig)
    created.append(p2)

    # 3. Payment Method vs Cancellation Rate
    valid_pay = orders[orders["primary_payment_type"].isin(["credit_card", "boleto", "voucher", "debit_card"])]
    pay_summary = (
        valid_pay.groupby("primary_payment_type", as_index=False)
        .agg(
            orders=("order_id", "count"),
            cancel_rate_pct=("is_canceled", lambda s: s.mean() * 100),
            avg_gmv=("order_gmv", "mean"),
        )
        .sort_values("cancel_rate_pct", ascending=False)
    )
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = sns.barplot(data=pay_summary, x="primary_payment_type", y="cancel_rate_pct", hue="primary_payment_type", legend=False, palette="Reds_r", ax=ax)
    for bar, (_, row) in zip(bars.patches, pay_summary.iterrows()):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.08,
            f"{row['cancel_rate_pct']:.2f}%\n(n={row['orders']:,})",
            ha="center",
            va="bottom",
            fontsize=9,
        )
    ax.set_ylabel("Cancellation / Unavailable Rate (%)")
    ax.set_xlabel("Primary Payment Method")
    ax.set_ylim(0, pay_summary["cancel_rate_pct"].max() * 1.28)
    plt.title("Order Cancellation Rate by Primary Payment Method", fontweight="bold")
    fig.tight_layout()
    p3 = figures_dir / "03_payment_vs_cancellation.png"
    fig.savefig(p3, dpi=150)
    plt.close(fig)
    created.append(p3)

    # 4. Customer Cohort Retention Heatmap (Repeat customers by month offset 1..6)
    active_orders = orders[orders["order_status"].isin(["delivered", "shipped", "invoiced", "processing", "approved"])].copy()
    active_orders["order_month"] = pd.to_datetime(active_orders["order_purchase_timestamp"]).dt.to_period("M")
    cust_cohort = customers[["customer_unique_id", "first_order_month"]].copy()
    cust_cohort["cohort_period"] = pd.PeriodIndex(cust_cohort["first_order_month"], freq="M")

    coh = active_orders[["customer_unique_id", "order_month"]].drop_duplicates().merge(
        cust_cohort[["customer_unique_id", "cohort_period"]], on="customer_unique_id", how="inner"
    )
    coh["month_offset"] = (coh["order_month"] - coh["cohort_period"]).apply(lambda x: x.n)
    coh_counts = coh.groupby(["cohort_period", "month_offset"])["customer_unique_id"].nunique().unstack(fill_value=0)
    cohort_sizes = coh_counts[0]
    retention = coh_counts.divide(cohort_sizes, axis=0) * 100
    # Focus on 2017 cohorts with >= 500 customers and offsets 1..6 for clear retention signal
    retention_sub = retention.loc[cohort_sizes >= 500, [c for c in range(1, 7) if c in retention.columns]]
    retention_sub.index = retention_sub.index.astype(str)

    fig, ax = plt.subplots(figsize=(10, 7))
    sns.heatmap(retention_sub, annot=True, fmt=".2f", cmap="YlGnBu", cbar_kws={"label": "Retention (%)"}, ax=ax)
    ax.set_title("Monthly Customer Cohort Retention Rate (%) — Months 1 to 6", fontweight="bold")
    ax.set_xlabel("Months Since First Purchase")
    ax.set_ylabel("Acquisition Cohort Month")
    fig.tight_layout()
    p4 = figures_dir / "04_cohort_retention_heatmap.png"
    fig.savefig(p4, dpi=150)
    plt.close(fig)
    created.append(p4)

    # 5. Top 12 Categories: GMV vs Freight Ratio & Review Score
    cat_df = (
        items.merge(products[["product_id", "product_category_en"]], on="product_id", how="left")
        .merge(orders[["order_id", "is_delivered", "avg_review_score"]], on="order_id", how="inner")
    )
    cat_df = cat_df[cat_df["is_delivered"] == 1]
    top_cats = (
        cat_df.groupby("product_category_en", as_index=False)
        .agg(
            gmv=("total_item_gmv", "sum"),
            avg_freight_ratio=("freight_ratio", lambda s: s.mean() * 100),
            avg_review=("avg_review_score", "mean"),
        )
        .sort_values("gmv", ascending=False)
        .head(12)
    )
    fig, ax = plt.subplots(figsize=(11, 5.5))
    scatter = ax.scatter(
        top_cats["avg_freight_ratio"],
        top_cats["avg_review"],
        s=top_cats["gmv"] / 2500,
        c=top_cats["avg_review"],
        cmap="RdYlGn",
        alpha=0.82,
        edgecolors="#1E293B",
    )
    for _, row in top_cats.iterrows():
        ax.annotate(
            row["product_category_en"].replace("_", " "),
            (row["avg_freight_ratio"], row["avg_review"]),
            fontsize=8,
            xytext=(5, 3),
            textcoords="offset points",
        )
    ax.set_xlabel("Average Freight Ratio (% of Item GMV)")
    ax.set_ylabel("Average Review Score (1–5)")
    ax.set_title("Top 12 Categories by GMV: Freight Burden vs. Customer Satisfaction", fontweight="bold")
    plt.colorbar(scatter, ax=ax, label="Avg Review Score")
    fig.tight_layout()
    p5 = figures_dir / "05_category_freight_and_reviews.png"
    fig.savefig(p5, dpi=150)
    plt.close(fig)
    created.append(p5)

    return created


def build_recommendations(results: dict[str, Any]) -> list[dict[str, str]]:
    """Pair each statistical finding with a concrete business recommendation."""
    deliv = results["chi_square_delivery_vs_review"]
    pay = results["chi_square_payment_vs_cancellation"]
    delay_t = results["welch_delay_on_reviews"]
    freight_t = results["welch_freight_on_reviews"]

    return [
        {
            "finding": (
                f"Late deliveries trigger a {deliv['late_low_review_rate_pct']}% low-review rate (1–2 stars) "
                f"vs. {deliv['ontime_low_review_rate_pct']}% for on-time orders "
                f"({deliv['relative_risk_late_vs_ontime']}x higher risk; "
                f"chi2={deliv['chi2_statistic']:,}, p={deliv['p_value']:.2e}, Cramér's V={deliv['cramers_v']})."
            ),
            "recommendation": (
                "Introduce dynamic carrier SLA buffers by destination state/distance and automated proactive delay alerts "
                "plus partial freight vouchers before estimated delivery dates are breached."
            ),
        },
        {
            "finding": (
                f"Low-review orders (1–2 stars) average {delay_t['mean_delay_low_review_days']} days relative to estimated delivery "
                f"vs. {delay_t['mean_delay_high_review_days']} days for 4–5 star orders "
                f"(Welch's t={delay_t['t_statistic']}, p={delay_t['p_value']:.2e}, Cohen's d={delay_t['cohens_d']})."
            ),
            "recommendation": (
                "Penalize chronic late-shipping sellers in search ranking and enforce a 48-hour dispatch SLA; "
                "re-calibrate overly optimistic estimated delivery dates on long-haul South-to-Northeast routes."
            ),
        },
        {
            "finding": (
                f"Low-review orders carry a significantly higher freight ratio ({freight_t['mean_freight_ratio_low_pct']}%) "
                f"than 4–5 star orders ({freight_t['mean_freight_ratio_high_pct']}%, "
                f"Welch's t={freight_t['t_statistic']}, p={freight_t['p_value']:.2e})."
            ),
            "recommendation": (
                "Deploy regional fulfillment / seller micro-hubs for heavy, low-ASP categories and introduce cart-level "
                "free-shipping thresholds to raise AOV while compressing perceived freight burden."
            ),
        },
        {
            "finding": (
                f"Cancellation rates differ significantly across payment methods "
                f"(chi2={pay['chi2_statistic']}, p={pay['p_value']:.2e}, Cramér's V={pay['cramers_v']}): "
                f"{pay['cancellation_rate_by_payment_pct']}."
            ),
            "recommendation": (
                "Add automated PIX/WhatsApp expiry reminders for unpaid boleto/voucher checkouts and instant fallback "
                "to credit card or Pix on declined authorizations to recover high-intent orders."
            ),
        },
    ]


def run_statistical_analysis(processed_dir: Path = PROCESSED_DIR) -> dict[str, Any]:
    """Run all KPI computations, hypothesis tests, charts, and markdown report export."""
    orders = pd.read_csv(processed_dir / "fact_orders.csv")
    items = pd.read_csv(processed_dir / "fact_order_items.csv")
    customers = pd.read_csv(processed_dir / "dim_customers.csv")
    products = pd.read_csv(processed_dir / "dim_products.csv")
    dim_date = pd.read_csv(processed_dir / "dim_date.csv")

    results: dict[str, Any] = {
        "kpis": compute_core_kpis(orders, customers, items),
        "chi_square_delivery_vs_review": run_chi_square_delivery_vs_review(orders),
        "chi_square_payment_vs_cancellation": run_chi_square_payment_vs_cancellation(orders),
        "welch_delay_on_reviews": run_welch_delay_on_reviews(orders),
        "welch_freight_on_reviews": run_welch_freight_on_reviews(orders),
    }
    results["business_recommendations"] = build_recommendations(results)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = REPORTS_DIR / "statistical_findings.json"
    json_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    generate_figures(orders, items, customers, products, dim_date)

    md_lines = [
        "# Olist Statistical Findings & Business Recommendations",
        "",
        "## Headline KPIs",
    ]
    for k, v in results["kpis"].items():
        md_lines.append(f"- **{k}**: `{v}`")
    md_lines.extend(["", "## Hypothesis Tests & Recommendations", ""])
    for idx, item in enumerate(results["business_recommendations"], start=1):
        md_lines.append(f"### {idx}. Finding")
        md_lines.append(item["finding"])
        md_lines.append("")
        md_lines.append(f"**Business Recommendation:** {item['recommendation']}")
        md_lines.append("")

    (REPORTS_DIR / "statistical_findings.md").write_text("\n".join(md_lines), encoding="utf-8")
    print(f"Saved statistical report to {json_path} and figures to {FIGURES_DIR}")
    return results


if __name__ == "__main__":
    run_statistical_analysis()
