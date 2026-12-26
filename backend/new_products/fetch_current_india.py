"""Build a local, India-only 2026 product-photo collection from public store feeds.

The script reads publicly exposed Shopify-style ``products.json`` feeds. It
keeps products published in the current year with an available variant, a real
INR price, a product page, a usable source photo, and a colour that can be read
from the product/variant feed. It writes the importer CSV and local photos;
``add_products.py`` remains responsible for model embeddings and publication.

Run from the repository root:
    .venv/bin/python backend/new_products/fetch_current_india.py
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import tempfile
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from urllib.request import Request, urlopen

from PIL import Image, ImageOps


NEW_DIR = Path(__file__).resolve().parent
BACKEND_DIR = NEW_DIR.parent
BASE_CSV = BACKEND_DIR / "vibefit_bundle" / "data" / "catalogue_processed.csv"
TODAY = date.today()
FEED_LIMIT = 250
MAX_PAGES = 4
USER_AGENT = "VibeFit-College-Demo/1.0"

# These are Indian retailers. The fetcher reads their public product JSON feed;
# it does not log in, bypass a block, or scrape page HTML.
FEEDS = {
    "Bonkers": "https://www.bonkerscorner.com",
    "Snitch": "https://www.snitch.co.in",
    "Littlebox": "https://littleboxindia.com",
    "Libas": "https://www.libas.in",
    "Zouk": "https://www.zouk.co.in",
    "Miraggio": "https://www.miraggiolife.com",
    "Lavie": "https://www.lavieworld.com",
    "Kushals": "https://www.kushals.com",
    "Zariin": "https://www.zariin.com",
    "Campus": "https://www.campusshoes.com",
    "Liberty": "https://www.libertyshoesonline.com",
    "Underroute": "https://underroute.in",
    "Walkaroo": "https://www.walkaroo.in",
}

TARGETS = {"top": 80, "bottom": 60, "onepiece": 40, "footwear": 60, "accessory": 60}
SOURCE_QUOTAS = {
    "top": [("Snitch", 40), ("Littlebox", 30), ("Libas", 10)],
    "bottom": [("Snitch", 20), ("Littlebox", 20), ("Bonkers", 20)],
    "onepiece": [("Littlebox", 20), ("Libas", 20)],
    "footwear": [("Campus", 15), ("Liberty", 15), ("Underroute", 15), ("Walkaroo", 15)],
    "accessory": [
        ("Lavie", 15), ("Miraggio", 10), ("Zouk", 8), ("Kushals", 10),
        ("Zariin", 5), ("Bonkers", 6), ("Snitch", 6),
    ],
}

DEFAULT_GENDER = {
    "Snitch": "Men", "Littlebox": "Women", "Libas": "Women",
    "Miraggio": "Women", "Lavie": "Women", "Kushals": "Women",
    "Zariin": "Women", "Bonkers": "Unisex", "Zouk": "Unisex",
    "Campus": "Unisex", "Liberty": "Unisex", "Underroute": "Unisex",
    "Walkaroo": "Unisex",
}

COLOUR_ALIASES = [
    ("Off White", ("off white", "offwhite", "ivory")),
    ("Navy Blue", ("navy blue", "navy")),
    ("Turquoise Blue", ("turquoise blue", "turquoise")),
    ("Teal", ("teal blue", "teal")),
    ("Sea Green", ("sea green",)),
    ("Lime Green", ("lime green", "lime")),
    ("Grey Melange", ("grey melange", "gray melange")),
    ("Coffee Brown", ("coffee brown",)),
    ("Charcoal", ("charcoal",)), ("Burgundy", ("burgundy",)),
    ("Maroon", ("maroon",)), ("Lavender", ("lavender",)),
    ("Magenta", ("magenta",)), ("Mauve", ("mauve",)),
    ("Peach", ("peach",)), ("Mustard", ("mustard",)),
    ("Bronze", ("bronze",)), ("Copper", ("copper",)),
    ("Turquoise Blue", ("aqua",)), ("Mint", ("mint",)),
    ("Olive", ("olive",)), ("Khaki", ("khaki",)),
    ("Tan", ("tan",)), ("Beige", ("beige", "camel")),
    ("Nude", ("nude",)), ("Silver", ("silver",)),
    ("Grey", ("grey", "gray")), ("Black", ("black",)),
    ("White", ("white",)), ("Brown", ("brown",)),
    ("Blue", ("blue",)), ("Green", ("green",)),
    ("Red", ("red",)), ("Rust", ("rust",)), ("Orange", ("orange",)),
    ("Yellow", ("yellow",)), ("Gold", ("gold",)),
    ("Pink", ("pink", "blush")), ("Rose", ("rose",)),
    ("Purple", ("purple",)),
]

YOUTH_RE = re.compile(
    r"\b(?:kids?|child(?:ren)?|infants?|toddlers?|bab(?:y|ies)|"
    r"boys?|girls?|junior|youth)\b",
    re.IGNORECASE,
)
TEST_RE = re.compile(r"\b(?:test product|dummy product|sample item)\b", re.IGNORECASE)

CSV_FIELDS = [
    "file", "name", "gender", "slot", "type", "colour", "usage", "price", "link", "store",
    "style_tags", "source_checked_at", "pattern", "fit", "season", "formality",
    "source_image_url", "source_published_at", "source_gender_signal",
    "selected_variant", "feed_product_id", "source_feed_url",
]


def _all_text(product: dict) -> str:
    tags = product.get("tags", [])
    if isinstance(tags, str):
        tags = [part.strip() for part in tags.split(",")]
    return " ".join(
        [str(product.get("title", "")), str(product.get("product_type", ""))]
        + [str(tag) for tag in tags]
    )


def colour_from_text(value: str) -> str:
    """Map store-provided colour words to the engine's supported colour labels."""
    raw = str(value or "").lower().replace("_", " ").replace("-", " ")
    if re.search(r"\b(?:multi\s*colou?rs?|multicolou?red|multicolou?r|colourblock|colorblock)\b", raw):
        return "Multi"

    found: list[str] = []
    for canonical, aliases in COLOUR_ALIASES:
        if any(re.search(r"\b" + re.escape(alias) + r"\b", raw) for alias in aliases):
            found.append(canonical)
    found = list(dict.fromkeys(found))
    if len(found) == 1:
        return found[0]
    if not found:
        return ""

    # Store names often say “Teal Blue” or “Navy Blue”; those are one shade.
    if set(found) == {"Teal", "Blue"}:
        return "Teal"
    if set(found) == {"Turquoise Blue", "Blue"}:
        return "Turquoise Blue"
    if set(found) == {"Navy Blue", "Blue"}:
        return "Navy Blue"
    if set(found) == {"Off White", "White"}:
        return "Off White"

    # Two distinct named colours are represented as a multi-colour product.
    return "Multi"


