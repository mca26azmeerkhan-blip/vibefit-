"""Import a manually curated current product collection without editing legacy files.

Place source images and products.csv under backend/new_products/, then run:
    python add_products.py

The importer creates a versioned catalogue/embedding snapshot and atomically
points the backend to it. It never invents a product, price, image, or URL.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
from PIL import Image, ImageOps

from engine import COLOR_RGB, NEUTRAL_COLORS
from vision import encode_images, load_vision_encoder


ROOT = Path(__file__).resolve().parent
NEW_DIR = ROOT / "new_products"
CSV_PATH = NEW_DIR / "products.csv"
BUNDLE_DIR = ROOT / "vibefit_bundle"
BASE_CSV = BUNDLE_DIR / "data" / "catalogue_processed.csv"
LABELS_PATH = BUNDLE_DIR / "models" / "vision_label_maps.json"
SNAPSHOTS_DIR = NEW_DIR / "snapshots"
POINTER_PATH = NEW_DIR / "current_snapshot.json"
IMAGES_DIR = ROOT / "images"

REQUIRED_COLUMNS = {
    "file", "name", "gender", "type", "colour", "usage", "price", "link", "store",
    "style_tags", "source_checked_at",
}
FORMALITY_BY_USAGE = {
    "sports": 1,
    "casual": 2,
    "smart_casual": 3,
    "party": 4,
    "ethnic": 4,
    "formal": 5,
}
SLOT_CATEGORY = {
    "top": "Apparel",
    "bottom": "Apparel",
    "footwear": "Footwear",
    "accessory": "Accessories",
    "onepiece": "Apparel",
    "outerwear": "Apparel",
}


def _safe_product_image(filename: str) -> Path:
    candidate = (NEW_DIR / filename).resolve()
    if NEW_DIR.resolve() not in candidate.parents or not candidate.is_file():
        raise ValueError(f"image file not found under backend/new_products: {filename!r}")
    return candidate


def _product_id(link: str, image_path: Path) -> int:
    digest = hashlib.sha256(link.strip().encode("utf-8") + b"|" + image_path.read_bytes()).hexdigest()
    return 1_000_000 + int(digest[:8], 16) % 1_000_000


def _validate_rows():
    import pandas as pd

    base = pd.read_csv(BASE_CSV)
    labels = json.loads(LABELS_PATH.read_text(encoding="utf-8"))
    type_to_slot = (
        base[["articleType", "slot"]]
        .drop_duplicates()
        .set_index("articleType")["slot"]
        .to_dict()
    )
    errors: list[str] = []
    products: list[dict] = []
    with CSV_PATH.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
        if missing:
            raise ValueError("products.csv is missing columns: " + ", ".join(sorted(missing)))
        for row_number, raw in enumerate(reader, start=2):
            row = {str(key).strip(): (value or "").strip() for key, value in raw.items() if key}
            try:
                image_path = _safe_product_image(row["file"])
                with Image.open(image_path) as image:
                    image.verify()
                for field in ("name", "colour", "store", "style_tags"):
                    if not row[field]:
                        raise ValueError(f"{field} is required")
                gender = row["gender"]
                if gender not in labels["gender_classes"]:
                    raise ValueError(f"gender must be one of {labels['gender_classes']}")
                article_type = row["type"]
                if article_type not in type_to_slot:
                    raise ValueError(
                        "unknown type; valid types by slot: "
                        + "; ".join(
                            f"{slot}: {', '.join(sorted(base.loc[base['slot'].eq(slot), 'articleType'].dropna().astype(str).unique()))}"
                            for slot in sorted(base["slot"].dropna().unique())
                        )
                    )
                usage = row["usage"]
                if usage not in labels["usage_classes"]:
                    raise ValueError(f"usage must be one of {labels['usage_classes']}")
                colour = row["colour"]
                if colour not in COLOR_RGB:
                    raise ValueError(f"unknown colour {colour!r}; add it to the supported colour map first")
                try:
                    price = int(row["price"])
                except (TypeError, ValueError) as exc:
                    raise ValueError("price must be a verified whole-number INR amount") from exc
                if price < 1 or not re.fullmatch(r"\d+", row["price"]):
                    raise ValueError("price must be a verified whole-number INR amount")
                parsed_url = urlparse(row["link"])
                if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
                    raise ValueError("link must be a full http(s) product URL")
                try:
                    checked = date.fromisoformat(row["source_checked_at"])
                except ValueError as exc:
                    raise ValueError("source_checked_at must be a date in YYYY-MM-DD format") from exc
                if checked > date.today():
                    raise ValueError("source_checked_at cannot be a future date")
                slot = type_to_slot[article_type]
                if slot not in labels["slot_classes"]:
                    raise ValueError(f"type {article_type!r} maps to unsupported slot {slot!r}")
                pattern = row.get("pattern", "") or "unknown"
                season = row.get("season", "") or "Unknown"
                formality_text = row.get("formality", "")
                formality = int(formality_text) if formality_text else FORMALITY_BY_USAGE[usage]
                if formality < 1 or formality > 5:
                    raise ValueError("formality must be from 1 to 5")
                product_id = _product_id(row["link"], image_path)
                products.append({
                    "id": product_id,
                    "gender": gender,
                    "masterCategory": SLOT_CATEGORY[slot],
                    "subCategory": article_type,
                    "articleType": article_type,
                    "baseColour": colour,
                    "season": season,
                    "year": "",
                    "usage": usage,
                    "productDisplayName": row["name"],
                    "slot": slot,
                    "pattern": pattern,
                    "formality": formality,
                    "is_neutral": int(colour in NEUTRAL_COLORS),
                    "image_path": f"images/{product_id}.jpg",
                    "platform": row["store"],
                    "price_inr": price,
                    "buy_url": row["link"],
                    "slot_idx": labels["slot_classes"].index(slot),
                    "usage_idx": labels["usage_classes"].index(usage),
                    "gender_idx": labels["gender_classes"].index(gender),
                    "style_tags": ";".join(
                        sorted({tag.strip().lower() for tag in row["style_tags"].split(";") if tag.strip()})
                    ),
                    "fit": row.get("fit", "") or "unknown",
                    "source_checked_at": checked.isoformat(),
                    "added_at": datetime.now(timezone.utc).date().isoformat(),
                    "catalogue_source": "current",
                    "image_file": str(image_path),
                })
            except Exception as exc:
                errors.append(f"row {row_number}: {exc}")
    if errors:
        raise ValueError("Product import rejected; no catalogue changes were made:\n" + "\n".join(errors))
    if not products:
        raise ValueError("products.csv has no products. Add verified rows and their images first.")
    if len({item["id"] for item in products}) != len(products):
        raise ValueError("two products resolved to the same ID; adjust a source image or URL")
    if len({item["buy_url"] for item in products}) != len(products):
        raise ValueError("products.csv contains duplicate product links")
    return products, base, labels


def main(replace: bool = False) -> int:
    import pandas as pd

    if not CSV_PATH.exists():
        raise FileNotFoundError(f"Create {CSV_PATH} from products.template.csv first")
    products, base, labels = _validate_rows()
    legacy_ids = set(
        pd.read_csv(BASE_CSV, usecols=["id"])["id"].astype(int).tolist()
    )
    conflicts = set(item["id"] for item in products) & legacy_ids
    if conflicts:
        raise ValueError(f"new product IDs conflict with legacy items: {sorted(conflicts)[:5]}")

    old_df = pd.DataFrame(columns=list(base.columns) + [
        "style_tags", "fit", "source_checked_at", "added_at", "catalogue_source",
    ])
    old_vectors = np.empty((0, int(labels["emb_dim"])), dtype=np.float32)
    if POINTER_PATH.exists() and not replace:
        pointer = json.loads(POINTER_PATH.read_text(encoding="utf-8"))
        old_snapshot = SNAPSHOTS_DIR / str(pointer["snapshot"])
        old_df = pd.read_csv(old_snapshot / "catalogue.csv").reset_index(drop=True)
        old_vectors = np.load(old_snapshot / "product_embeddings.npy", allow_pickle=False).astype(np.float32)
        if old_vectors.shape != (len(old_df), int(labels["emb_dim"])):
            raise ValueError("Existing current catalogue and embeddings are out of step.")
        known_links = set(old_df["buy_url"].dropna().astype(str))
        products = [item for item in products if str(item["buy_url"]) not in known_links]

    if not products:
        print("No new product links to add; the current snapshot was left unchanged.")
        return 0

    image_paths = [_safe_product_image(item.pop("image_file")) for item in products]
    import torch

    if torch.cuda.is_available():
        device = "cuda"
    elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        device = "mps"
    else:
        device = "cpu"
    model, transform, _ = load_vision_encoder(BUNDLE_DIR, device=device)
    vectors = encode_images(model, transform, image_paths, device=device)
    if vectors.shape != (len(products), int(labels["emb_dim"])):
        raise ValueError(f"image/embedding count mismatch: {len(products)} rows, {vectors.shape} vectors")
    if not np.isfinite(vectors).all():
        raise ValueError("image encoder produced a non-finite embedding")

    snapshot_name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    snapshot_dir = SNAPSHOTS_DIR / snapshot_name
    snapshot_dir.mkdir(parents=True, exist_ok=False)
    columns = list(base.columns) + [
        "style_tags", "fit", "source_checked_at", "added_at", "catalogue_source",
    ]
    current = pd.DataFrame(products).reindex(columns=columns)
    combined = pd.concat([old_df, current], ignore_index=True, sort=False)
    combined_vectors = np.vstack([old_vectors, vectors]).astype(np.float32, copy=False)
    if len(combined) != len(combined_vectors):
        raise ValueError("Refusing to publish misaligned product and embedding rows.")
    combined.to_csv(snapshot_dir / "catalogue.csv", index=False)
    np.save(snapshot_dir / "product_embeddings.npy", combined_vectors)

    # Stage exact product photos into the API image directory before publishing
    # the matching catalogue/embedding snapshot.
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    for product, source in zip(products, image_paths):
        with Image.open(source) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGBA")
            background = Image.new("RGBA", image.size, "white")
            image = Image.alpha_composite(background, image).convert("RGB")
            image.save(IMAGES_DIR / f"{product['id']}.jpg", format="JPEG", quality=95, optimize=True)

    pointer = {
        "snapshot": snapshot_name,
        "item_count": len(combined),
        "embedding_dimension": int(labels["emb_dim"]),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    temporary_pointer = POINTER_PATH.with_suffix(".json.tmp")
    temporary_pointer.write_text(json.dumps(pointer, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary_pointer, POINTER_PATH)
    print(f"Added {len(products)} products. Current collection now has {len(combined)} items ({snapshot_name}).")
    print(f"Catalogue and real image embeddings are aligned at {snapshot_dir}.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(replace="--replace" in sys.argv[1:]))
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
