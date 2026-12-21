"""Download the 9 Kaggle Olist Brazilian E-Commerce CSV tables into local gitignored storage.

Original Source: Brazilian E-Commerce Public Dataset by Olist (Kaggle) — CC BY-NC-SA 4.0.
Downloads directly into local gitignored data/olist/ for non-commercial QA testing only.
"""

from __future__ import annotations

from pathlib import Path
import requests


BASE_URL = "https://huggingface.co/datasets/aviahYadler/Olist_Ecommerce_Dataset/resolve/main"
DEFAULT_OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "olist"

FILES = [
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


def fetch_olist(out_dir: Path = DEFAULT_OUT_DIR) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    sizes: dict[str, int] = {}
    session = requests.Session()
    for fname in FILES:
        dest = out_dir / fname
        url = f"{BASE_URL}/{fname}"
        with session.get(url, stream=True, timeout=60) as resp:
            resp.raise_for_status()
            with dest.open("wb") as fh:
                for chunk in resp.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        fh.write(chunk)
        sizes[fname] = dest.stat().st_size
        print(f"Downloaded {fname} ({sizes[fname] / (1024 * 1024):.2f} MB)", flush=True)
    return sizes


if __name__ == "__main__":
    fetch_olist()