def _tags(product: dict) -> list[str]:
    tags = product.get("tags", [])
    if isinstance(tags, str):
        tags = tags.split(",")
    return [str(tag).strip() for tag in tags if str(tag).strip()]


def product_gender(store: str, product: dict) -> tuple[str, str]:
    text = _all_text(product)
    women = bool(re.search(r"\b(?:women|womens|woman|ladies|female)\b", text, re.I))
    men = bool(re.search(r"\b(?:men|mens|man|male)\b", text, re.I))
    unisex = bool(re.search(r"\bunisex\b", text, re.I))
    if women and men or unisex:
        return "Unisex", "product feed identifies both/unisex"
    if women:
        return "Women", "product title or tags"
    if men:
        return "Men", "product title or tags"
    return DEFAULT_GENDER.get(store, "Unisex"), "store's stated target category"


def classify_product(store: str, product: dict) -> tuple[str, str] | None:
    """Return an exact existing VibeFit slot/type pair from product text."""
    main_text = " ".join((str(product.get("title", "")), str(product.get("product_type", ""))))
    if re.search(r"\b(?:co\s*ords?|co ords?|coordinated set)\b", main_text, re.I):
        # The current VibeFit schema has no co-ord slot. Do not mislabel a set
        # as a one-piece garment or as one of its individual components.
        return None
    result = _classify_product_text(store, main_text, str(product.get("product_type", "")))
    if result:
        return result
    # Some accessory feeds use generic titles and put the item type in the
    # category tags. Consult those only after title/product_type did not match.
    return _classify_product_text(store, " ".join(_tags(product)), str(product.get("product_type", "")))


