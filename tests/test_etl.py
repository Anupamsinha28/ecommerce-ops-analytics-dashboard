"""Unit tests for Olist star-schema ETL transformations."""

from __future__ import annotations

import pandas as pd
import pytest

from src.etl.build_star_schema import (
    build_dim_customers,
    build_dim_geolocation,
    build_dim_products,
    build_fact_order_items,
    build_fact_orders,
    build_fact_payments,
    build_fact_reviews,
    haversine_km,
)


def test_haversine_known_distance():
    # Sao Paulo (-23.5505, -46.6333) to Rio de Janeiro (-22.9068, -43.1729) ~ 357 km
    dist = haversine_km(
        pd.Series([-23.5505]),
        pd.Series([-46.6333]),
        pd.Series([-22.9068]),
        pd.Series([-43.1729]),
    )
    assert 350.0 < float(dist.iloc[0]) < 365.0


def test_dim_geolocation_deduplicates_and_filters_outliers():
    geo_raw = pd.DataFrame(
        {
            "geolocation_zip_code_prefix": [1001, 1001, 1001, 2001],
            "geolocation_lat": [-23.55, -23.57, 85.0, -22.90],  # 85.0 outside Brazil
            "geolocation_lng": [-46.63, -46.65, 10.0, -43.17],
            "geolocation_city": ["sao paulo ", "SAO PAULO", "nowhere", "rio de janeiro"],
            "geolocation_state": ["SP", "SP", "XX", "RJ"],
        }
    )
    dim_geo = build_dim_geolocation(geo_raw)
    assert len(dim_geo) == 2
    sp = dim_geo[dim_geo["zip_code_prefix"] == "01001"].iloc[0]
    assert sp["latitude"] == pytest.approx(-23.56, abs=1e-4)
    assert sp["region"] == "Southeast"


def test_dim_products_fixes_typos_and_translates():
    products_raw = pd.DataFrame(
        {
            "product_id": ["p1", "p2"],
            "product_category_name": ["beleza_saude", "pc_gamer"],
            "product_name_lenght": [40, 25],
            "product_description_lenght": [200, 100],
            "product_photos_qty": [2, 1],
            "product_weight_g": [500, 1200],
            "product_length_cm": [10, 20],
            "product_height_cm": [5, 10],
            "product_width_cm": [4, 5],
        }
    )
    trans_raw = pd.DataFrame(
        {
            "product_category_name": ["beleza_saude"],
            "product_category_name_english": ["health_beauty"],
        }
    )
    dim_prod = build_dim_products(products_raw, trans_raw)
    assert list(dim_prod["product_category_en"]) == ["health_beauty", "pc_gamer"]
    assert list(dim_prod["product_volume_cm3"]) == [200.0, 1000.0]
    assert "product_name_length" in dim_prod.columns


def test_order_and_customer_grain_no_fanout():
    customers_raw = pd.DataFrame(
        {
            "customer_id": ["c1", "c2"],
            "customer_unique_id": ["u1", "u1"],  # same person, 2 orders
            "customer_zip_code_prefix": [1001, 1001],
            "customer_city": ["sao paulo", "sao paulo"],
            "customer_state": ["SP", "SP"],
        }
    )
    orders_raw = pd.DataFrame(
        {
            "order_id": ["o1", "o2"],
            "customer_id": ["c1", "c2"],
            "order_status": ["delivered", "canceled"],
            "order_purchase_timestamp": ["2018-01-01 10:00:00", "2018-02-01 10:00:00"],
            "order_approved_at": ["2018-01-01 11:00:00", "2018-02-01 11:00:00"],
            "order_delivered_carrier_date": ["2018-01-02 10:00:00", None],
            "order_delivered_customer_date": ["2018-01-05 14:00:00", None],
            "order_estimated_delivery_date": ["2018-01-04 00:00:00", "2018-02-10 00:00:00"],
        }
    )
    dim_geo = pd.DataFrame(
        {
            "zip_code_prefix": ["01001", "20010"],
            "latitude": [-23.55, -22.90],
            "longitude": [-46.63, -43.17],
            "city": ["Sao Paulo", "Rio De Janeiro"],
            "state": ["SP", "RJ"],
            "region": ["Southeast", "Southeast"],
        }
    )
    dim_cust = build_dim_customers(customers_raw, orders_raw, dim_geo)
    assert len(dim_cust) == 1
    assert dim_cust.iloc[0]["total_orders"] == 2
    assert dim_cust.iloc[0]["is_repeat_customer"] == 1

    sellers_raw = pd.DataFrame(
        {
            "seller_id": ["s1"],
            "seller_zip_code_prefix": [20010],
            "seller_city": ["rio de janeiro"],
            "seller_state": ["RJ"],
        }
    )
    from src.etl.build_star_schema import build_dim_sellers

    dim_sellers = build_dim_sellers(sellers_raw, dim_geo)
    orders_cust_map = pd.DataFrame(
        {
            "order_id": ["o1", "o2"],
            "customer_unique_id": ["u1", "u1"],
            "purchase_date_key": [20180101, 20180201],
        }
    )
    items_raw = pd.DataFrame(
        {
            "order_id": ["o1", "o1"],
            "order_item_id": [1, 2],
            "product_id": ["p1", "p2"],
            "seller_id": ["s1", "s1"],
            "shipping_limit_date": ["2018-01-03 00:00:00", "2018-01-03 00:00:00"],
            "price": [100.0, 50.0],
            "freight_value": [20.0, 10.0],
        }
    )
    payments_raw = pd.DataFrame(
        {
            "order_id": ["o1", "o1", "o2"],
            "payment_sequential": [1, 2, 1],
            "payment_type": ["credit_card", "voucher", "boleto"],
            "payment_installments": [3, 1, 1],
            "payment_value": [150.0, 30.0, 80.0],
        }
    )
    reviews_raw = pd.DataFrame(
        {
            "review_id": ["r1", "r2"],
            "order_id": ["o1", "o2"],
            "review_score": [2, 1],
            "review_comment_title": [None, "Bad"],
            "review_comment_message": ["Late", None],
            "review_creation_date": ["2018-01-06 00:00:00", "2018-02-11 00:00:00"],
            "review_answer_timestamp": ["2018-01-06 12:00:00", "2018-02-12 12:00:00"],
        }
    )

    f_rev = build_fact_reviews(reviews_raw, orders_cust_map[["order_id", "customer_unique_id"]])
    f_pay = build_fact_payments(payments_raw, orders_cust_map)
    f_items = build_fact_order_items(items_raw, orders_cust_map, dim_cust, dim_sellers)
    f_orders = build_fact_orders(orders_raw, customers_raw, f_items, f_pay, f_rev)

    assert len(f_orders) == 2
    o1 = f_orders[f_orders["order_id"] == "o1"].iloc[0]
    assert o1["order_gmv"] == 180.0
    assert o1["delivery_delay_days"] == 1.0
    assert o1["is_late"] == 1.0
    assert o1["primary_payment_type"] == "credit_card"
