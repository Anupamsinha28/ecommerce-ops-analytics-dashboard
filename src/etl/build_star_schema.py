"""Clean Olist raw CSVs and build star-schema dimension and fact tables."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

BRAZIL_STATE_TO_REGION: dict[str, str] = {
    "SP": "Southeast", "RJ": "Southeast", "MG": "Southeast", "ES": "Southeast",
    "PR": "South", "SC": "South", "RS": "South",
    "BA": "Northeast", "PE": "Northeast", "CE": "Northeast", "MA": "Northeast",
    "PB": "Northeast", "RN": "Northeast", "AL": "Northeast", "PI": "Northeast", "SE": "Northeast",
    "DF": "Center-West", "GO": "Center-West", "MT": "Center-West", "MS": "Center-West",
    "PA": "North", "AM": "North", "RO": "North", "TO": "North",
    "AC": "North", "AP": "North", "RR": "North",
}


def haversine_km(
    lat1: pd.Series, lon1: pd.Series, lat2: pd.Series, lon2: pd.Series
) -> pd.Series:
    """Compute vectorized great-circle distance in kilometers between coordinates."""
    r = 6371.0
    lat1_rad = np.radians(lat1)
    lon1_rad = np.radians(lon1)
    lat2_rad = np.radians(lat2)
    lon2_rad = np.radians(lon2)
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad
    a = np.sin(dlat / 2.0) ** 2 + np.cos(lat1_rad) * np.cos(lat2_rad) * np.sin(dlon / 2.0) ** 2
    c = 2.0 * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    return pd.Series(r * c, index=lat1.index).round(2)


def _normalize_city(series: pd.Series) -> pd.Series:
    """Trim whitespace and title-case city names consistently."""
    return series.astype("string").str.strip().str.title()


def build_dim_geolocation(geo_df: pd.DataFrame) -> pd.DataFrame:
    """Deduplicate geolocation zip prefixes to median lat/lng centroids."""
    geo = geo_df.copy()
    geo["geolocation_zip_code_prefix"] = geo["geolocation_zip_code_prefix"].astype(str).str.zfill(5)
    # Remove obvious coordinate outliers outside Brazil bounding box
    valid_coords = (
        geo["geolocation_lat"].between(-34.0, 6.0)
        & geo["geolocation_lng"].between(-74.0, -32.0)
    )
    geo = geo[valid_coords].copy()
    geo["geolocation_city"] = _normalize_city(geo["geolocation_city"])

    agg = (
        geo.groupby("geolocation_zip_code_prefix", as_index=False)
        .agg(
            latitude=("geolocation_lat", "median"),
            longitude=("geolocation_lng", "median"),
            city=("geolocation_city", lambda s: s.mode().iat[0] if not s.mode().empty else s.iloc[0]),
            state=("geolocation_state", lambda s: s.mode().iat[0] if not s.mode().empty else s.iloc[0]),
        )
        .rename(columns={"geolocation_zip_code_prefix": "zip_code_prefix"})
    )
    agg["latitude"] = agg["latitude"].round(6)
    agg["longitude"] = agg["longitude"].round(6)
    agg["region"] = agg["state"].map(BRAZIL_STATE_TO_REGION).fillna("Unknown")
    return agg


def build_dim_products(products_df: pd.DataFrame, translation_df: pd.DataFrame) -> pd.DataFrame:
    """Clean products table, fix source column typos, and attach English categories."""
    prod = products_df.rename(
        columns={
            "product_name_lenght": "product_name_length",
            "product_description_lenght": "product_description_length",
        }
    ).copy()

    prod = prod.merge(translation_df, on="product_category_name", how="left")
    prod["product_category_pt"] = prod["product_category_name"].fillna("sem_categoria")
    prod["product_category_en"] = (
        prod["product_category_name_english"]
        .fillna(
            prod["product_category_name"].map(
                {
                    "pc_gamer": "pc_gamer",
                    "portateis_cozinha_e_preparadores_de_alimentos": "kitchen_portable_appliances",
                }
            )
        )
        .fillna("uncategorized")
    )

    for col in [
        "product_name_length",
        "product_description_length",
        "product_photos_qty",
    ]:
        prod[col] = pd.to_numeric(prod[col], errors="coerce").round().astype("Int64")

    for col in [
        "product_weight_g",
        "product_length_cm",
        "product_height_cm",
        "product_width_cm",
    ]:
        prod[col] = pd.to_numeric(prod[col], errors="coerce")

    prod["product_volume_cm3"] = (
        prod["product_length_cm"] * prod["product_height_cm"] * prod["product_width_cm"]
    ).round(2)

    cols = [
        "product_id",
        "product_category_pt",
        "product_category_en",
        "product_name_length",
        "product_description_length",
        "product_photos_qty",
        "product_weight_g",
        "product_length_cm",
        "product_height_cm",
        "product_width_cm",
        "product_volume_cm3",
    ]
    return prod[cols].drop_duplicates(subset=["product_id"]).reset_index(drop=True)


def build_dim_sellers(sellers_df: pd.DataFrame, dim_geo: pd.DataFrame) -> pd.DataFrame:
    """Clean sellers table and enrich with region and coordinates."""
    sellers = sellers_df.copy()
    sellers["seller_zip_code_prefix"] = sellers["seller_zip_code_prefix"].astype(str).str.zfill(5)
    sellers["seller_city"] = _normalize_city(sellers["seller_city"])
    sellers["seller_region"] = sellers["seller_state"].map(BRAZIL_STATE_TO_REGION).fillna("Unknown")

    sellers = sellers.merge(
        dim_geo[["zip_code_prefix", "latitude", "longitude"]].rename(
            columns={
                "zip_code_prefix": "seller_zip_code_prefix",
                "latitude": "seller_lat",
                "longitude": "seller_lng",
            }
        ),
        on="seller_zip_code_prefix",
        how="left",
    )
    return sellers.drop_duplicates(subset=["seller_id"]).reset_index(drop=True)


def build_dim_customers(
    customers_df: pd.DataFrame, orders_df: pd.DataFrame, dim_geo: pd.DataFrame
) -> pd.DataFrame:
    """Build person-grain customer dimension keyed on customer_unique_id."""
    cust = customers_df.copy()
    cust["customer_zip_code_prefix"] = cust["customer_zip_code_prefix"].astype(str).str.zfill(5)
    cust["customer_city"] = _normalize_city(cust["customer_city"])
    cust["customer_region"] = cust["customer_state"].map(BRAZIL_STATE_TO_REGION).fillna("Unknown")

    merged = cust.merge(
        orders_df[["order_id", "customer_id", "order_purchase_timestamp"]],
        on="customer_id",
        how="inner",
    )
    merged["order_purchase_timestamp"] = pd.to_datetime(merged["order_purchase_timestamp"])
    merged = merged.sort_values("order_purchase_timestamp")

    dim_cust = (
        merged.groupby("customer_unique_id", as_index=False)
        .agg(
            customer_zip_code_prefix=("customer_zip_code_prefix", "last"),
            customer_city=("customer_city", "last"),
            customer_state=("customer_state", "last"),
            customer_region=("customer_region", "last"),
            first_order_timestamp=("order_purchase_timestamp", "min"),
            last_order_timestamp=("order_purchase_timestamp", "max"),
            total_orders=("order_id", "nunique"),
        )
    )
    dim_cust["first_order_date"] = dim_cust["first_order_timestamp"].dt.date
    dim_cust["first_order_month"] = dim_cust["first_order_timestamp"].dt.strftime("%Y-%m")
    dim_cust["is_repeat_customer"] = (dim_cust["total_orders"] > 1).astype(int)

    dim_cust = dim_cust.merge(
        dim_geo[["zip_code_prefix", "latitude", "longitude"]].rename(
            columns={
                "zip_code_prefix": "customer_zip_code_prefix",
                "latitude": "customer_lat",
                "longitude": "customer_lng",
            }
        ),
        on="customer_zip_code_prefix",
        how="left",
    )
    return dim_cust.reset_index(drop=True)


def build_dim_date(orders_df: pd.DataFrame, reviews_df: pd.DataFrame) -> pd.DataFrame:
    """Create contiguous calendar dimension covering all order and review dates."""
    date_candidates = pd.concat(
        [
            pd.to_datetime(orders_df["order_purchase_timestamp"], errors="coerce"),
            pd.to_datetime(orders_df["order_delivered_customer_date"], errors="coerce"),
            pd.to_datetime(orders_df["order_estimated_delivery_date"], errors="coerce"),
            pd.to_datetime(reviews_df["review_creation_date"], errors="coerce"),
        ],
        ignore_index=True,
    ).dropna()

    start_date = date_candidates.min().normalize()
    end_date = date_candidates.max().normalize()
    dates = pd.date_range(start=start_date, end=end_date, freq="D")

    dim_date = pd.DataFrame({"full_date": dates})
    dim_date["date_key"] = dim_date["full_date"].dt.strftime("%Y%m%d").astype(int)
    dim_date["year"] = dim_date["full_date"].dt.year
    dim_date["quarter"] = dim_date["full_date"].dt.quarter
    dim_date["month"] = dim_date["full_date"].dt.month
    dim_date["month_name"] = dim_date["full_date"].dt.strftime("%b")
    dim_date["year_month"] = dim_date["full_date"].dt.strftime("%Y-%m")
    dim_date["week_of_year"] = dim_date["full_date"].dt.isocalendar().week.astype(int)
    dim_date["day_of_week"] = dim_date["full_date"].dt.day_of_week + 1  # 1=Mon..7=Sun
    dim_date["day_name"] = dim_date["full_date"].dt.strftime("%a")
    dim_date["is_weekend"] = (dim_date["day_of_week"] >= 6).astype(int)
    dim_date["full_date"] = dim_date["full_date"].dt.date

    return dim_date[
        [
            "date_key", "full_date", "year", "quarter", "month", "month_name",
            "year_month", "week_of_year", "day_of_week", "day_name", "is_weekend",
        ]
    ]


def build_fact_reviews(
    reviews_df: pd.DataFrame, orders_cust_map: pd.DataFrame
) -> pd.DataFrame:
    """Clean reviews, deduplicate exact review/order pairs, and add text/score flags."""
    rev = reviews_df.copy()
    rev["review_creation_date"] = pd.to_datetime(rev["review_creation_date"], errors="coerce")
    rev["review_answer_timestamp"] = pd.to_datetime(rev["review_answer_timestamp"], errors="coerce")
    rev = rev.sort_values(["review_creation_date", "review_answer_timestamp"])
    rev = rev.drop_duplicates(subset=["review_id", "order_id"], keep="last")

    rev = rev.merge(orders_cust_map, on="order_id", how="inner")
    rev["review_date_key"] = (
        rev["review_creation_date"].dt.strftime("%Y%m%d").astype("Int64")
    )
    rev["is_low_review"] = rev["review_score"].isin([1, 2]).astype(int)
    rev["has_comment_title"] = rev["review_comment_title"].notna().astype(int)
    rev["has_comment_message"] = rev["review_comment_message"].notna().astype(int)
    rev["comment_length"] = rev["review_comment_message"].fillna("").str.len().astype(int)

    cols = [
        "review_id",
        "order_id",
        "customer_unique_id",
        "review_date_key",
        "review_score",
        "is_low_review",
        "has_comment_title",
        "has_comment_message",
        "comment_length",
        "review_creation_date",
        "review_answer_timestamp",
    ]
    return rev[cols].reset_index(drop=True)


def build_fact_payments(
    payments_df: pd.DataFrame, orders_cust_map: pd.DataFrame
) -> pd.DataFrame:
    """Build payment fact table enriched with customer_unique_id and purchase_date_key."""
    pay = payments_df.copy()
    pay = pay.merge(orders_cust_map, on="order_id", how="inner")
    pay["payment_value"] = pd.to_numeric(pay["payment_value"], errors="coerce").round(2)
    pay["payment_installments"] = pd.to_numeric(pay["payment_installments"], errors="coerce").astype(int)
    cols = [
        "order_id",
        "payment_sequential",
        "customer_unique_id",
        "purchase_date_key",
        "payment_type",
        "payment_installments",
        "payment_value",
    ]
    return pay[cols].reset_index(drop=True)


def build_fact_order_items(
    items_df: pd.DataFrame,
    orders_cust_map: pd.DataFrame,
    dim_customers: pd.DataFrame,
    dim_sellers: pd.DataFrame,
) -> pd.DataFrame:
    """Build order-item grain fact table with freight ratio and seller-customer distance."""
    items = items_df.copy()
    items["shipping_limit_date"] = pd.to_datetime(items["shipping_limit_date"], errors="coerce")
    items["price"] = pd.to_numeric(items["price"], errors="coerce").round(2)
    items["freight_value"] = pd.to_numeric(items["freight_value"], errors="coerce").round(2)
    items["total_item_gmv"] = (items["price"] + items["freight_value"]).round(2)
    items["freight_ratio"] = np.where(
        items["total_item_gmv"] > 0,
        (items["freight_value"] / items["total_item_gmv"]).round(4),
        0.0,
    )

    items = items.merge(orders_cust_map, on="order_id", how="inner")
    items = items.merge(
        dim_customers[["customer_unique_id", "customer_lat", "customer_lng"]],
        on="customer_unique_id",
        how="left",
    )
    items = items.merge(
        dim_sellers[["seller_id", "seller_lat", "seller_lng"]],
        on="seller_id",
        how="left",
    )
    items["seller_customer_distance_km"] = haversine_km(
        items["seller_lat"], items["seller_lng"], items["customer_lat"], items["customer_lng"]
    )

    cols = [
        "order_id",
        "order_item_id",
        "product_id",
        "seller_id",
        "customer_unique_id",
        "purchase_date_key",
        "shipping_limit_date",
        "price",
        "freight_value",
        "total_item_gmv",
        "freight_ratio",
        "seller_customer_distance_km",
    ]
    return items[cols].reset_index(drop=True)


def build_fact_orders(
    orders_df: pd.DataFrame,
    customers_df: pd.DataFrame,
    fact_items: pd.DataFrame,
    fact_payments: pd.DataFrame,
    fact_reviews: pd.DataFrame,
) -> pd.DataFrame:
    """Build order-grain fact table with SLA metrics and pre-aggregated financials."""
    orders = orders_df.copy()
    ts_cols = [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
    for col in ts_cols:
        orders[col] = pd.to_datetime(orders[col], errors="coerce")

    orders = orders.merge(
        customers_df[["customer_id", "customer_unique_id"]], on="customer_id", how="left"
    )
    orders["purchase_date_key"] = (
        orders["order_purchase_timestamp"].dt.strftime("%Y%m%d").astype(int)
    )
    orders["is_delivered"] = (orders["order_status"] == "delivered").astype(int)
    orders["is_canceled"] = orders["order_status"].isin(["canceled", "unavailable"]).astype(int)

    orders["approval_time_hours"] = (
        (orders["order_approved_at"] - orders["order_purchase_timestamp"]).dt.total_seconds()
        / 3600.0
    ).round(2)

    delivered_mask = orders["order_delivered_customer_date"].notna()
    orders["delivery_time_days"] = np.where(
        delivered_mask,
        (
            orders["order_delivered_customer_date"] - orders["order_purchase_timestamp"]
        ).dt.total_seconds()
        / 86400.0,
        np.nan,
    ).round(2)

    orders["estimated_time_days"] = (
        (
            orders["order_estimated_delivery_date"] - orders["order_purchase_timestamp"]
        ).dt.total_seconds()
        / 86400.0
    ).round(2)

    # Compare calendar dates for delivery SLA (Olist estimated date is midnight-truncated)
    delivered_date = orders["order_delivered_customer_date"].dt.normalize()
    estimated_date = orders["order_estimated_delivery_date"].dt.normalize()
    orders["delivery_delay_days"] = np.where(
        delivered_mask, (delivered_date - estimated_date).dt.days, np.nan
    )
    orders["is_late"] = np.where(
        delivered_mask, (orders["delivery_delay_days"] > 0).astype(float), np.nan
    )
    orders["is_on_time"] = np.where(
        delivered_mask, (orders["delivery_delay_days"] <= 0).astype(float), np.nan
    )

    # Aggregate order items safely at order grain
    item_agg = fact_items.groupby("order_id", as_index=False).agg(
        order_item_count=("order_item_id", "count"),
        order_items_price=("price", "sum"),
        order_freight_value=("freight_value", "sum"),
        order_gmv=("total_item_gmv", "sum"),
    )
    item_agg["order_freight_ratio"] = np.where(
        item_agg["order_gmv"] > 0,
        (item_agg["order_freight_value"] / item_agg["order_gmv"]).round(4),
        np.nan,
    )

    # Aggregate payments (pick highest-value payment type as primary payment method)
    pay_sorted = fact_payments.sort_values(
        ["order_id", "payment_value", "payment_sequential"], ascending=[True, False, True]
    )
    pay_agg = pay_sorted.groupby("order_id", as_index=False).agg(
        total_payment_value=("payment_value", "sum"),
        primary_payment_type=("payment_type", "first"),
        max_payment_installments=("payment_installments", "max"),
    )

    # Aggregate reviews cleanly at order grain
    rev_agg = fact_reviews.groupby("order_id", as_index=False).agg(
        avg_review_score=("review_score", "mean"),
    )
    rev_agg["avg_review_score"] = rev_agg["avg_review_score"].round(2)
    rev_agg["has_low_review"] = (rev_agg["avg_review_score"] <= 2.0).astype(int)

    orders = (
        orders.merge(item_agg, on="order_id", how="left")
        .merge(pay_agg, on="order_id", how="left")
        .merge(rev_agg, on="order_id", how="left")
    )

    orders["order_item_count"] = orders["order_item_count"].fillna(0).astype(int)
    orders["max_payment_installments"] = (
        pd.to_numeric(orders["max_payment_installments"], errors="coerce").round().astype("Int64")
    )
    orders["has_low_review"] = (
        pd.to_numeric(orders["has_low_review"], errors="coerce").round().astype("Int64")
    )
    for col in ["order_items_price", "order_freight_value", "order_gmv", "total_payment_value"]:
        orders[col] = orders[col].round(2)

    cols = [
        "order_id",
        "customer_unique_id",
        "customer_id",
        "purchase_date_key",
        "order_status",
        "is_delivered",
        "is_canceled",
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
        "approval_time_hours",
        "delivery_time_days",
        "estimated_time_days",
        "delivery_delay_days",
        "is_late",
        "is_on_time",
        "order_item_count",
        "order_items_price",
        "order_freight_value",
        "order_gmv",
        "order_freight_ratio",
        "total_payment_value",
        "primary_payment_type",
        "max_payment_installments",
        "avg_review_score",
        "has_low_review",
    ]
    return orders[cols].reset_index(drop=True)


def run_etl(raw_dir: Path = RAW_DIR, processed_dir: Path = PROCESSED_DIR) -> dict[str, pd.DataFrame]:
    """Execute full star-schema transformation and export CSVs to processed_dir."""
    processed_dir.mkdir(parents=True, exist_ok=True)

    orders_raw = pd.read_csv(raw_dir / "olist_orders_dataset.csv")
    customers_raw = pd.read_csv(raw_dir / "olist_customers_dataset.csv")
    items_raw = pd.read_csv(raw_dir / "olist_order_items_dataset.csv")
    payments_raw = pd.read_csv(raw_dir / "olist_order_payments_dataset.csv")
    reviews_raw = pd.read_csv(raw_dir / "olist_order_reviews_dataset.csv")
    products_raw = pd.read_csv(raw_dir / "olist_products_dataset.csv")
    sellers_raw = pd.read_csv(raw_dir / "olist_sellers_dataset.csv")
    geo_raw = pd.read_csv(raw_dir / "olist_geolocation_dataset.csv")
    trans_raw = pd.read_csv(raw_dir / "product_category_name_translation.csv")

    dim_geolocation = build_dim_geolocation(geo_raw)
    dim_products = build_dim_products(products_raw, trans_raw)
    dim_sellers = build_dim_sellers(sellers_raw, dim_geolocation)
    dim_customers = build_dim_customers(customers_raw, orders_raw, dim_geolocation)
    dim_date = build_dim_date(orders_raw, reviews_raw)

    orders_cust_map = orders_raw[["order_id", "customer_id", "order_purchase_timestamp"]].merge(
        customers_raw[["customer_id", "customer_unique_id"]], on="customer_id", how="left"
    )
    orders_cust_map["purchase_date_key"] = (
        pd.to_datetime(orders_cust_map["order_purchase_timestamp"]).dt.strftime("%Y%m%d").astype(int)
    )
    orders_cust_map = orders_cust_map[["order_id", "customer_unique_id", "purchase_date_key"]]

    fact_reviews = build_fact_reviews(reviews_raw, orders_cust_map[["order_id", "customer_unique_id"]])
    fact_payments = build_fact_payments(payments_raw, orders_cust_map)
    fact_order_items = build_fact_order_items(items_raw, orders_cust_map, dim_customers, dim_sellers)
    fact_orders = build_fact_orders(
        orders_raw, customers_raw, fact_order_items, fact_payments, fact_reviews
    )

    tables = {
        "dim_date": dim_date,
        "dim_geolocation": dim_geolocation,
        "dim_customers": dim_customers,
        "dim_sellers": dim_sellers,
        "dim_products": dim_products,
        "fact_orders": fact_orders,
        "fact_order_items": fact_order_items,
        "fact_payments": fact_payments,
        "fact_reviews": fact_reviews,
    }

    for name, df in tables.items():
        out_path = processed_dir / f"{name}.csv"
        df.to_csv(out_path, index=False)
        print(f"Saved {name}: {len(df):,} rows x {len(df.columns)} cols -> {out_path.name}")

    return tables


if __name__ == "__main__":
    run_etl()