def _classify_product_text(store: str, raw_text: str, raw_product_type: str) -> tuple[str, str] | None:
    text = raw_text.lower().replace("&", " and ")
    product_type = raw_product_type.lower()

    if store in {"Campus", "Liberty", "Underroute", "Walkaroo"}:
        if "sports sandal" in text or "sport sandal" in text:
            return "footwear", "Sports Sandals"
        if re.search(r"\b(?:heel|heels|stiletto|pump shoe)\b", text):
            return "footwear", "Heels"
        if re.search(r"\b(?:flip\s*flops?|slippers?|chappals?)\b", text):
            return "footwear", "Flip Flops"
        if re.search(r"\b(?:running|sports?|training|walking|sneakers?|trainers?|athletic)\b", text):
            return "footwear", "Sports Shoes"
        if re.search(r"\bsandals?\b", text):
            return "footwear", "Sandals"
        if re.search(r"\b(?:ballet flats?|flats?)\b", text):
            return "footwear", "Flats"
        if re.search(r"\b(?:formal|oxford|derby)\b", text):
            return "footwear", "Formal Shoes"
        return "footwear", "Casual Shoes"

    # Accessories are classified before apparel because store feed types often
    # say only “Accessories” or “Bags”.
    if re.search(r"\b(?:wallets?|card holders?)\b", text):
        return "accessory", "Wallets"
    if re.search(r"\b(?:backpacks?|rucksacks?)\b", text):
        return "accessory", "Backpacks"
    if re.search(r"\bclutches?\b", text):
        return "accessory", "Clutches"
    if re.search(r"\b(?:handbags?|tote bags?|sling bags?|shoulder bags?|satchel bags?|hobo bags?|frame bags?|purses?)\b", text):
        return "accessory", "Handbags"
    if re.search(r"\b(?:caps?|hats?)\b", text):
        return "accessory", "Caps"
    if re.search(r"\bsunglasses?\b", text):
        return "accessory", "Sunglasses"
    if re.search(r"\bwatches?\b", text):
        return "accessory", "Watches"
    if re.search(r"\bbelts?\b", text):
        return "accessory", "Belts"
    if re.search(r"\b(?:earrings?|ear studs?)\b", text):
        return "accessory", "Earrings"
    if re.search(r"\b(?:necklace sets?|necklace set|jewellery sets?|jewelry sets?)\b", text):
        return "accessory", "Jewellery Set"
    if re.search(r"\b(?:necklaces?|chains?|mangalsutras?)\b", text):
        return "accessory", "Necklace and Chains"
    if re.search(r"\b(?:bracelets?|kadas?)\b", text):
        return "accessory", "Bracelet"
    if re.search(r"\b(?:bangles?)\b", text):
        return "accessory", "Bangle"
    if re.search(r"\brings?\b", text):
        return "accessory", "Ring"

    # One-piece types supported by the current catalogue.
    if re.search(r"\b(?:sarees?|saris?)\b", text):
        return "onepiece", "Sarees"
    if re.search(r"\blehenga(?:\s+choli)?\b", text):
        return "onepiece", "Lehenga Choli"
    if re.search(r"\b(?:kurtas? sets?|kurtis? sets?|suit sets?)\b", text):
        return "onepiece", "Kurta Sets"
    if re.search(r"\b(?:jumpsuits?|playsuits?)\b", text):
        return "onepiece", "Jumpsuit"
    if re.search(r"\btracksuits?\b", text):
        return "onepiece", "Tracksuits"
    if re.search(r"\bdresses?\b", text):
        return "onepiece", "Dresses"

    # Bottoms.
    if re.search(r"\bjeans?\b", text):
        return "bottom", "Jeans"
    if re.search(r"\b(?:jeggings?)\b", text):
        return "bottom", "Jeggings"
    if re.search(r"\bleggings?\b", text):
        return "bottom", "Leggings"
    if re.search(r"\bskirts?\b", text):
        return "bottom", "Skirts"
    if re.search(r"\bshorts\b", text):
        return "bottom", "Shorts"
    if re.search(r"\b(?:joggers?|cargos?|track pants?)\b", text):
        return "bottom", "Track Pants"
    if re.search(r"\b(?:trousers?|pants?)\b", text):
        return "bottom", "Trousers"

    # Tops.
    if re.search(r"\b(?:camisoles?|tank tops?)\b", text):
        return "top", "Camisoles"
    if re.search(r"\bkurtis?\b", text):
        return "top", "Kurtis"
    if re.search(r"\bkurtas?\b", text):
        return "top", "Kurtas"
    if re.search(r"\btunics?\b", text):
        return "top", "Tunics"
    if re.search(r"\b(?:hoodies?|sweatshirts?|pullovers?)\b", text):
        return "top", "Sweatshirts"
    if re.search(r"\b(?:sweaters?|cardigans?)\b", text):
        return "top", "Sweaters"
    if re.search(r"\b(?:t[-\s]*shirts?|tshirts?|tees?|polo shirts?)\b", text):
        return "top", "Tshirts"
    if re.search(r"\bshirts?\b", text):
        return "top", "Shirts"
    if store in {"Bonkers", "Snitch", "Littlebox", "Libas"} and re.search(
        r"\b(?:tops?|blouses?|bodysuits?|corsets?)\b", text
    ):
        return "top", "Tops"
    if product_type in {"top", "tops", "blouse", "blouses"}:
        return "top", "Tops"
    return None


