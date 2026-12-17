"""End-to-end pipeline runner: Download -> ETL -> Statistical Analysis -> Interactive Preview."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.analysis.build_interactive_dashboard import build_interactive_dashboard
from src.analysis.statistical_analysis import run_statistical_analysis
from src.etl.build_star_schema import run_etl
from src.etl.download_data import download_olist_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Olist E-Commerce Analytics Pipeline")
    parser.add_argument("--skip-download", action="store_true", help="Skip dataset download step")
    parser.add_argument("--load-postgres", action="store_true", help="Also load star schema into PostgreSQL")
    args = parser.parse_args()

    if not args.skip_download:
        print("=== Step 1: Download & Verify 9 Olist CSV Datasets ===")
        download_olist_dataset()

    print("\n=== Step 2: Run Python ETL & Build Star Schema ===")
    run_etl()

    if args.load_postgres:
        print("\n=== Step 3: Load Star Schema into PostgreSQL ===")
        from src.etl.load_postgres import load_star_schema

        load_star_schema()

    print("\n=== Step 4: Run EDA, SciPy Statistical Tests & Generate Figures ===")
    run_statistical_analysis()

    print("\n=== Step 5: Build Interactive Multi-Page Dashboard Preview ===")
    build_interactive_dashboard()


if __name__ == "__main__":
    main()
