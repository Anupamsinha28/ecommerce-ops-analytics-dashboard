"""Download and verify the 9 Olist Brazilian E-Commerce CSV files."""

from __future__ import annotations

import shutil
from pathlib import Path
import requests

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"

EXPECTED_FILES: list[str] = [
    "olist_customers_dataset.csv",
    "olist_geolocation_dataset.csv",
    "olist_order_items_dataset.csv",
    "olist_order_payments_dataset.csv",
    "olist_order_reviews_dataset.csv",
    "olist_orders_dataset.csv",
    "olist_products_dataset.csv",
    "olist_sellers_dataset.csv",
    "product_category_name_translation.csv",
]

GITHUB_MIRRORS: list[str] = [
    "https://raw.githubusercontent.com/woctezuma/downloadable-datasets/main/data",
    "https://raw.githubusercontent.com/olist/work-at-olist-data/master/datasets",
]


def _all_files_present(target_dir: Path) -> bool:
    """Return True when all 9 expected Olist CSV files exist and are non-empty."""
    return all((target_dir / name).is_file() and (target_dir / name).stat().st_size > 0 for name in EXPECTED_FILES)


def _download_via_kagglehub(target_dir: Path) -> bool:
    """Attempt download via kagglehub (olistbr/brazilian-ecommerce)."""
    try:
        import kagglehub  # type: ignore
    except ImportError:
        return False

    try:
        dataset_path = Path(kagglehub.dataset_download("olistbr/brazilian-ecommerce"))
    except Exception as exc:
        print(f"kagglehub download unavailable ({exc}); falling back to public mirror...")
        return False

    copied = 0
    for name in EXPECTED_FILES:
        src = dataset_path / name
        if src.is_file():
            shutil.copy2(src, target_dir / name)
            copied += 1
    return copied == len(EXPECTED_FILES)


def _download_from_mirrors(target_dir: Path) -> None:
    """Download each missing CSV from public GitHub mirrors."""
    session = requests.Session()
    for name in EXPECTED_FILES:
        dest = target_dir / name
        if dest.is_file() and dest.stat().st_size > 0:
            continue

        downloaded = False
        for base_url in GITHUB_MIRRORS:
            url = f"{base_url}/{name}"
            try:
                resp = session.get(url, timeout=60)
                if resp.status_code == 200 and len(resp.content) > 100:
                    dest.write_bytes(resp.content)
                    print(f"Downloaded {name} ({len(resp.content):,} bytes) from {base_url}")
                    downloaded = True
                    break
            except requests.RequestException as exc:
                print(f"Failed fetching {url}: {exc}")

        if not downloaded:
            raise RuntimeError(f"Unable to download required dataset file: {name}")


def download_olist_dataset(target_dir: Path = RAW_DATA_DIR, force: bool = False) -> Path:
    """Ensure all 9 Olist CSV files exist in target_dir."""
    target_dir.mkdir(parents=True, exist_ok=True)
    if not force and _all_files_present(target_dir):
        print(f"All 9 Olist CSV files already present in {target_dir}")
        return target_dir

    if not _download_via_kagglehub(target_dir):
        _download_from_mirrors(target_dir)

    if not _all_files_present(target_dir):
        missing = [f for f in EXPECTED_FILES if not (target_dir / f).is_file()]
        raise FileNotFoundError(f"Missing Olist files after download: {missing}")

    print("Successfully verified all 9 Olist CSV files:")
    for name in EXPECTED_FILES:
        size_mb = (target_dir / name).stat().st_size / (1024 * 1024)
        print(f"  - {name}: {size_mb:.2f} MB")
    return target_dir


if __name__ == "__main__":
    download_olist_dataset()