def _supported_types() -> dict[str, set[str]]:
    types: dict[str, set[str]] = defaultdict(set)
    with BASE_CSV.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("slot") and row.get("articleType"):
                types[row["slot"]].add(row["articleType"])
    return types


def _parse_price(value: object) -> int | None:
    try:
        amount = Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None
    if amount <= 0 or amount != amount.to_integral_value():
        return None
    return int(amount)


def _variants(product: dict) -> list[dict]:
    options = product.get("options") or []
    color_index = next(
        (i for i, option in enumerate(options) if re.search(r"colou?r", str(option.get("name", "")), re.I)),
        None,
    )
    available = []
    for variant in product.get("variants") or []:
        price = _parse_price(variant.get("price"))
        if not variant.get("available") or price is None:
            continue
        variant = dict(variant)
        variant["_price_inr"] = price
        variant["_colour"] = (
            colour_from_text(variant.get(f"option{color_index + 1}", ""))
            if color_index is not None else ""
        )
        available.append(variant)
    return sorted(available, key=lambda item: (int(item.get("position") or 999), item["_price_inr"]))


def _image_for(product: dict, variant: dict) -> dict | None:
    featured = variant.get("featured_image") or {}
    if featured.get("src"):
        return featured
    variant_id = variant.get("id")
    images = product.get("images") or []
    for image in images:
        if variant_id in (image.get("variant_ids") or []) and image.get("src"):
            return image
    return next((image for image in images if image.get("src")), None)


def _product_colour(product: dict, variant: dict, image: dict) -> str:
    if variant.get("_colour"):
        return variant["_colour"]
    title_colour = colour_from_text(product.get("title", ""))
    if title_colour:
        return title_colour
    alt_colour = colour_from_text(image.get("alt", ""))
    if alt_colour:
        return alt_colour
    colours = [colour_from_text(tag) for tag in _tags(product)]
    colours = [value for value in colours if value]
    if not colours:
        return ""
    return colours[0] if len(set(colours)) == 1 else "Multi"


def _gender(store: str, product: dict) -> tuple[str, str]:
    return product_gender(store, product)


