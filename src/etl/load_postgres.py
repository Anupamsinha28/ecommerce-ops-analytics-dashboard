"""Load cleaned star-schema CSV tables into PostgreSQL using psycopg COPY."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv
import psycopg

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
SCHEMA_SQL_PATH = PROJECT_ROOT / "sql" / "01_schema.sql"

LOAD_ORDER: list[str] = [
    "dim_date",
    "dim_geolocation",
    "dim_customers",
    "dim_sellers",
    "dim_products",
    "fact_orders",
    "fact_order_items",
    "fact_payments",
    "fact_reviews",
]


def _get_pg_config() -> dict[str, str]:
    load_dotenv(PROJECT_ROOT / ".env")
    return {
        "host": os.getenv("PG_HOST", "localhost"),
        "port": os.getenv("PG_PORT", "5432"),
        "dbname": os.getenv("PG_DB", "olist_ecommerce"),
        "user": os.getenv("PG_USER", "postgres"),
        "password": os.getenv("PG_PASSWORD", ""),
    }


def ensure_database_exists(cfg: dict[str, str]) -> None:
    """Create target database if it does not already exist."""
    target_db = cfg["dbname"]
    conn_str = (
        f"host={cfg['host']} port={cfg['port']} dbname=postgres "
        f"user={cfg['user']} password={cfg['password']}"
    )
    with psycopg.connect(conn_str, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (target_db,))
            if cur.fetchone() is None:
                cur.execute(f'CREATE DATABASE "{target_db}";')
                print(f"Created PostgreSQL database '{target_db}'.")


def load_star_schema(
    processed_dir: Path = PROCESSED_DIR, schema_sql_path: Path = SCHEMA_SQL_PATH
) -> None:
    """Create tables from DDL and bulk-load star-schema CSVs via COPY."""
    cfg = _get_pg_config()
    ensure_database_exists(cfg)

    conn_str = (
        f"host={cfg['host']} port={cfg['port']} dbname={cfg['dbname']} "
        f"user={cfg['user']} password={cfg['password']}"
    )
    schema_sql = schema_sql_path.read_text(encoding="utf-8")

    with psycopg.connect(conn_str) as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
            print("Executed star-schema DDL successfully.")

            for table in LOAD_ORDER:
                csv_path = processed_dir / f"{table}.csv"
                if not csv_path.is_file():
                    raise FileNotFoundError(f"Missing processed CSV: {csv_path}")

                with csv_path.open("rb") as f:
                    copy_sql = (
                        f"COPY {table} FROM STDIN WITH (FORMAT CSV, HEADER TRUE, NULL '');"
                    )
                    with cur.copy(copy_sql) as copy:
                        while chunk := f.read(65536):
                            copy.write(chunk)

                cur.execute(f"SELECT COUNT(*) FROM {table};")
                row_count = cur.fetchone()[0]
                print(f"Loaded {table}: {row_count:,} rows")

        conn.commit()
    print("PostgreSQL star-schema load complete.")


if __name__ == "__main__":
    load_star_schema()