def _style_and_usage(store: str, product: dict, slot: str, kind: str) -> tuple[str, str]:
    text = _all_text(product).lower()
    tags: set[str] = set()
    usage = "casual"

    if re.search(r"\b(?:running|training|sports?|athleisure|activewear|gym)\b", text) or kind in {
        "Sports Shoes", "Sports Sandals", "Track Pants"
    }:
        tags.add("sports")
        usage = "sports"
    if re.search(r"\b(?:ethnic|traditional|kurta|kurti|saree|sari|lehenga|kundan|temple jewellery)\b", text) or kind in {
        "Kurtas", "Kurtis", "Kurta Sets", "Sarees", "Lehenga Choli"
    }:
        tags.add("ethnic")
        usage = "ethnic"
    if re.search(r"\b(?:party|evening|sequin|cocktail|night out|occasion wear)\b", text):
        tags.add("party")
        if usage == "casual":
            usage = "party"
    if re.search(r"\b(?:office|formal|tailored|business wear)\b", text):
        tags.add("minimalist" if re.search(r"\b(?:plain|solid|neutral|classic|linen)\b", text) else "smart casual")
        if usage == "casual":
            usage = "formal" if "formal" in text else "smart_casual"
    if re.search(r"\b(?:oversized|baggy|cargo|graphic|y2k|streetwear|street wear|distressed|skater)\b", text):
        tags.update(("streetwear", "gen z"))
    if re.search(r"\b(?:linen|pleated|tailored|knit polo|quiet luxury|old money|classic)\b", text):
        tags.update(("minimalist", "old money"))
    if re.search(r"\b(?:minimal|minimalist|clean|understated|plain|solid|monochrome|structured)\b", text):
        tags.add("minimalist")
    if re.search(r"\b(?:beach|coastal|resort|vacation|summer)\b", text):
        tags.add("beach")
    if re.search(r"\b(?:floral|printed|print|striped|stripe|checked|check|embroidered)\b", text):
        tags.add("printed")
    if re.search(r"\b(?:denim|jeans?)\b", text):
        tags.add("denim")
    if not tags:
        tags.add("current 2026")
    return ";".join(sorted(tags)), usage


def _pattern_and_fit(product: dict) -> tuple[str, str]:
    text = _all_text(product).lower()
    pattern = "unknown"
    for words, value in [
        (("floral", "flower print"), "floral"), (("striped", "stripes"), "striped"),
        (("checked", "checks", "check print"), "checked"),
        (("printed", "graphic print", "all over print"), "printed"),
        (("solid", "plain"), "solid"),
    ]:
        if any(word in text for word in words):
            pattern = value
            break
    fit = "unknown"
    for expression, value in [
        (r"\boversized\b", "oversized"), (r"\brelaxed\b", "relaxed"),
        (r"\bslim\b", "slim"), (r"\bregular fit\b", "regular"),
        (r"\bwide leg\b", "wide_leg"), (r"\bbaggy\b", "baggy"),
    ]:
        if re.search(expression, text):
            fit = value
            break
    return pattern, fit


def _candidate(store: str, base: str, product: dict, supported: dict[str, set[str]]) -> dict | None:
    published_raw = str(product.get("published_at", ""))
    try:
        published = datetime.fromisoformat(published_raw.replace("Z", "+00:00")).date()
    except ValueError:
        return None
    if published.year != TODAY.year or published > TODAY:
        return None

    text = _all_text(product)
    if YOUTH_RE.search(text) or TEST_RE.search(text):
        return None
    classified = classify_product(store, product)
    if not classified:
        return None
    slot, kind = classified
    if kind not in supported.get(slot, set()):
        return None

    variants = _variants(product)
    if not variants or not product.get("handle"):
        return None
    variant = variants[0]
    image = _image_for(product, variant)
    if not image or not image.get("src"):
        return None
    colour = _product_colour(product, variant, image)
    if not colour:
        return None
    link = f"{base}/products/{product['handle']}"
    if not urlparse(link).netloc:
        return None
    gender, gender_signal = _gender(store, product)
    style_tags, usage = _style_and_usage(store, product, slot, kind)
    pattern, fit = _pattern_and_fit(product)
    image_url = str(image["src"])
    return {
        "store": store, "base": base, "slot": slot, "type": kind,
        "product": product, "variant": variant, "image": image,
        "colour": colour, "gender": gender, "gender_signal": gender_signal,
        "usage": usage, "style_tags": style_tags, "pattern": pattern,
        "fit": fit, "link": link, "image_url": image_url,
        "published_at": published_raw,
    }


def _fetch_json(url: str) -> dict:
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urlopen(request, timeout=35) as response:
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
            if isinstance(exc, HTTPError) and exc.code in (401, 403, 404):
                break
            time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"could not read public feed {url}: {last_error}")


def fetch_candidates(supported: dict[str, set[str]]) -> tuple[dict[str, list[dict]], dict[str, int]]:
    by_slot: dict[str, list[dict]] = defaultdict(list)
    feed_counts: dict[str, int] = {}
    for store, base in FEEDS.items():
        feed_products: dict[str, dict] = {}
        for page in range(1, MAX_PAGES + 1):
            url = f"{base}/products.json?limit={FEED_LIMIT}&page={page}"
            data = _fetch_json(url).get("products", [])
            if not data:
                break
            for product in data:
                if product.get("id") is not None:
                    feed_products[str(product["id"])] = product
            if len(data) < FEED_LIMIT:
                break
        feed_counts[store] = len(feed_products)
        for product in feed_products.values():
            item = _candidate(store, base, product, supported)
            if item:
                by_slot[item["slot"]].append(item)
    for candidates in by_slot.values():
        candidates.sort(key=lambda item: (item["published_at"], item["store"], item["product"].get("title", "")), reverse=True)
    return by_slot, feed_counts


def select_candidates(by_slot: dict[str, list[dict]]) -> tuple[dict[str, list[dict]], dict[str, int]]:
    selected: dict[str, list[dict]] = {}
    shortages: dict[str, int] = {}
    for slot, goal in TARGETS.items():
        pool = by_slot.get(slot, [])
        chosen: list[dict] = []
        used_links: set[str] = set()
        for store, quota in SOURCE_QUOTAS[slot]:
            matches = [item for item in pool if item["store"] == store and item["link"] not in used_links]
            for item in matches[:quota]:
                chosen.append(item)
                used_links.add(item["link"])
        if len(chosen) < goal:
            for item in pool:
                if item["link"] in used_links:
                    continue
                chosen.append(item)
                used_links.add(item["link"])
                if len(chosen) == goal:
                    break
        selected[slot] = chosen[:goal]
        if len(selected[slot]) < goal:
            shortages[slot] = goal - len(selected[slot])
    return selected, shortages


def _sized_image_url(url: str) -> str:
    parsed = urlparse(url)
    query = [(key, value) for key, value in parse_qsl(parsed.query) if key.lower() != "width"]
    query.append(("width", "1000"))
    return urlunparse(parsed._replace(query=urlencode(query)))


def _save_image(item: dict, directory: Path) -> tuple[dict, Path | None, str | None]:
    product = item["product"]
    suffix = re.sub(r"[^a-z0-9]+", "_", item["store"].lower()).strip("_")
    filename = f"{suffix}_{product['id']}.jpg"
    path = directory / filename
    try:
        request = Request(_sized_image_url(item["image_url"]), headers={"User-Agent": USER_AGENT})
        with urlopen(request, timeout=45) as response:
            raw = response.read(25 * 1024 * 1024 + 1)
        if len(raw) > 25 * 1024 * 1024:
            raise ValueError("source image exceeded the 25 MB demo limit")
        with Image.open(BytesIO(raw)) as source:
            if source.width < 160 or source.height < 160:
                raise ValueError("source image is too small for the product card/model")
            image = ImageOps.exif_transpose(source).convert("RGBA")
            background = Image.new("RGBA", image.size, "white")
            image = Image.alpha_composite(background, image).convert("RGB")
            image.thumbnail((1000, 1000), Image.Resampling.LANCZOS)
            image.save(path, "JPEG", quality=90, optimize=True)
        return item, path, None
    except Exception as exc:
        return item, None, f"{item['store']} {product.get('title', '')}: {exc}"


def _download_slot(
    slot: str,
    candidates: list[dict],
    initial: list[dict],
    stage: Path,
) -> list[tuple[dict, Path]]:
    goal = TARGETS[slot]
    success: list[tuple[dict, Path]] = []
    attempted: set[str] = set()

    def run_batch(batch: list[dict]) -> list[tuple[dict, Path]]:
        results = []
        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = [executor.submit(_save_image, item, stage) for item in batch]
            for future in as_completed(futures):
                item, path, error = future.result()
                attempted.add(item["link"])
                if path:
                    results.append((item, path))
                elif error:
                    print("Skipped image:", error)
        return results

    for batch_start in range(0, len(initial), 32):
        success.extend(run_batch(initial[batch_start:batch_start + 32]))
    success = success[:goal]

    remaining = [item for item in candidates if item["link"] not in attempted]
    while len(success) < goal and remaining:
        batch = remaining[:16]
        remaining = remaining[16:]
        success.extend(run_batch(batch))
        success = success[:goal]
    if len(success) < goal:
        raise RuntimeError(f"{slot}: only {len(success)} of {goal} product photos downloaded")
    return success


def _row(item: dict, image_path: Path) -> dict:
    product = item["product"]
    variant = item["variant"]
    return {
        "file": f"images/{image_path.name}",
        "name": str(product.get("title", "")).strip(),
        "gender": item["gender"],
        "slot": item["slot"],
        "type": item["type"],
        "colour": item["colour"],
        "usage": item["usage"],
        "price": variant["_price_inr"],
        "link": item["link"],
        "store": item["store"],
        "style_tags": item["style_tags"],
        "source_checked_at": TODAY.isoformat(),
        "pattern": item["pattern"],
        "fit": item["fit"],
        "season": "Unknown",
        "formality": "",
        "source_image_url": item["image_url"],
        "source_published_at": item["published_at"],
        "source_gender_signal": item["gender_signal"],
        "selected_variant": str(variant.get("title", "")),
        "feed_product_id": str(product.get("id", "")),
        "source_feed_url": f"{item['base']}/products.json",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replace", action="store_true", help="replace the existing local products.csv")
    parser.add_argument("--preview", action="store_true", help="fetch metadata and print candidate counts only")
    args = parser.parse_args()

    output_csv = NEW_DIR / "products.csv"
    images_dir = NEW_DIR / "images"
    if output_csv.exists() and not args.replace:
        raise SystemExit(f"{output_csv} already exists; use --replace to regenerate it")

    supported = _supported_types()
    by_slot, feed_counts = fetch_candidates(supported)
    selected, shortages = select_candidates(by_slot)
    print("Public feed product counts:", json.dumps(feed_counts, sort_keys=True))
    print("Eligible 2026 products with available variant, price, colour, and image:",
          json.dumps({slot: len(items) for slot, items in by_slot.items()}, sort_keys=True))
    print("Selected target split:", json.dumps({slot: len(items) for slot, items in selected.items()}, sort_keys=True))
    if shortages:
        raise SystemExit("Not enough verified products for target: " + ", ".join(f"{key} short by {value}" for key, value in shortages.items()))
    if args.preview:
        return 0

    images_dir.mkdir(parents=True, exist_ok=True)
    all_rows: list[dict] = []
    store_counts: Counter[str] = Counter()
    with tempfile.TemporaryDirectory(prefix="vibefit_feed_", dir=str(NEW_DIR)) as temp_name:
        stage = Path(temp_name)
        chosen_with_images: list[tuple[dict, Path]] = []
        for slot, goal in TARGETS.items():
            downloaded = _download_slot(slot, by_slot.get(slot, []), selected[slot], stage)
            chosen_with_images.extend(downloaded)
        if len(chosen_with_images) != sum(TARGETS.values()):
            raise RuntimeError(f"expected 300 downloaded products, got {len(chosen_with_images)}")

        final_links: set[str] = set()
        final_ids: set[str] = set()
        for item, staged_image in chosen_with_images:
            link = item["link"]
            product_id = str(item["product"].get("id", ""))
            if link in final_links or (item["store"], product_id) in final_ids:
                continue
            final_links.add(link)
            final_ids.add((item["store"], product_id))
            destination = images_dir / staged_image.name
            shutil.copy2(staged_image, destination)
            all_rows.append(_row(item, destination))
            store_counts[item["store"]] += 1

    if len(all_rows) != 300:
        raise RuntimeError(f"expected 300 unique product rows after de-duplication, got {len(all_rows)}")
    with output_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(all_rows)

    manifest = {
        "collection_checked_at": TODAY.isoformat(),
        "collection_size": len(all_rows),
        "target_split": TARGETS,
        "actual_split": dict(Counter(row["slot"] for row in all_rows)),
        "store_counts": dict(sorted(store_counts.items())),
        "feed_counts": feed_counts,
        "method": "public products.json product metadata; available variant prices; original product-page image URLs",
        "sources": {name: f"{base}/products.json" for name, base in FEEDS.items()},
    }
    (NEW_DIR / "fetch_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(all_rows)} products and images to {output_csv}")
    print("Store distribution:", json.dumps(dict(sorted(store_counts.items())), sort_keys=True))
    print("Each row retains the product page, direct source-image URL, checked date, and source variant.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
