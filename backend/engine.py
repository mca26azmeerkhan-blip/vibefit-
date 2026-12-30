import colorsys
import hashlib
import json
import math
import os
import re
import urllib.parse
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn

import occasion_rules as occ_rules
from schemas import MoodBoardOutfit, ParsedIntent, ProductCard, RequestedItem, SwapCandidate

# Exact color dictionary matching the Colab training notebook
COLOR_RGB: Dict[str, Tuple[int, int, int]] = {
    "Black": (20, 20, 22), "White": (245, 245, 242), "Off White": (238, 234, 222),
    "Cream": (236, 224, 198), "Beige": (212, 192, 158), "Nude": (218, 185, 160),
    "Tan": (186, 138, 92), "Brown": (110, 72, 48), "Coffee Brown": (84, 54, 38),
    "Grey": (128, 130, 134), "Charcoal": (58, 62, 66), "Silver": (192, 196, 202),
    "Navy Blue": (24, 42, 86), "Blue": (45, 98, 185), "Turquoise Blue": (42, 165, 178),
    "Teal": (20, 118, 122), "Green": (46, 132, 72), "Olive": (96, 106, 56),
    "Sea Green": (92, 168, 146), "Lime Green": (146, 194, 58), "Mint": (152, 214, 188),
    "Red": (188, 36, 44), "Maroon": (118, 28, 40), "Burgundy": (112, 24, 52),
    "Rust": (168, 72, 42), "Orange": (224, 118, 38), "Peach": (238, 178, 152),
    "Yellow": (230, 196, 48), "Mustard": (198, 152, 34), "Gold": (204, 168, 68),
    "Bronze": (160, 110, 62), "Copper": (182, 104, 62), "Pink": (228, 138, 166),
    "Magenta": (196, 42, 122), "Rose": (212, 112, 128), "Lavender": (178, 156, 212),
    "Purple": (118, 56, 148), "Mauve": (162, 118, 138), "Khaki": (168, 152, 112),
    "Multi": (135, 120, 130), "Grey Melange": (146, 148, 152),
}

NEUTRAL_COLORS = {
    "Black", "White", "Off White", "Cream", "Beige", "Nude", "Grey", "Charcoal",
    "Silver", "Brown", "Coffee Brown", "Tan", "Khaki", "Navy Blue",
}
BROWN_FAMILY = {"Brown", "Coffee Brown", "Tan", "Rust", "Bronze", "Copper", "Khaki", "Beige"}
BLACK_FAMILY = {"Black", "Charcoal", "Grey", "Silver"}
BUSY_PATTERNS = {"printed", "striped", "checked", "floral"}
YOUTH_PRODUCT_RE = re.compile(
    r"(?i)(?:\b(?:kids?|boys?|girls?|infants?|toddlers?|children|youth|junior)\b|"
    r"\bkids?\s*wear\b|\b(?:baby|toddler)\s+wear\b)"
)

# A known source-catalogue metadata failure: the original kids novelty tees
# lost their children's label in the cleaned Unisex titles. Keep this narrow so
# adult Tantra men's/women's pieces and adult graphic tees remain available.
SUSPECT_UNISEX_PRODUCT_RE = re.compile(
    r"(?i)^tantra\s+unisex\s+printed\s+.*\b(?:tshirts?|t-shirts?)\b"
)

STYLE_TYPE_AFFINITY = {
    "streetwear": {
        "top": {"Tshirts": 0.42, "Shirts": 0.32, "Jackets": 0.18, "Sweatshirts": 0.20},
        "bottom": {"Jeans": 0.42, "Trousers": 0.30, "Shorts": 0.18, "Track Pants": 0.20, "Skirts": 0.12},
        "footwear": {"Casual Shoes": 0.38, "Sports Shoes": 0.32, "Boots": 0.28, "Flats": 0.10},
        "accessory": {"Caps": 0.24, "Backpacks": 0.23, "Sunglasses": 0.18, "Watches": 0.08},
        "onepiece": {"Dresses": 0.12},
    },
    "minimal": {
        "top": {"Shirts": 0.24, "Tops": 0.20, "Tshirts": 0.12},
        "bottom": {"Trousers": 0.27, "Jeans": 0.18, "Skirts": 0.16},
        "footwear": {"Casual Shoes": 0.18, "Flats": 0.20, "Formal Shoes": 0.16},
        "accessory": {"Watches": 0.18, "Handbags": 0.10, "Sunglasses": 0.12},
        "onepiece": {"Dresses": 0.18, "Jumpsuit": 0.12},
    },
    "classy": {
        "top": {"Shirts": 0.28, "Tops": 0.24, "Kurtas": 0.12},
        "bottom": {"Trousers": 0.28, "Skirts": 0.18, "Jeans": 0.10},
        "footwear": {"Formal Shoes": 0.26, "Heels": 0.24, "Flats": 0.18, "Casual Shoes": 0.12},
        "accessory": {"Watches": 0.16, "Clutches": 0.16, "Handbags": 0.14, "Belts": 0.08},
        "onepiece": {"Dresses": 0.30, "Jumpsuit": 0.16},
    },
    "bold": {
        "top": {"Tops": 0.24, "Tshirts": 0.18, "Shirts": 0.15},
        "bottom": {"Skirts": 0.20, "Jeans": 0.16, "Shorts": 0.16, "Trousers": 0.12},
        "footwear": {"Heels": 0.20, "Flats": 0.12, "Casual Shoes": 0.12},
        "accessory": {"Earrings": 0.20, "Clutches": 0.16, "Sunglasses": 0.16, "Handbags": 0.12},
        "onepiece": {"Dresses": 0.24, "Jumpsuit": 0.18},
    },
    "sporty": {
        "top": {"Tshirts": 0.36, "Sweatshirts": 0.20, "Jackets": 0.16},
        "bottom": {"Track Pants": 0.36, "Shorts": 0.30, "Leggings": 0.26},
        "footwear": {"Sports Shoes": 0.42, "Sports Sandals": 0.18},
        "accessory": {"Backpacks": 0.18, "Caps": 0.16, "Watches": 0.12},
    },
}

STYLE_TITLE_CUES = {
    "streetwear": ("oversized", "baggy", "cargo", "distressed", "graphic", "street", "urban", "varsity", "sneaker", "denim", "jogger", "hoodie", "colorblock", "skater", "ripped"),
    "minimal": ("solid", "plain", "minimal", "classic", "basic", "clean", "essential", "simple", "oxford", "tailored"),
    "classy": ("tailored", "formal", "classic", "oxford", "loafers", "satin", "elegant", "heels", "pumps", "structured"),
    "bold": ("printed", "floral", "sequins", "colourblocked", "colorblocked", "graphic", "embellished", "statement", "embroidered"),
    "sporty": ("sport", "training", "running", "dry fit", "active", "gym", "athletic", "performance", "track", "sneaker"),
    "ethnic": ("kurta", "saree", "lehenga", "ethnic", "embroidered", "silk", "festive"),
}


def explicit_style_vibe(query: str) -> Optional[str]:
    """Map clear style words to the model's supported broad style labels."""
    text = normalize_prompt_text(query)
    if re.search(r"\b(?:streetwear|street style|gen\s*z|gen-z|y2k|skater|grunge|oversized|baggy|cargo)\b", text):
        return "streetwear"
    if re.search(r"\b(?:old money|quiet luxury|preppy|tailored|polished)\b", text):
        return "classy"
    if re.search(r"\b(?:minimal(?:ist)?|clean girl|simple|understated)\b", text):
        return "minimal"
    if re.search(r"\b(?:athleisure|sporty|training wear)\b", text):
        return "sporty"
    if re.search(r"\b(?:statement|bold|colorful|colourful|graphic)\b", text):
        return "bold"
    if re.search(r"\b(?:ethnic|traditional|indian wear)\b", text):
        return "ethnic"
    return None


def requested_garment(query: str) -> Optional[Tuple[str, set[str]]]:
    """Compatibility wrapper for the first explicitly requested item type."""
    requested = requested_types_by_slot(query)
    slot = requested_anchor_slot(query)
    return (slot, requested[slot]) if slot in requested else None


def normalize_prompt_text(query: str) -> str:
    """Normalize common fashion shorthand and typos without fuzzy guessing."""
    text = query.lower()
    aliases = (
        (r"\bkala\b", "black"),
        (r"\bneela\b", "blue"),
        (r"\bsafed\b", "white"),
        (r"\blal\b", "red"),
        (r"\bhara\b", "green"),
        (r"\bpeela\b", "yellow"),
        (r"\bbule\b", "blue"),
        (r"\bblak\b", "black"),
        (r"\btrowser(?:s)?\b", "trousers"),
        (r"\btrowsers\b", "trousers"),
        (r"\b(?:shrt|shrit)\b", "shirt"),
        (r"\b(?:jens|jns)\b", "jeans"),
        (r"\b(?:skrit|skrt)\b", "skirt"),
        (r"\b(?:saari|saree)\b", "saree"),
        (r"\bkurtaa\b", "kurta"),
        (r"\bstretwear\b", "streetwear"),
        (r"\bparti\b", "party"),
        (r"\bbech\b", "beach"),
        (r"\bweddng\b", "wedding"),
        (r"\bshaadi\b", "shaadi"),
    )
    for pattern, replacement in aliases:
        text = re.sub(pattern, replacement, text)
    return text


_REQUESTED_ANCHOR_PATTERNS = (
    (r"\b(?:sundress|dress(?:es)?)(?!\s+shirts?)\b|\b(?:jumpsuits?|one[- ]piece|swimsuit|cover[- ]?up|sarees?|saris?|co[- ]?ords?|matching set)\b", "onepiece"),
    (r"\b(?:t[- ]?shirts?|tees?|graphic tees?|shirts?|button[- ]downs?|oxford shirts?|tops?|blouses?|crop tops?|tank tops?|camisoles?|kurtas?|kurtis?|sweatshirts?|hoodies?|sweaters?|cardigans?|overshirts?)\b", "top"),
    (r"\b(?:shorts|baggy jeans?|jeans?|denim|cargo(?: pants| trousers)?|chinos?|trousers?|pleated pants?|pants?|skirts?|churidars?|salwars?)\b", "bottom"),
    (r"\b(?:jackets?|blazers?|coats?)\b", "outerwear"),
    (r"\b(?:sneakers?|trainers?|loafers?|dress shoes?|oxfords?|sandals?|flip[- ]flops?|heels?|shoes?)\b", "footwear"),
    (r"\b(?:hats?|caps?|sunglasses|watches?|totes?|handbags?|bags?|earrings?|hoops?|necklaces?|chains?|bracelets?|bangles?|rings?|jewell?ery|accessor(?:y|ies))\b", "accessory"),
)


def requested_anchor_slot(query: str) -> Optional[str]:
    """Return the first explicitly named item category in the prompt."""
    matches = []
    text = normalize_prompt_text(query)
    for priority, (pattern, slot) in enumerate(_REQUESTED_ANCHOR_PATTERNS):
        match = re.search(pattern, text)
        if match:
            matches.append((match.start(), priority, slot))
    return min(matches)[2] if matches else None


def requested_types_by_slot(query: str) -> Dict[str, set[str]]:
    """Extract explicit product requests without limiting a prompt to one item."""
    text = normalize_prompt_text(query)
    matches = [
        (r"\b(?:sundress|dress(?:es)?)(?!\s+shirts?)\b", "onepiece", {"Dresses"}),
        (r"\bjumpsuits?\b", "onepiece", {"Jumpsuit"}),
        (r"\b(?:one[- ]piece|swimsuit|cover[- ]?up)\b", "onepiece", {"Dresses", "Jumpsuit"}),
        (r"\b(?:saree|sari)\b", "onepiece", {"Sarees"}),
        (r"\bkurta\b", "top", {"Kurtas"}),
        (r"\bkurti\b", "top", {"Kurtis"}),
        (r"\bjackets?\b", "outerwear", {"Jackets"}),
        (r"\bblazers?\b", "outerwear", {"Blazers"}),
        (r"\bcoats?\b", "outerwear", {"Coats"}),
        (r"\bcardigans?\b", "top", {"Sweaters"}),
        (r"\bovershirts?\b", "top", {"Shirts"}),
        (r"\b(?:t[- ]?shirts?|tees?|graphic tees?)\b", "top", {"Tshirts"}),
        (r"(?<!t[- ])\b(?:shirts?|button[- ]?downs?|oxford shirts?)\b", "top", {"Shirts"}),
        (r"\b(?:sweatshirts?|hoodies?)\b", "top", {"Sweatshirts"}),
        (r"\b(?:tank tops?|camisoles?)\b", "top", {"Tops", "Camisoles"}),
        (r"\b(?:crop tops?|blouses?)\b", "top", {"Tops"}),
        (r"\b(?:tops?)\b", "top", {"Tops", "Kurtas", "Kurtis", "Tunics", "Camisoles", "Sweaters", "Sweatshirts", "Shirts", "Tshirts"}),
        (r"\bsweaters?\b", "top", {"Sweaters"}),
        (r"\b(?:co[- ]?ord(?:s| set)?|matching set)\b", "onepiece", {"Dresses", "Jumpsuit", "Kurta Sets"}),
        (r"\bshorts\b", "bottom", {"Shorts"}),
        (r"\b(?:baggy jeans?|jeans?|denim)\b", "bottom", {"Jeans"}),
        (r"\b(?:cargo(?: pants| trousers)?|chinos?|trousers?|pleated pants?|pants?)\b", "bottom", {"Trousers"}),
        (r"\b(?:churidars?|salwars?)\b", "bottom", {"Churidar", "Salwar"}),
        (r"\bskirts?\b", "bottom", {"Skirts"}),
        (r"\b(?:sneakers?|trainers?)\b", "footwear", {"Casual Shoes", "Sports Shoes"}),
        (r"\b(?:loafers?|dress shoes?|oxfords?)\b", "footwear", {"Formal Shoes", "Casual Shoes"}),
        (r"\bflip[- ]flops?\b", "footwear", {"Flip Flops"}),
        (r"\bsandals?\b", "footwear", {"Sandals", "Sports Sandals"}),
        (r"\bheels?\b", "footwear", {"Heels"}),
        (r"\bshoes?\b", "footwear", {"Casual Shoes", "Formal Shoes", "Sports Shoes", "Flats", "Sandals", "Heels", "Flip Flops"}),
        (r"\b(?:hat|cap)\b", "accessory", {"Caps"}),
        (r"\bsunglasses\b", "accessory", {"Sunglasses"}),
        (r"\bwatch(?:es)?\b", "accessory", {"Watches"}),
        (r"\bbackpacks?\b", "accessory", {"Backpacks"}),
        (r"\bhandbags?\b", "accessory", {"Handbags"}),
        (r"\b(?:tote|bags?)\b", "accessory", {"Handbags", "Backpacks", "Clutches"}),
        (r"\b(?:earrings?|hoops?)\b", "accessory", {"Earrings"}),
        (r"\b(?:necklace|chain)\b", "accessory", {"Necklace and Chains", "Pendant"}),
        (r"\b(?:jewell?ery|accessor(?:y|ies))\b", "accessory", {"Bangle", "Bracelet", "Earrings", "Jewellery Set", "Necklace and Chains", "Pendant", "Ring", "Watches", "Sunglasses", "Caps", "Handbags", "Backpacks"}),
    ]
    result: Dict[str, set[str]] = {}
    for pattern, slot, types in matches:
        for match in re.finditer(pattern, text):
            # In prompts such as "I have jeans; what top should I wear?",
            # the item after "what" is a requested suggestion, not a fixed
            # product the user has selected.
            prefix = text[max(0, match.start() - 16):match.start()]
            suffix = text[match.end():match.end() + 32]
            if re.search(r"\bwhat\s*$", prefix) and re.match(
                r"\s+(?:to\s+)?wear\b", suffix
            ):
                continue
            result.setdefault(slot, set()).update(types)
    excluded = excluded_article_types_from_prompt(text)
    for slot in list(result):
        result[slot].difference_update(excluded)
        if not result[slot]:
            del result[slot]
    return result


def _request_matches_catalogue_item(item: RequestedItem, row: pd.Series) -> bool:
    return (
        str(row.get("slot", "")) == item.slot
        and (not item.article_types or str(row.get("articleType", "")) in item.article_types)
        and (not item.color or str(row.get("baseColour", "")) == item.color)
    )


_REQUEST_ITEM_PATTERNS = (
    (r"\b(?:graphic tees?|t[- ]?shirts?|tees?)\b", "top", {"Tshirts"}, "T-shirt"),
    (r"(?<![a-z-])(?:shirts?|button[- ]?downs?|oxford shirts?)\b", "top", {"Shirts"}, "shirt"),
    (r"\b(?:tank tops?|camisoles?)\b", "top", {"Tops", "Camisoles"}, "tank top"),
    (r"\b(?:crop tops?|blouses?)\b", "top", {"Tops"}, "top"),
    (r"\btops?\b", "top", {"Tops", "Kurtas", "Kurtis", "Tunics", "Camisoles", "Sweaters", "Sweatshirts", "Shirts", "Tshirts"}, "top"),
    (r"\b(?:kurta|kurti)s?\b", "top", {"Kurtas", "Kurtis"}, "kurta"),
    (r"\b(?:jackets?|coats?|blazers?)\b", "outerwear", {"Jackets", "Blazers", "Coats"}, "jacket"),
    (r"\b(?:cardigans?|sweaters?|hoodies?|sweatshirts?)\b", "top", {"Sweaters", "Sweatshirts"}, "sweater"),
    (r"\bskirts?\b", "bottom", {"Skirts"}, "skirt"),
    (r"\b(?:trousers?|pants?|chinos?)\b", "bottom", {"Trousers"}, "trousers"),
    (r"\bjeans?\b", "bottom", {"Jeans"}, "jeans"),
    (r"\bshorts?\b", "bottom", {"Shorts"}, "shorts"),
    (r"\b(?:sarees?|saris?)\b", "onepiece", {"Sarees"}, "saree"),
    (r"\b(?:dress(?:es)?|sundress(?:es)?)\b", "onepiece", {"Dresses"}, "dress"),
    (r"\bjumpsuits?\b", "onepiece", {"Jumpsuit"}, "jumpsuit"),
    (r"\b(?:heels?)\b", "footwear", {"Heels"}, "heels"),
    (r"\bflats?\b", "footwear", {"Flats"}, "flats"),
    (r"\b(?:sneakers?|trainers?)\b", "footwear", {"Casual Shoes", "Sports Shoes"}, "sneakers"),
    (r"\b(?:sandals?|flip[- ]flops?)\b", "footwear", {"Sandals", "Sports Sandals", "Flip Flops"}, "sandals"),
    (r"\b(?:loafers?|oxfords?|formal shoes?)\b", "footwear", {"Formal Shoes", "Casual Shoes"}, "shoes"),
    (r"\bshoes?\b", "footwear", {"Casual Shoes", "Formal Shoes", "Sports Shoes", "Flats", "Sandals", "Heels", "Flip Flops"}, "shoes"),
    (r"\bmangalsutras?\b", "accessory", {"Necklace and Chains"}, "mangalsutra"),
    (r"\banklets?\b", "accessory", {"Anklet"}, "anklet"),
    (r"\b(?:earrings?|hoops?)\b", "accessory", {"Earrings"}, "earrings"),
    (r"\bbangles?\b", "accessory", {"Bangle"}, "bangles"),
    (r"\b(?:bracelets?|wristbands?)\b", "accessory", {"Bracelet"}, "bracelet"),
    (r"\brings?\b", "accessory", {"Ring"}, "ring"),
    (r"\bbelts?\b", "accessory", {"Belts"}, "belt"),
    (r"\b(?:necklaces?|chains?)\b", "accessory", {"Necklace and Chains", "Pendant"}, "necklace"),
    (r"\b(?:watches?|watch)\b", "accessory", {"Watches"}, "watch"),
    (r"\bsunglasses\b", "accessory", {"Sunglasses"}, "sunglasses"),
    (r"\b(?:caps?|hats?)\b", "accessory", {"Caps"}, "cap"),
    (r"\b(?:handbags?|totes?|bags?)\b", "accessory", {"Handbags", "Backpacks", "Clutches"}, "bag"),
)


def requested_items_from_prompt(query: str, gender: Optional[str] = None) -> List[RequestedItem]:
    """Parse each named product and attach the nearest explicitly named colour."""
    text = normalize_prompt_text(query)
    matches = []
    occupied: list[tuple[int, int]] = []
    for pattern, slot, types, label in _REQUEST_ITEM_PATTERNS:
        for match in re.finditer(pattern, text, re.I):
            if any(match.start() < end and match.end() > start for start, end in occupied):
                continue
            prefix = text[max(0, match.start() - 24):match.start()]
            if re.search(r"\b(?:no|not|without|avoid|exclude(?:d)?|don't want|do not want)\s+(?:any\s+)?(?:a\s+)?$", prefix):
                continue
            # Items after "what top to wear" are suggestions, not products the
            # user explicitly asked to see as the selected/requested piece.
            if re.search(r"\bwhat\s*$", prefix) and re.match(
                r"(?:top|bottom|shirt|trousers?|pants?|jeans?|skirt|shoes?|dress|jacket|accessor(?:y|ies))\s+to\s+wear\b",
                text[match.start():],
            ):
                continue
            # Only text in the user's owned-item clause gets marked as owned.
            owner_prefix = text[:match.start()]
            owner_prefix = re.split(r"[.!?;]|\bwhat\b|\b(?:suggest|recommend|pair|style)\b", owner_prefix)[-1]
            is_owned = bool(re.search(r"\b(?:i\s+have|i\s+own|i['’]ve\s+got|my)\b", owner_prefix))
            # Kurta and kurti are distinct requested types; do not broaden a
            # men's kurta request to include the women's kurti category.
            matched_text = match.group(0).lower()
            if "kurti" in matched_text:
                types = {"Kurtis"}
            elif "kurta" in matched_text:
                types = {"Kurtas"}
            if gender == "Men":
                types = types - {"Kurtis", "Skirts", "Sarees", "Dresses", "Heels", "Earrings", "Bangle", "Handbags", "Clutches"}
            elif gender == "Women":
                types = types - {"Sherwani", "Nehru Jackets"}
            if not types:
                continue
            matches.append((match.start(), match.end(), slot, types, label, is_owned))
            occupied.append((match.start(), match.end()))
    matches.sort(key=lambda item: item[0])
    if not matches:
        return []

    negative_spans = []
    exclusion_cue = re.compile(
        r"\b(?:no|not|without|avoid|exclude(?:d)?|leave out|don't want|do not want)\b",
        re.I,
    )
    exclusion_stop = re.compile(
        r"\b(?:but|prefer(?:ably)?|instead|only|wear|want|like|pick|give|show|use|for|with|budget|under|below|within|max)\b|[,.;!?]",
        re.I,
    )
    for cue in exclusion_cue.finditer(text):
        tail = text[cue.end():]
        boundary = exclusion_stop.search(tail)
        end = cue.end() + (boundary.start() if boundary else len(tail))
        negative_spans.append((cue.start(), end))

    color_matches = []
    occupied_colors: list[tuple[int, int]] = []
    for name in sorted(COLOR_KEYWORDS, key=lambda value: (-len(value), value)):
        for match in re.finditer(rf"\b{re.escape(name)}\b", text, re.I):
            if any(match.start() < end and match.end() > start for start, end in occupied_colors):
                continue
            if any(start <= match.start() < end for start, end in negative_spans):
                continue
            color_matches.append((match.start(), match.end(), COLOR_KEYWORDS[name]))
            occupied_colors.append((match.start(), match.end()))

    assigned: dict[int, str] = {}
    for color_start, color_end, color in color_matches:
        color_center = (color_start + color_end) / 2
        nearest = min(
            range(len(matches)),
            key=lambda index: abs(((matches[index][0] + matches[index][1]) / 2) - color_center),
        )
        # A later colour phrase belongs to its nearest item even when another
        # item was named first (e.g. "white shirt with blue pants").
        assigned[nearest] = color

    price_ranges = []
    range_pattern = re.compile(
        r"\b(?:between\s+)?(?:₹\s*)?(\d[\d,]*)\s*(?:to|and|[-–])\s*(?:₹\s*)?(\d[\d,]*)\b",
        re.I,
    )
    for price_match in range_pattern.finditer(text):
        low, high = int(price_match.group(1).replace(",", "")), int(price_match.group(2).replace(",", ""))
        price_ranges.append((price_match.start(), min(low, high), max(low, high)))

    result = []
    for index, (start, end, slot, types, label, is_owned) in enumerate(matches):
        color = assigned.get(index)
        requested_range = min(
            price_ranges,
            key=lambda value: abs(value[0] - (start + end) / 2),
            default=None,
        )
        result.append(RequestedItem(
            slot=slot,
            article_types=sorted(types),
            color=color,
            label=f"{color} {label}" if color else label,
            is_owned=is_owned,
            min_price_inr=requested_range[1] if requested_range else None,
            max_price_inr=requested_range[2] if requested_range else None,
        ))
    return result


def excluded_article_types_from_prompt(query: str) -> set[str]:
    """Return catalogue types named inside a negative item clause."""
    text = normalize_prompt_text(query)
    excluded: set[str] = set()
    cue = re.compile(r"\b(?:no|not|without|avoid|exclude(?:d)?|leave out|don't want|do not want)\s+(?:any\s+)?(?:a\s+)?$", re.I)
    for pattern, _slot, types, _label in _REQUEST_ITEM_PATTERNS:
        for match in re.finditer(pattern, text, re.I):
            if cue.search(text[max(0, match.start() - 32):match.start()]):
                excluded.update(types)
    return excluded


def explicitly_requests_special_accessory(query: str) -> bool:
    text = normalize_prompt_text(query)
    for match in re.finditer(r"\b(?:mangalsutras?|anklets?)\b", text, re.I):
        prefix = text[max(0, match.start() - 32):match.start()]
        if re.search(r"\b(?:no|not|without|avoid|exclude(?:d)?|don't want|do not want)\s+(?:any\s+)?(?:a\s+)?$", prefix, re.I):
            continue
        return True
    return False


def requested_specific_accessory_types(query: str) -> set[str]:
    """Return named accessories, excluding the generic word accessories."""
    text = query.lower()
    result: set[str] = set()
    patterns = (
        (r"\b(?:hat|cap)\b", {"Caps"}),
        (r"\bsunglasses\b", {"Sunglasses"}),
        (r"\bwatch(?:es)?\b", {"Watches"}),
        (r"\b(?:tote|hand)?bags?\b", {"Handbags", "Backpacks", "Clutches"}),
        (r"\b(?:earrings?|hoops?)\b", {"Earrings"}),
        (r"\b(?:necklace|chain)\b", {"Necklace and Chains", "Pendant"}),
        (r"\bbracelet\b", {"Bracelet"}),
        (r"\bbangles?\b", {"Bangle"}),
        (r"\brings?\b", {"Ring"}),
    )
    for pattern, types in patterns:
        if re.search(pattern, text):
            result.update(types)
    return result

VENUE_HINTS = {
    "five star": ("hotel", "date_night", 5),
    "taj": ("hotel", "date_night", 5),
    "fine dining": ("hotel", "date_night", 5),
    "hotel": ("hotel", "date_night", 4),
    "rooftop": ("rooftop", "date_night", 4),
    "restaurant": ("restaurant", "smart_casual", 4),
    "dinner": ("restaurant", "date_night", 4),
    "brunch": ("cafe", "smart_casual", 3),
    "cafe": ("cafe", "casual", 2),
    "coffee": ("cafe", "casual", 2),
    "club": ("club", "party", 4),
    "cocktail": ("club", "party", 4),
    "prom": ("club", "party", 4),
    "farewell": ("club", "party", 4),
    "lounge": ("club", "party", 4),
    "bar": ("club", "party", 4),
    "office": ("office", "formal", 5),
    "interview": ("office", "formal", 5),
    "corporate": ("office", "formal", 5),
    "meeting": ("office", "formal", 5),
    "workwear": ("office", "formal", 5),
    "presentation": ("office", "formal", 5),
    "conference": ("office", "formal", 5),
    "internship": ("office", "formal", 5),
    "gym": ("gym", "sports", 1),
    "workout": ("gym", "sports", 1),
    "running": ("gym", "sports", 1),
    "yoga": ("gym", "sports", 1),
    "badminton": ("gym", "sports", 1),
    "campus": ("campus", "casual", 2),
    "college": ("campus", "casual", 2),
    "temple": ("temple", "ethnic", 4),
    "puja": ("temple", "ethnic", 4),
    "pooja": ("temple", "ethnic", 4),
    "mandap": ("wedding_hall", "ethnic", 4),
    "banquet": ("wedding_hall", "ethnic", 4),
    "wedding": ("wedding_hall", "ethnic", 4),
    "reception": ("wedding_hall", "ethnic", 5),
    "shaadi": ("wedding_hall", "ethnic", 4),
    "sangeet": ("wedding_hall", "ethnic", 4),
    "home": ("home", "casual", 2),
    "beach": ("beach", "casual", 2),
    "goa": ("beach", "casual", 2),
    "resort": ("beach", "casual", 2),
    "pool": ("beach", "casual", 2),
    "vacation": ("beach", "casual", 2),
    "airport": ("travel", "casual", 2),
    "flight": ("travel", "casual", 2),
    "travel": ("travel", "casual", 2),
    "road trip": ("travel", "casual", 2),
}

# Venue-aware fashion intelligence: what colors, footwear, patterns & seasons actually belong!
VENUE_PROFILES = {
    "beach": {
        "formality": 2,
        # Kaggle labels a useful share of shorts and sun hats as sportswear.
        # Let them into the beach pool; per-slot rules below still reject gym kit.
        "allowed_usages": ["casual", "smart_casual", "sports"],
        "preferred_colors": {"White", "Off White", "Cream", "Beige", "Yellow", "Peach", "Pink", "Turquoise Blue", "Mint", "Sea Green", "Lavender", "Blue", "Rose"},
        "avoid_colors": {"Black", "Charcoal", "Coffee Brown", "Maroon", "Burgundy"},
        "prefer_patterns": {"floral", "striped", "printed", "solid"},
        "avoid_types": {"Blazers", "Suits", "Sweaters", "Sweatshirts", "Formal Shoes", "Heels", "Jackets", "Nehru Jackets", "Track Pants", "Tracksuits", "Sports Shoes", "Sports Sandals", "Backpacks", "Belts", "Wallets", "Ties", "Jeans", "Sarees", "Lehenga Choli", "Kurta Sets"},
        "preferred_types_by_slot": {
            "top": {"Shirts", "Tshirts", "Tops"},
            "bottom": {"Shorts", "Capris", "Skirts"},
            "footwear": {"Flats", "Sandals", "Flip Flops"},
            "accessory": {"Caps", "Sunglasses", "Watches"},
        },
        "prefer_footwear": {"Flats", "Sandals", "Flip Flops"},
        "prefer_seasons": {"Summer", "Spring", "All"},
        # The source catalogue labels many sunglasses as Winter; don't discard
        # useful sun accessories because of that noisy metadata.
        "avoid_seasons": set(),
    },
    "hotel": {
        "formality": 4,
        "allowed_usages": ["party", "smart_casual", "formal"],
        "preferred_colors": {"Black", "Navy Blue", "Maroon", "Burgundy", "Beige", "Cream", "White", "Gold", "Silver", "Rose", "Teal", "Olive", "Purple"},
        "avoid_colors": {"Lime Green", "Orange", "Multi"},
        "prefer_patterns": {"solid", "textured"},
        "avoid_types": {"Tshirts", "Sweatshirts", "Track Pants", "Tracksuits", "Shorts", "Leggings", "Flip Flops", "Sports Shoes", "Sports Sandals", "Backpacks", "Caps", "Jeans", "Sandals"},
        "prefer_footwear": {"Heels", "Formal Shoes", "Flats"},
        "prefer_seasons": {"All", "Fall", "Winter", "Spring", "Summer"},
        "avoid_seasons": set(),
    },
    "rooftop": {
        "formality": 4,
        "allowed_usages": ["party", "smart_casual", "formal"],
        "preferred_colors": {"Black", "Navy Blue", "Maroon", "Burgundy", "Beige", "Cream", "White", "Gold", "Silver", "Olive", "Teal"},
        "avoid_colors": {"Lime Green"},
        "prefer_patterns": {"solid", "textured"},
        "avoid_types": {"Tshirts", "Sweatshirts", "Track Pants", "Tracksuits", "Shorts", "Leggings", "Flip Flops", "Sports Shoes", "Sports Sandals", "Backpacks", "Caps", "Jeans"},
        "prefer_footwear": {"Heels", "Formal Shoes", "Flats"},
        "prefer_seasons": {"All", "Fall", "Spring", "Summer"},
        "avoid_seasons": set(),
    },
    "office": {
        "formality": 5,
        "allowed_usages": ["formal", "smart_casual"],
        "preferred_colors": {"White", "Navy Blue", "Black", "Grey", "Charcoal", "Beige", "Blue", "Brown", "Cream", "Off White"},
        "avoid_colors": {"Lime Green", "Magenta", "Neon", "Multi", "Orange", "Yellow"},
        "prefer_patterns": {"solid", "striped"},
        "avoid_types": {"Tshirts", "Sweatshirts", "Track Pants", "Tracksuits", "Shorts", "Leggings", "Flip Flops", "Sports Shoes", "Sports Sandals", "Caps", "Jeans", "Skirts", "Clutches", "Dresses", "Jumpsuit"},
        "prefer_footwear": {"Formal Shoes", "Flats", "Heels"},
        "prefer_seasons": {"All", "Summer", "Fall", "Spring", "Winter"},
        "avoid_seasons": set(),
    },
    "temple": {
        "formality": 4,
        "allowed_usages": ["ethnic"],
        "preferred_colors": {"Yellow", "Mustard", "Orange", "Red", "Maroon", "Gold", "Cream", "Off White", "White", "Peach", "Pink", "Green"},
        "avoid_colors": {"Black", "Charcoal"},
        "prefer_patterns": {"textured", "solid", "floral"},
        "avoid_types": {"Shorts", "Track Pants", "Tracksuits", "Sports Shoes", "Flip Flops", "Caps", "Backpacks", "Dresses", "Jumpsuit", "Jeans", "Skirts", "Leggings", "Tshirts", "Tops", "Shirts", "Tunics", "Sweatshirts", "Sweaters", "Blazers"},
        "prefer_footwear": {"Flats", "Sandals", "Formal Shoes", "Heels"},
        "prefer_seasons": {"All", "Summer", "Spring", "Fall"},
        "avoid_seasons": set(),
    },
    "gym": {
        "formality": 1,
        "allowed_usages": ["sports"],
        "preferred_colors": {"Black", "Charcoal", "Grey", "Navy Blue", "Blue", "Teal", "Olive", "White", "Red"},
        "avoid_colors": set(),
        "prefer_patterns": {"solid", "printed"},
        "avoid_types": {"Shirts", "Blazers", "Suits", "Formal Shoes", "Heels", "Flats", "Jeans", "Trousers", "Skirts", "Dresses", "Sarees", "Kurtas", "Kurtis", "Clutches", "Handbags", "Earrings", "Necklace and Chains", "Belts", "Ties", "Wallets", "Jumpsuit"},
        "prefer_footwear": {"Sports Shoes", "Sports Sandals"},
        "prefer_seasons": {"All", "Summer", "Spring"},
        "avoid_seasons": {"Winter"},
    },
    "club": {
        "formality": 4,
        "allowed_usages": ["party", "smart_casual"],
        "preferred_colors": {"Purple", "Maroon", "Burgundy", "Red", "Silver", "Gold", "Magenta", "Navy Blue", "Black"},
        "avoid_colors": {"Beige", "Khaki"},
        "prefer_patterns": {"textured", "solid"},
        "avoid_types": {"Track Pants", "Tracksuits", "Flip Flops", "Sports Shoes", "Sports Sandals", "Backpacks", "Caps", "Kurtas", "Kurtis", "Sarees", "Tshirts", "Wallets"},
        "prefer_footwear": {"Heels", "Formal Shoes", "Casual Shoes"},
        "prefer_seasons": {"All", "Fall", "Winter", "Spring", "Summer"},
        "avoid_seasons": set(),
    },
    "travel": {
        "formality": 2,
        "allowed_usages": ["casual", "sports", "smart_casual"],
        "preferred_colors": {"Black", "Grey", "Navy Blue", "Olive", "Beige", "White", "Charcoal", "Blue"},
        "avoid_colors": set(),
        "prefer_patterns": {"solid", "striped"},
        "avoid_types": {"Heels", "Formal Shoes", "Sarees", "Lehenga Choli", "Clutches", "Suits", "Blazers", "Shorts", "Wallets"},
        "prefer_footwear": {"Sports Shoes", "Casual Shoes", "Flats"},
        "prefer_seasons": {"All", "Summer", "Spring", "Fall"},
        "avoid_seasons": set(),
    },
    "restaurant": {
        "formality": 4,
        "allowed_usages": ["smart_casual", "party", "formal"],
        "preferred_colors": {"Maroon", "Burgundy", "Teal", "Olive", "Navy Blue", "Beige", "Cream", "White", "Rose", "Rust", "Brown"},
        "avoid_colors": {"Lime Green", "Magenta", "Multi"},
        "prefer_patterns": {"solid", "textured", "striped"},
        "avoid_types": {"Tshirts", "Sweatshirts", "Track Pants", "Tracksuits", "Shorts", "Leggings", "Flip Flops", "Sports Shoes", "Sports Sandals", "Backpacks", "Caps", "Sarees", "Lehenga Choli", "Kurta Sets", "Wallets"},
        "prefer_footwear": {"Heels", "Formal Shoes", "Flats", "Casual Shoes"},
        "prefer_seasons": {"All", "Fall", "Winter", "Spring", "Summer"},
        "avoid_seasons": set(),
    },
    "cafe": {
        "formality": 2,
        "allowed_usages": ["casual", "smart_casual"],
        "preferred_colors": {"Beige", "White", "Cream", "Off White", "Olive", "Blue", "Navy Blue", "Brown", "Tan", "Pink", "Peach", "Lavender", "Khaki"},
        "avoid_colors": {"Lime Green", "Magenta"},
        "prefer_patterns": {"solid", "striped", "floral", "checked"},
        "avoid_types": {"Track Pants", "Tracksuits", "Leggings", "Flip Flops", "Sports Shoes", "Sports Sandals", "Suits", "Blazers", "Sarees", "Lehenga Choli", "Formal Shoes", "Ties", "Wallets"},
        "prefer_footwear": {"Casual Shoes", "Flats", "Sandals"},
        "prefer_seasons": {"All", "Summer", "Spring", "Fall"},
        "avoid_seasons": set(),
    },
    "campus": {
        "formality": 2,
        "allowed_usages": ["casual", "smart_casual"],
        "preferred_colors": {"Blue", "Navy Blue", "Black", "White", "Grey", "Olive", "Beige", "Maroon", "Green", "Pink", "Yellow", "Khaki"},
        "avoid_colors": set(),
        "prefer_patterns": {"solid", "striped", "checked", "printed"},
        "avoid_types": {"Suits", "Blazers", "Sarees", "Lehenga Choli", "Heels", "Formal Shoes", "Clutches", "Ties", "Nehru Jackets", "Tracksuits", "Wallets"},
        "prefer_footwear": {"Casual Shoes", "Sports Shoes", "Flats", "Sandals"},
        "prefer_seasons": {"All", "Summer", "Spring", "Fall"},
        "avoid_seasons": set(),
    },
    "wedding_hall": {
        "formality": 5,
        "allowed_usages": ["ethnic", "party"],
        "preferred_colors": {"Maroon", "Red", "Gold", "Cream", "Off White", "Pink", "Peach", "Mustard", "Green", "Teal", "Navy Blue", "Purple", "Magenta", "Rose", "Orange"},
        "avoid_colors": {"Grey", "Charcoal", "Lime Green"},
        "prefer_patterns": {"textured", "solid", "floral"},
        "avoid_types": {"Track Pants", "Tracksuits", "Shorts", "Tshirts", "Sweatshirts", "Jeans", "Sports Shoes", "Sports Sandals", "Flip Flops", "Backpacks", "Caps", "Leggings", "Belts", "Wallets", "Ties"},
        "prefer_footwear": {"Heels", "Flats", "Formal Shoes", "Sandals"},
        "prefer_seasons": {"All", "Fall", "Winter", "Spring", "Summer"},
        "avoid_seasons": set(),
    },
}

COLOR_KEYWORDS = {
    "black": "Black", "white": "White", "cream": "Cream", "beige": "Beige",
    "navy blue": "Navy Blue", "dark blue": "Navy Blue", "navy": "Navy Blue",
    "blue": "Blue", "red": "Red", "maroon": "Maroon", "burgundy": "Burgundy",
    "wine": "Maroon", "green": "Green", "olive": "Olive", "pink": "Pink",
    "grey": "Grey", "gray": "Grey", "brown": "Brown", "tan": "Tan",
    "yellow": "Yellow", "mustard": "Mustard", "gold": "Gold", "golden": "Gold",
    "silver": "Silver", "purple": "Purple", "lavender": "Lavender",
    "orange": "Orange", "rust": "Rust", "teal": "Teal", "peach": "Peach",
}

ALLOWED_PAIRS = [
    ("top", "bottom"), ("top", "outerwear"), ("top", "footwear"), ("top", "accessory"),
    ("bottom", "outerwear"), ("bottom", "footwear"), ("bottom", "accessory"),
    ("onepiece", "outerwear"), ("onepiece", "footwear"), ("onepiece", "accessory"),
    ("outerwear", "footwear"), ("outerwear", "accessory"),
    ("footwear", "accessory"),
]
PAIR2IDX = {tuple(sorted(p)): i for i, p in enumerate(ALLOWED_PAIRS)}
N_PAIR_TYPES = len(PAIR2IDX)


class CompatibilityMLP(nn.Module):
    """Exact same PyTorch architecture trained in Colab."""

    def __init__(self, in_dim: int):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_dim, 96),
            nn.LayerNorm(96),
            nn.SiLU(),
            nn.Dropout(0.15),
            nn.Linear(96, 48),
            nn.LayerNorm(48),
            nn.SiLU(),
            nn.Dropout(0.1),
            nn.Linear(48, 1),
        )

    def forward(self, x):
        return self.net(x).squeeze(-1)


def rgb_to_hsv_deg(rgb: Tuple[int, int, int]) -> Tuple[float, float, float]:
    r, g, b = rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    return h * 360.0, s, v


def make_platform_url(platform: str, title: str) -> str:
    q = urllib.parse.quote_plus(str(title)[:80])
    if platform == "Myntra":
        slug = re.sub(r"[^a-z0-9]+", "-", str(title).lower()).strip("-")[:60]
        return f"https://www.myntra.com/{slug}"
    if platform == "Flipkart":
        return f"https://www.flipkart.com/search?q={q}"
    return f"https://www.amazon.in/s?k={q}"


def extract_budget_inr(text: str, default_budget: int = 5000) -> int:
    t = text.lower().replace(",", "")
    m = re.search(r"(?:under|below|within|budget|around|rs\.?|inr|₹)\s*(\d+(?:\.\d+)?)\s*(k)?", t)
    if m:
        val = float(m.group(1))
        if m.group(2) == "k":
            val *= 1000
        elif val < 100:
            return default_budget
        return int(val)
    m2 = re.search(r"\b(\d+(?:\.\d+)?)\s*k\b", t)
    if m2:
        return int(float(m2.group(1)) * 1000)
    return default_budget


def extract_color(text: str) -> Optional[str]:
    t = text.lower()
    excluded = occ_rules.excluded_colors(t, COLOR_KEYWORDS)
    for k in sorted(COLOR_KEYWORDS.keys(), key=len, reverse=True):
        if re.search(rf"\b{re.escape(k)}\b", t):
            color = COLOR_KEYWORDS[k]
            if color not in excluded:
                return color
    return None


def _build_demo_fallback_catalogue() -> Tuple[pd.DataFrame, np.ndarray]:
    """Small built-in Indian cross-platform catalogue so the API runs even BEFORE unzipping vibefit_bundle.zip."""
    rows = [
        # Women Date Night / Party
        (90001, "Women", "Dresses", "onepiece", "Black", "solid", "party", 4, "All", "Myntra", 1899, "Vero Moda Women Black Satin Midi Dress"),
        (90002, "Women", "Dresses", "onepiece", "Maroon", "solid", "party", 4, "All", "Flipkart", 1699, "Tokyo Talkies Women Maroon A-Line Evening Dress"),
        (90003, "Women", "Dresses", "onepiece", "Navy Blue", "solid", "smart_casual", 4, "All", "Amazon", 1799, "Harpa Women Navy Wrap Cocktail Dress"),
        (90004, "Women", "Dresses", "onepiece", "Beige", "solid", "smart_casual", 4, "Summer", "Myntra", 1999, "MANGO Women Beige Pleated Hotel Dinner Dress"),
        (90005, "Women", "Tops", "top", "White", "solid", "smart_casual", 3, "Summer", "Flipkart", 899, "ONLY Women White Satin Cowl Neck Top"),
        (90006, "Women", "Trousers", "bottom", "Black", "solid", "formal", 4, "All", "Amazon", 1199, "M&S Women Black High-Waist Tailored Trousers"),
        (90007, "Women", "Heels", "footwear", "Gold", "solid", "party", 4, "All", "Flipkart", 1199, "Metro Women Gold Block Strappy Heels"),
        (90008, "Women", "Heels", "footwear", "Black", "solid", "party", 4, "All", "Amazon", 1299, "Bata Women Black Pointed Evening Heels"),
        (90009, "Women", "Heels", "footwear", "Beige", "solid", "smart_casual", 4, "All", "Myntra", 1399, "Inc.5 Women Nude Beige Classic Pumps"),
        (90010, "Women", "Clutches", "accessory", "Gold", "textured", "party", 4, "All", "Amazon", 749, "Baggit Women Gold Embellished Evening Clutch"),
        (90011, "Women", "Watches", "accessory", "Rose", "solid", "smart_casual", 4, "All", "Myntra", 1099, "Titan Raga Women Rose Gold Minimal Watch"),
        (90012, "Women", "Clutches", "accessory", "Black", "solid", "party", 4, "All", "Flipkart", 699, "Lavie Women Black Quilted Sling Clutch"),
        # Women Gym / Sports
        (90013, "Women", "Tshirts", "top", "Black", "solid", "sports", 1, "All", "Myntra", 699, "HRX Women Black Dry-Fit Gym T-Shirt"),
        (90014, "Women", "Tshirts", "top", "Teal", "solid", "sports", 1, "Summer", "Flipkart", 649, "Puma Women Teal Training Active Tee"),
        (90015, "Women", "Leggings", "bottom", "Charcoal", "solid", "sports", 1, "All", "Amazon", 849, "Nike Women Charcoal High-Rise Gym Tights"),
        (90016, "Women", "Sports Shoes", "footwear", "White", "solid", "sports", 1, "All", "Flipkart", 1499, "Campus Women White Lightweight Running Shoes"),
        (90017, "Women", "Watches", "accessory", "Black", "solid", "sports", 1, "All", "Amazon", 499, "Fastrack Women Black Digital Sports Band"),
        # Men Date Night / Smart Casual / Formal
        (90101, "Men", "Shirts", "top", "Maroon", "solid", "smart_casual", 4, "All", "Amazon", 1299, "Arrow Men Solid Wine Maroon Slim Fit Shirt"),
        (90102, "Men", "Shirts", "top", "White", "solid", "formal", 5, "All", "Flipkart", 1099, "Raymond Men Classic White Oxford Shirt"),
        (90103, "Men", "Shirts", "top", "Navy Blue", "solid", "smart_casual", 4, "All", "Myntra", 1199, "Van Heusen Men Navy Blue Satin Collar Shirt"),
        (90104, "Men", "Shirts", "top", "Black", "solid", "party", 4, "All", "Flipkart", 1149, "Louis Philippe Men Black Evening Slim Shirt"),
        (90105, "Men", "Shirts", "top", "Beige", "solid", "smart_casual", 4, "Summer", "Amazon", 1199, "Marks & Spencer Men Beige Linen Shirt"),
        (90106, "Men", "Trousers", "bottom", "Beige", "solid", "smart_casual", 4, "All", "Myntra", 1099, "Highlander Men Khaki Beige Tailored Chinos"),
        (90107, "Men", "Trousers", "bottom", "Black", "solid", "formal", 5, "All", "Amazon", 1299, "Peter England Men Black Slim Formal Trousers"),
        (90108, "Men", "Trousers", "bottom", "Charcoal", "solid", "formal", 5, "All", "Flipkart", 1199, "Allen Solly Men Charcoal Grey Chinos"),
        (90109, "Men", "Formal Shoes", "footwear", "Brown", "solid", "formal", 4, "All", "Amazon", 1299, "Clarks Men Cognac Brown Leather Loafers"),
        (90110, "Men", "Formal Shoes", "footwear", "Black", "solid", "formal", 5, "All", "Myntra", 1399, "Red Tape Men Black Sleek Oxford Shoes"),
        (90111, "Men", "Formal Shoes", "footwear", "Tan", "solid", "smart_casual", 4, "All", "Flipkart", 1149, "Lee Cooper Men Tan Leather Penny Loafers"),
        (90112, "Men", "Watches", "accessory", "Brown", "solid", "smart_casual", 4, "All", "Myntra", 799, "Titan Men Brown Leather Strap Minimal Watch"),
        (90113, "Men", "Belts", "accessory", "Black", "solid", "formal", 5, "All", "Amazon", 549, "Woodland Men Black Reversible Leather Belt"),
        (90114, "Men", "Wallets", "accessory", "Brown", "solid", "smart_casual", 4, "All", "Flipkart", 599, "WildHorn Men Tan Brown Leather Wallet"),
        # Men Gym / Sports
        (90115, "Men", "Tshirts", "top", "Black", "solid", "sports", 1, "All", "Myntra", 599, "HRX Men Black Rapid-Dry Gym T-Shirt"),
        (90116, "Men", "Tshirts", "top", "Olive", "solid", "sports", 1, "Summer", "Flipkart", 649, "Adidas Men Olive Training Tee"),
        (90117, "Men", "Track Pants", "bottom", "Charcoal", "solid", "sports", 1, "All", "Amazon", 799, "Puma Men Charcoal Slim Gym Joggers"),
        (90118, "Men", "Sports Shoes", "footwear", "White", "solid", "sports", 1, "All", "Myntra", 1399, "Campus Men White Mesh Running Shoes"),
        (90119, "Men", "Caps", "accessory", "Black", "solid", "sports", 1, "All", "Flipkart", 399, "Nike Men Black Breathable Training Cap"),
        # Men & Women Ethnic
        (90120, "Men", "Kurtas", "top", "Maroon", "textured", "ethnic", 4, "All", "Myntra", 1499, "Manyavar Men Maroon Silk Blend Festive Kurta"),
        (90121, "Men", "Churidar", "bottom", "Cream", "solid", "ethnic", 4, "All", "Flipkart", 699, "Fabindia Men Cream Cotton Pyjama"),
        (90122, "Women", "Kurtis", "top", "Maroon", "textured", "ethnic", 4, "All", "Myntra", 1199, "Biba Women Maroon Embroidered Festive Kurta"),
        (90123, "Women", "Palazzos", "bottom", "Gold", "solid", "ethnic", 4, "All", "Amazon", 799, "W for Woman Gold Shimmer Palazzo"),
    ]
    cols = [
        "id", "gender", "articleType", "slot", "baseColour", "pattern",
        "usage", "formality", "season", "platform", "price_inr", "productDisplayName",
    ]
    df = pd.DataFrame(rows, columns=cols)
    df["is_neutral"] = df["baseColour"].isin(NEUTRAL_COLORS).astype(int)
    df["buy_url"] = [make_platform_url(p, t) for p, t in zip(df["platform"], df["productDisplayName"])]
    rng = np.random.default_rng(42)
    raw = rng.normal(0, 1, size=(len(df), 128)).astype(np.float32)
    raw /= np.linalg.norm(raw, axis=1, keepdims=True) + 1e-8
    return df, raw


class VibeFitEngine:
    """Loads Azmeer's trained Colab models (or falls back smoothly if bundle isn't unpacked yet)."""

    def __init__(self, bundle_dir: Path, images_dir: Path):
        self.bundle_dir = bundle_dir
        self.images_dir = images_dir
        self.device = torch.device("cpu")
        self.using_trained_models = False

        self.nlp_bundle = None
        self.compat_model: Optional[CompatibilityMLP] = None
        self.metrics_summary: dict = {}
        pairing_rules_path = self.bundle_dir.parent / "pairing_rules.json"
        self.pairing_rules = (
            json.loads(pairing_rules_path.read_text(encoding="utf-8"))
            if pairing_rules_path.exists()
            else {}
        )
        self.current_catalogue_error: Optional[str] = None

        self._load_artifacts()

    def _load_artifacts(self):
        cat_csv = self.bundle_dir / "data" / "catalogue_processed.csv"
        emb_npy = self.bundle_dir / "data" / "product_embeddings.npy"
        nlp_pkl = self.bundle_dir / "models" / "nlp_intent_parser.pkl"
        compat_pt = self.bundle_dir / "models" / "compatibility_mlp.pt"
        compat_cfg = self.bundle_dir / "models" / "compatibility_config.json"
        metrics_json = self.bundle_dir / "outputs" / "metrics_summary.json"

        if cat_csv.exists() and emb_npy.exists():
            self.cat_df = pd.read_csv(cat_csv).reset_index(drop=True)
            self.embs = np.load(emb_npy, allow_pickle=False).astype(np.float32)
            if self.embs.ndim != 2 or self.embs.shape[0] != len(self.cat_df):
                raise ValueError("Legacy catalogue rows and embeddings are out of step.")
            # Ensure buy_url / is_neutral exist cleanly
            if "is_neutral" not in self.cat_df.columns:
                self.cat_df["is_neutral"] = self.cat_df["baseColour"].isin(NEUTRAL_COLORS).astype(int)
            if "buy_url" not in self.cat_df.columns:
                self.cat_df["buy_url"] = [
                    make_platform_url(p, t)
                    for p, t in zip(self.cat_df["platform"], self.cat_df["productDisplayName"])
                ]
            self.cat_df["catalogue_source"] = "legacy"
            for column in ("style_tags", "fit", "source_checked_at", "added_at"):
                if column not in self.cat_df.columns:
                    self.cat_df[column] = ""
            self.using_trained_models = True
        else:
            self.cat_df, self.embs = _build_demo_fallback_catalogue()
            self.cat_df["catalogue_source"] = "legacy"
            self.cat_df["style_tags"] = ""
            self.cat_df["fit"] = ""
            self.cat_df["source_checked_at"] = ""
            self.cat_df["added_at"] = ""

        # Current products live in a separate versioned snapshot. Loading them
        # never rewrites or silently substitutes the historical bundle.
        current_pointer = self.bundle_dir.parent / "new_products" / "current_snapshot.json"
        if current_pointer.exists():
            try:
                pointer = json.loads(current_pointer.read_text(encoding="utf-8"))
                snapshot_dir = (
                    self.bundle_dir.parent / "new_products" / "snapshots" / str(pointer["snapshot"])
                )
                current_csv = snapshot_dir / "catalogue.csv"
                current_emb_path = snapshot_dir / "product_embeddings.npy"
                current_df = pd.read_csv(current_csv).reset_index(drop=True)
                current_embs = np.load(current_emb_path, allow_pickle=False).astype(np.float32)
                if current_embs.ndim != 2 or current_embs.shape[0] != len(current_df):
                    raise ValueError("Current catalogue rows and embeddings are out of step.")
                if current_embs.shape[1] != self.embs.shape[1]:
                    raise ValueError("Current product embedding dimension differs from the trained model.")
                collisions = set(self.cat_df["id"].astype(int)) & set(current_df["id"].astype(int))
                if collisions:
                    raise ValueError(f"Current product IDs collide with legacy IDs: {sorted(collisions)[:5]}")
                for column in self.cat_df.columns:
                    if column not in current_df.columns:
                        current_df[column] = ""
                current_df["catalogue_source"] = "current"
                for column in ("style_tags", "fit", "source_checked_at", "added_at"):
                    if column not in current_df.columns:
                        current_df[column] = ""
                current_df = current_df.reindex(columns=list(dict.fromkeys(
                    list(self.cat_df.columns) + list(current_df.columns)
                )))
                self.cat_df = pd.concat([self.cat_df, current_df], ignore_index=True, sort=False)
                self.embs = np.vstack([self.embs, current_embs]).astype(np.float32, copy=False)
            except Exception as exc:
                # Keep the API bootable, but report the broken snapshot and
                # return no current recommendations until it is repaired.
                self.current_catalogue_error = str(exc)

        if len(self.cat_df) != len(self.embs):
            raise ValueError("Combined catalogue rows and embeddings are out of step.")

        if nlp_pkl.exists():
            self.nlp_bundle = joblib.load(nlp_pkl)
        if compat_pt.exists() and compat_cfg.exists():
            cfg = json.loads(compat_cfg.read_text())
            model = CompatibilityMLP(int(cfg["in_dim"]))
            model.load_state_dict(torch.load(compat_pt, map_location=self.device))
            model.eval()
            self.compat_model = model
        if metrics_json.exists():
            self.metrics_summary = json.loads(metrics_json.read_text())

        # Fast lookup arrays
        self.id_to_idx = {int(pid): i for i, pid in enumerate(self.cat_df["id"].tolist())}
        self.hsv_list = [rgb_to_hsv_deg(COLOR_RGB.get(c, (128, 128, 128))) for c in self.cat_df["baseColour"]]
        self.neut_arr = self.cat_df["is_neutral"].to_numpy()
        self.form_arr = self.cat_df["formality"].to_numpy()
        self.usage_arr = self.cat_df["usage"].to_numpy()
        self.pattern_arr = self.cat_df["pattern"].to_numpy()
        self.season_arr = self.cat_df["season"].fillna("All").to_numpy()
        self.slot_arr = self.cat_df["slot"].to_numpy()
        self.color_arr = self.cat_df["baseColour"].to_numpy()
        self.current_item_ids = set(
            self.cat_df.loc[self.cat_df["catalogue_source"].eq("current"), "id"].astype(int).tolist()
        )

    @staticmethod
    def _is_youth_or_suspect_unisex_product(row: pd.Series) -> bool:
        name = str(row.get("productDisplayName", ""))
        if YOUTH_PRODUCT_RE.search(name):
            return True
        return (
            str(row.get("gender", "")) == "Unisex"
            and str(row.get("articleType", "")) == "Tshirts"
            and bool(SUSPECT_UNISEX_PRODUCT_RE.search(name))
        )

    @staticmethod
    def _adult_catalogue_rows(frame: pd.DataFrame) -> pd.DataFrame:
        names = frame["productDisplayName"].fillna("")
        youth = names.str.contains(YOUTH_PRODUCT_RE, na=False)
        suspect_unisex_novelty = (
            frame["gender"].eq("Unisex")
            & frame["articleType"].eq("Tshirts")
            & names.str.contains(SUSPECT_UNISEX_PRODUCT_RE, na=False)
        )
        return frame[~(youth | suspect_unisex_novelty)]

    def _gender_allowed_types(self, gender: str, slot: Optional[str] = None) -> set[str]:
        by_slot = self.pairing_rules.get("gender_allowed_types", {}).get(gender, {})
        if slot is not None:
            return set(by_slot.get(slot, []))
        return {article for values in by_slot.values() for article in values}

    def _gender_catalogue_frame(
        self,
        frame: pd.DataFrame,
        gender: str,
        explicit_types_by_slot: Optional[Dict[str, set[str]]] = None,
    ) -> pd.DataFrame:
        """Apply audience and explicit-item rules to a chosen catalogue tier."""
        explicit_types_by_slot = explicit_types_by_slot or {}
        same_audience = frame["gender"].isin([gender, "Unisex"])
        forbidden_types = set(
            self.pairing_rules.get("gender_forbidden_types", {}).get(gender, [])
        )
        title_cues = self.pairing_rules.get("gender_forbidden_title_cues", {}).get(gender, [])
        explicit_override = pd.Series(False, index=frame.index)
        for slot, types in explicit_types_by_slot.items():
            permitted = (
                set(types)
                - self._gender_allowed_types(gender, slot)
                - forbidden_types
            )
            if permitted:
                explicit_override |= frame["slot"].eq(slot) & frame["articleType"].isin(permitted)
        same_audience = same_audience | explicit_override
        safe = ~frame["articleType"].isin(forbidden_types)
        if title_cues:
            cue_pattern = r"\b(?:" + "|".join(re.escape(cue) for cue in title_cues) + r")\b"
            has_opposite_audience_cue = frame["productDisplayName"].fillna("").str.contains(
                cue_pattern, case=False, regex=True
            )
            safe &= ~has_opposite_audience_cue | explicit_override
        type_allowed = pd.Series(False, index=frame.index)
        for slot in set(frame["slot"].dropna().astype(str)):
            allowed = self._gender_allowed_types(gender, slot)
            # Keep an explicitly requested out-of-list item as an anchor, but
            # never let that exception override a structurally forbidden type.
            allowed |= set(explicit_types_by_slot.get(slot, set())) - forbidden_types
            type_allowed |= frame["slot"].eq(slot) & frame["articleType"].isin(allowed)
        # Catalogue gender labels are not sufficient: an item that is
        # structurally restricted to the other audience stays filtered even
        # when its row is mislabeled as Men/Women or was explicitly named.
        return frame[same_audience & safe & type_allowed]

    def _gender_current_frame(
        self, gender: str, explicit_types_by_slot: Optional[Dict[str, set[str]]] = None
    ) -> pd.DataFrame:
        """Keep a user's gender selection strict within the active collection."""
        current = self.cat_df[self.cat_df["catalogue_source"].eq("current")]
        return self._gender_catalogue_frame(current, gender, explicit_types_by_slot)

    def _gender_full_frame(
        self, gender: str, explicit_types_by_slot: Optional[Dict[str, set[str]]] = None
    ) -> pd.DataFrame:
        """Keep gender rules strict across active and legacy catalogue rows."""
        return self._gender_catalogue_frame(self.cat_df, gender, explicit_types_by_slot)

    def _apply_gender_type_rules(
        self,
        frame: pd.DataFrame,
        gender: str,
        explicit_types_by_slot: Optional[Dict[str, set[str]]] = None,
    ) -> pd.DataFrame:
        """Apply gender guardrails to both requested and automatic choices."""
        explicit_types_by_slot = explicit_types_by_slot or {}
        keep = pd.Series(False, index=frame.index)
        for slot in set(frame["slot"].dropna().astype(str)):
            allowed = self._gender_allowed_types(gender, slot)
            forbidden = set(
                self.pairing_rules.get("gender_forbidden_types", {}).get(gender, [])
            )
            allowed |= set(explicit_types_by_slot.get(slot, set())) - forbidden
            keep |= (
                frame["slot"].eq(slot)
                & frame["articleType"].isin(allowed - forbidden)
            )
        return frame[keep]

    def _style_vibe_item_score(self, idx: int, vibe: str, slot: str) -> float:
        row = self.cat_df.loc[idx]
        type_score = STYLE_TYPE_AFFINITY.get(vibe, {}).get(slot, {}).get(
            str(row["articleType"]), 0.0
        )
        name = str(row["productDisplayName"]).lower()
        cues = STYLE_TITLE_CUES.get(vibe, ())
        cue_score = min(sum(1 for cue in cues if cue in name), 3) * 0.075
        tags = {
            tag.strip().lower().replace("-", " ")
            for tag in str(row.get("style_tags", "")).replace(",", ";").split(";")
            if tag.strip()
        }
        tag_aliases = {
            "streetwear": {"gen z", "genz", "streetwear", "street style", "y2k", "skater", "grunge", "oversized", "baggy", "cargo"},
            "minimal": {"minimal", "minimalist", "clean", "understated", "quiet luxury", "old money"},
            "classy": {"classy", "old money", "quiet luxury", "tailored", "polished", "preppy"},
            "sporty": {"sporty", "activewear", "athleisure", "training"},
            "bold": {"bold", "statement", "graphic", "colorful", "colourful"},
            "ethnic": {"ethnic", "traditional", "indian wear", "indo western", "festive"},
        }
        tag_score = 0.18 if tags & tag_aliases.get(vibe, set()) else 0.0
        tag_score += 0.08 if vibe == "streetwear" and {"gen z", "oversized", "baggy", "cargo"} & tags else 0.0
        return float(type_score + cue_score + tag_score)

    def _style_item_score(self, idx: int, intent: ParsedIntent, slot: str) -> float:
        """Small title/type prior; compatibility and venue rules remain primary."""
        row = self.cat_df.loc[idx]
        name = str(row["productDisplayName"]).lower()
        score = self._style_vibe_item_score(idx, intent.style_vibe, slot)

        # Novelty Crocs/clogs often win only because this historical catalogue
        # has broad article labels. For a festive daytime brief, prefer sandals.
        if intent.venue in {"holi", "barbecue", "campus"} and slot == "footwear":
            if re.search(r"\b(?:clog|cartoon|warner bros|disney|character)\b", name):
                score -= 0.30
            elif str(row["articleType"]) in {"Sandals", "Flip Flops", "Casual Shoes"}:
                score += 0.10
        return float(score)

    @staticmethod
    def _streetwear_types_for_slot(slot: str) -> Optional[set[str]]:
        return {
            "top": {"Tshirts", "Shirts", "Jackets", "Sweatshirts"},
            "bottom": {"Jeans", "Trousers", "Shorts", "Track Pants", "Skirts"},
            "footwear": {"Casual Shoes", "Sports Shoes", "Boots"},
            "accessory": {"Caps", "Backpacks", "Sunglasses"},
            "onepiece": {"Dresses", "Jumpsuit"},
        }.get(slot)

    def _apply_style_type_filter(
        self, frame: pd.DataFrame, intent: ParsedIntent, slot: str
    ) -> pd.DataFrame:
        """Honor an explicit streetwear brief at the slot level when data allows."""
        if (
            intent.style_vibe != "streetwear"
            or explicit_style_vibe(intent.raw_query) != "streetwear"
        ):
            return frame
        allowed = self._streetwear_types_for_slot(slot)
        if not allowed:
            return frame
        styled = frame[frame["articleType"].isin(allowed)]
        return styled if not styled.empty else frame

    @staticmethod
    def _accessory_types_for_context(intent: ParsedIntent, night: bool) -> set[str]:
        """Keep automatic extras wearable for the occasion instead of using filler."""
        if intent.venue in {"funeral", "funeral_christian", "temple", "gurdwara_mosque"}:
            return set()
        if intent.venue == "beach":
            if not night:
                return {"Caps", "Sunglasses"}
            return (
                {"Watches", "Belts", "Bracelet", "Necklace and Chains"}
                if intent.gender == "Men"
                else {"Watches", "Bracelet", "Necklace and Chains", "Earrings", "Handbags"}
            )
        if intent.venue == "gym" or intent.occasion == "sports":
            return {"Caps", "Backpacks", "Watches"}
        if intent.venue in {"hotel", "rooftop", "restaurant", "club"} or intent.occasion in {"date_night", "party"}:
            if intent.gender == "Men":
                return {"Watches", "Belts", "Necklace and Chains", "Bracelet"}
            return {
                "Watches", "Belts", "Handbags", "Clutches", "Earrings",
                "Jewellery Set", "Necklace and Chains", "Pendant", "Bracelet", "Bangle", "Ring",
            }
        if intent.venue in {"office", "court", "convocation"} or intent.occasion == "formal":
            if intent.gender == "Men":
                return {"Watches", "Belts", "Wallets", "Necklace and Chains", "Bracelet"}
            return {"Watches", "Belts", "Handbags", "Earrings", "Necklace and Chains", "Bracelet"}
        if intent.gender == "Men":
            return {
                "Caps", "Backpacks", "Sunglasses", "Watches", "Belts", "Wallets",
                "Necklace and Chains", "Bracelet",
            }
        return {
            "Caps", "Backpacks", "Sunglasses", "Watches", "Belts", "Handbags",
            "Clutches", "Wallets", "Earrings", "Necklace and Chains", "Bracelet",
            "Bangle", "Ring", "Jewellery Set", "Pendant",
        }

    def _color_harmony(self, i: int, j: int) -> Tuple[float, float, float, float]:
        h1, s1, v1 = self.hsv_list[i]
        h2, s2, v2 = self.hsv_list[j]
        n1, n2 = self.neut_arr[i], self.neut_arr[j]
        v_diff = abs(v1 - v2)
        s_diff = abs(s1 - s2)
        dh = min(abs(h1 - h2), 360.0 - abs(h1 - h2))

        if n1 and n2:
            harmony = 0.85 + (0.12 if v_diff > 0.2 else 0.05)
        elif n1 or n2:
            harmony = 0.90
        elif dh <= 25:
            harmony = 0.84
        elif dh <= 60:
            harmony = 0.80
        elif 150 <= dh <= 180:
            harmony = 0.78
        elif 105 <= dh <= 135:
            harmony = 0.65
        else:
            harmony = 0.35
        return harmony, dh / 180.0, v_diff, s_diff

    def _pair_feature(self, i: int, j: int) -> np.ndarray:
        cos_sim = float(np.dot(self.embs[i], self.embs[j]))
        harmony, dh_norm, v_diff, s_diff = self._color_harmony(i, j)
        form_diff = abs(int(self.form_arr[i]) - int(self.form_arr[j])) / 4.0
        same_usage = 1.0 if self.usage_arr[i] == self.usage_arr[j] else 0.0
        both_neutral = 1.0 if (self.neut_arr[i] and self.neut_arr[j]) else 0.0
        one_neutral = 1.0 if (self.neut_arr[i] ^ self.neut_arr[j]) else 0.0
        pattern_clash = 1.0 if (self.pattern_arr[i] in BUSY_PATTERNS and self.pattern_arr[j] in BUSY_PATTERNS) else 0.0
        same_season = 1.0 if (
            self.season_arr[i] == self.season_arr[j]
            or self.season_arr[i] == "All"
            or self.season_arr[j] == "All"
        ) else 0.0
        hard_vibe_clash = 1.0 if ({self.usage_arr[i], self.usage_arr[j]} in ({"sports", "formal"}, {"sports", "ethnic"}, {"sports", "party"})) else 0.0

        pair_key = tuple(sorted((self.slot_arr[i], self.slot_arr[j])))
        oh = np.zeros(N_PAIR_TYPES, dtype=np.float32)
        if pair_key in PAIR2IDX:
            oh[PAIR2IDX[pair_key]] = 1.0

        feats = np.array([
            cos_sim, harmony, dh_norm, v_diff, s_diff,
            form_diff, same_usage, both_neutral, one_neutral,
            pattern_clash, same_season, hard_vibe_clash,
        ], dtype=np.float32)
        return np.concatenate([feats, oh])

    def _stylist_bonus(self, i: int, j: int) -> float:
        """Professional stylist tie-breaker so scores never saturate identically (fixes Colab Bug #2 & leather mismatch)."""
        bonus = 0.0
        si, sj = self.slot_arr[i], self.slot_arr[j]
        ci, cj = self.color_arr[i], self.color_arr[j]
        # STRONG leather matching rule: footwear <-> Belts/Wallets (NEVER mix brown shoes + black belt!)
        if {si, sj} == {"footwear", "accessory"}:
            other_art = str(self.cat_df.loc[j if si == "footwear" else i, "articleType"])
            is_leather_acc = other_art in ("Belts", "Wallets")
            if (ci in BROWN_FAMILY and cj in BROWN_FAMILY) or (ci in BLACK_FAMILY and cj in BLACK_FAMILY):
                bonus += 0.18 if is_leather_acc else 0.06
            elif (ci in BROWN_FAMILY and cj == "Black") or (ci == "Black" and cj in BROWN_FAMILY):
                bonus -= 0.35 if is_leather_acc else 0.08
        # Solid bottoms balance busy tops nicely
        if self.pattern_arr[i] == "solid" and self.pattern_arr[j] == "solid":
            bonus += 0.025
        elif self.pattern_arr[i] in BUSY_PATTERNS and self.pattern_arr[j] in BUSY_PATTERNS:
            bonus -= 0.08
        # Fine visual embedding alignment tie-break
        cos_sim = float(np.dot(self.embs[i], self.embs[j]))
        bonus += 0.04 * cos_sim
        return bonus

    def score_pair_batch(self, anchor_idx: int, cand_indices: List[int]) -> np.ndarray:
        if not cand_indices:
            return np.array([], dtype=np.float32)
        feats = np.vstack([self._pair_feature(anchor_idx, c) for c in cand_indices]).astype(np.float32)
        if self.compat_model is not None:
            with torch.no_grad():
                logits_t = self.compat_model(torch.tensor(feats.tolist(), dtype=torch.float32))
                logits = np.asarray(logits_t.tolist(), dtype=np.float32)
            # Soften the trained model's very large logits. This remains a ranking
            # score, not a calibrated probability of a human liking the outfit.
            base = 1.0 / (1.0 + np.exp(-logits / 5.0))
        else:
            # Fallback geometric score when Colab bundle isn't loaded yet
            base = np.array([self._color_harmony(anchor_idx, c)[0] for c in cand_indices], dtype=np.float32)
            for k, c in enumerate(cand_indices):
                f_gap = abs(int(self.form_arr[anchor_idx]) - int(self.form_arr[c]))
                base[k] -= 0.14 * max(0, f_gap - 1)
                if self.usage_arr[anchor_idx] == self.usage_arr[c]:
                    base[k] += 0.06
        # Handle accessory+accessory pairs explicitly (out-of-distribution for trained MLP
        # because ALLOWED_PAIRS has no ("accessory", "accessory") one-hot slot!).
        anchor_slot = self.slot_arr[anchor_idx]
        anchor_art = str(self.cat_df.loc[anchor_idx, "articleType"])
        if anchor_slot == "accessory":
            for k, c in enumerate(cand_indices):
                if self.slot_arr[c] != "accessory":
                    continue
                harmony, _, _, _ = self._color_harmony(anchor_idx, c)
                cos_sim = float(np.dot(self.embs[anchor_idx], self.embs[c]))
                same_season = (
                    self.season_arr[anchor_idx] == self.season_arr[c]
                    or self.season_arr[anchor_idx] == "All"
                    or self.season_arr[c] == "All"
                )
                cand_art = str(self.cat_df.loc[c, "articleType"])
                dup_penalty = 0.45 if cand_art == anchor_art else 0.0
                acc_score = 0.55 * harmony + 0.20 * (0.5 + 0.5 * cos_sim) + (0.08 if same_season else 0.0) - dup_penalty
                base[k] = float(np.clip(acc_score, 0.08, 0.92))

        # Calibrate two known Kaggle metadata artifacts so genuinely classic outfits
        # don't display misleading 40/100 scores:
        #   1. Ethnic wear (form=4) + Sandals/Flats/Heels tagged casual (form=2)
        #   2. Solid neutral Shirts/Trousers tagged casual (form=2) + Formal Shoes (form=5)
        ethnic_arts = {
            "Kurtas", "Kurtis", "Kurta Sets", "Churidar", "Salwar", "Patiala",
            "Sarees", "Lehenga Choli", "Nehru Jackets",
        }
        ethnic_fw = {"Sandals", "Flats", "Heels", "Formal Shoes"}
        formal_apparel = {"Shirts", "Trousers", "Blazers", "Suits"}
        formal_neutrals = {"Black", "Charcoal", "Grey", "Navy Blue", "White", "Off White", "Cream", "Beige", "Brown"}
        for k, c in enumerate(cand_indices):
            c_art = str(self.cat_df.loc[c, "articleType"])
            harmony, _, _, _ = self._color_harmony(anchor_idx, c)
            cos_sim = float(np.dot(self.embs[anchor_idx], self.embs[c]))
            # Case 1: Ethnic garment <-> traditional-compatible footwear
            if (
                (anchor_art in ethnic_arts and c_art in ethnic_fw and self.slot_arr[c] == "footwear")
                or (c_art in ethnic_arts and anchor_art in ethnic_fw and anchor_slot == "footwear")
            ):
                calibrated = 0.62 * harmony + 0.22 * (0.5 + 0.5 * cos_sim) + 0.06
                base[k] = max(float(base[k]), float(np.clip(calibrated, 0.55, 0.90)))
            # Case 2: Solid neutral shirt/trouser <-> Formal Shoes
            elif (
                (anchor_art in formal_apparel and c_art == "Formal Shoes")
                or (c_art in formal_apparel and anchor_art == "Formal Shoes")
            ):
                if (
                    self.pattern_arr[anchor_idx] in {"solid", "striped"}
                    and self.pattern_arr[c] in {"solid", "striped"}
                    and str(self.color_arr[anchor_idx]) in formal_neutrals
                    and str(self.color_arr[c]) in formal_neutrals
                ):
                    calibrated = 0.60 * harmony + 0.22 * (0.5 + 0.5 * cos_sim) + 0.08
                    # Extra nudge when Black apparel matches Black formal shoes cleanly
                    if str(self.color_arr[anchor_idx]) == "Black" and str(self.color_arr[c]) == "Black":
                        calibrated += 0.05
                    base[k] = max(float(base[k]), float(np.clip(calibrated, 0.58, 0.92)))

        bonuses = np.array([self._stylist_bonus(anchor_idx, c) for c in cand_indices], dtype=np.float32)
        return np.clip(base + bonuses, 0.05, 0.99)

    def score_outfit(
        self,
        item_indices: List[int],
        intent: Optional[ParsedIntent] = None,
        style_vibe: Optional[str] = None,
    ) -> float:
        scores: List[float] = []
        for a in range(len(item_indices)):
            for b in range(a + 1, len(item_indices)):
                scores.append(float(self.score_pair_batch(item_indices[a], [item_indices[b]])[0]))
        compatibility = float(np.mean(scores)) if scores else 0.5
        if (intent or style_vibe) and item_indices:
            style_scores = [
                0.5 + (
                    self._style_item_score(idx, intent, str(self.slot_arr[idx]))
                    if intent
                    else self._style_vibe_item_score(
                        idx, style_vibe, str(self.slot_arr[idx])
                    )
                )
                for idx in item_indices
            ]
            style_fit = float(np.clip(np.mean(style_scores), 0.2, 0.95))
            return float(np.clip(0.78 * compatibility + 0.22 * style_fit, 0.05, 0.99))
        return compatibility

    def parse_intent(
        self,
        query: str,
        gender_override: Optional[str] = None,
        budget_override: Optional[int] = None,
        color_override: Optional[str] = None,
        accessory_mode: str = "auto",
        build_around: str = "auto",
        requested_items_override: Optional[List[RequestedItem]] = None,
    ) -> ParsedIntent:
        t = normalize_prompt_text(query)
        occ = "casual"
        style = "minimal"
        gender = "Women"

        if self.nlp_bundle is not None:
            vec = self.nlp_bundle["vectorizer"].transform([t])
            occ = str(self.nlp_bundle["models"]["occasion"].predict(vec)[0])
            style = str(self.nlp_bundle["models"]["style"].predict(vec)[0])
        else:
            if any(k in t for k in ["gym", "sport", "workout", "run", "jog", "fitness"]):
                occ, style = "sports", "sporty"
            elif any(k in t for k in ["date", "dinner", "romantic", "rooftop", "anniversary"]):
                occ, style = "date_night", "classy"
            elif any(k in t for k in ["wedding", "diwali", "eid", "festive", "ethnic", "kurta", "saree", "shaadi"]):
                occ, style = "ethnic", "ethnic"
            elif any(k in t for k in ["office", "interview", "formal", "meeting", "corporate"]):
                occ, style = "formal", "classy"
            elif any(k in t for k in ["party", "club", "prom", "night out", "birthday"]):
                occ, style = "party", "bold"
            elif any(k in t for k in ["brunch", "smart casual", "semi formal"]):
                occ, style = "smart_casual", "minimal"

        explicit_style = explicit_style_vibe(t)
        if explicit_style:
            style = explicit_style

        # A short product request is not evidence of a gym, party, or formal
        # occasion. The small intent model can overfit words such as “jeans”
        # and label a plain item request as sportswear, filtering the requested
        # product away. Use a neutral styling context unless the prompt names
        # an occasion or a venue.
        has_explicit_context = bool(occ_rules.KNOWN.search(t))
        if requested_types_by_slot(t) and not has_explicit_context:
            occ = "casual"
            if not explicit_style:
                style = "minimal"

        # Multi-cue venue & occasion resolver (handles compound prompts like
        # "beach wedding", "party on a beach", "brunch at a cafe", "fine dining at a hotel"!)
        venue = "general"
        explicit_sport_activity = bool(re.search(
            r"\b(?:gym|sports?|workouts?|fitness|running|run|jogging|jog|yoga|badminton|training|cardio|surf(?:ing)?|swim(?:ming)?|volleyball)\b",
            t,
        ))
        formality_map = {"sports": 1, "casual": 2, "smart_casual": 3, "date_night": 4, "party": 4, "ethnic": 4, "formal": 5}
        formality_target = formality_map.get(occ, 3)

        matched_cues = []
        for kw, (v_name, v_occ, v_form) in VENUE_HINTS.items():
            if re.search(rf"\b{re.escape(kw)}\b", t):
                matched_cues.append((kw, v_name, v_occ, v_form))

        if matched_cues:
            matched_venues = {c[1] for c in matched_cues}
            matched_occs = {c[2] for c in matched_cues}
            # 1. Surface-constrained physical setting takes priority for venue safety
            #    ("beach wedding" -> beach footwear/safety, "party on a beach" -> beach).
            if "beach" in matched_venues:
                venue = "beach"
                if matched_occs & {"ethnic"} or re.search(r"\b(?:wedding|shaadi|sangeet|reception|ceremony)\b", t):
                    occ = "ethnic"
                    formality_target = 4
                elif "party" in matched_occs or re.search(r"\b(?:party|club|cocktail)\b", t):
                    occ = "party"
                    formality_target = 3
                elif re.search(r"\b(?:surf(?:ing)?|swim(?:ming)?|beach volleyball|beach run|beach workout)\b", t):
                    occ = "sports"
                    formality_target = 1
                elif re.search(r"\b(?:date|dinner|romantic|sunset dinner)\b", t):
                    occ = "date_night"
                    formality_target = 2
                else:
                    occ = "casual"
                    formality_target = 2
            elif "gym" in matched_venues:
                venue = "gym"
                occ = "sports"
                formality_target = 1
            else:
                # Prefer the highest-formality / most specific matched cue;
                # treat "dinner" as an occasion modifier rather than overriding a real venue ("hotel", "rooftop", "restaurant").
                best_kw, best_venue, best_occ, best_form = max(
                    matched_cues,
                    key=lambda c: (0 if c[0] == "dinner" else 1, c[3], len(c[0])),
                )
                venue = best_venue
                formality_target = best_form
                # Preserve specific occasion modifiers (e.g., "brunch at a cafe" -> smart_casual @ 3,
                # "wedding dinner" -> ethnic @ 5, "fine dining date at a hotel" -> date_night @ 5).
                if "wedding_hall" in matched_venues or "temple" in matched_venues:
                    occ = "ethnic"
                    formality_target = max(formality_target, 4)
                elif "office" in matched_venues:
                    occ = "formal"
                    formality_target = 5
                elif "smart_casual" in matched_occs and best_occ == "casual":
                    occ = "smart_casual"
                    formality_target = max(formality_target, 3)
                elif "date_night" in matched_occs and best_occ in ("casual", "smart_casual"):
                    occ = "date_night"
                elif occ == "casual" and best_occ in ("date_night", "ethnic", "formal", "party", "smart_casual"):
                    occ = best_occ
                elif occ == "sports" and not explicit_sport_activity:
                    occ = best_occ
                # Keep explicit "brunch" elevated inside cafe
                if venue == "cafe" and re.search(r"\bbrunch\b", t):
                    occ = "smart_casual"
                    formality_target = max(formality_target, 3)

        # Explicit gender cues must be whole words so terms like "manicure" do
        # not imply Men; the app's selected gender always takes precedence.
        if gender_override in ("Men", "Women"):
            gender = gender_override
        else:
            if any(occ_rules.has_word(t, w) for w in [
                "women", "woman", "girl", "ladies", "female", "saree",
                "kurti", "lehenga", "heels",
            ]):
                gender = "Women"
            elif any(occ_rules.has_word(t, w) for w in [
                "men", "man", "guy", "boys", "male", "sherwani",
            ]):
                gender = "Men"
            elif occ_rules.has_word(t, "dress") and not occ_rules.has_word(t, "gym"):
                gender = "Women"

        rule_id = occ_rules.detect(t)
        # Keep more specific venue profiles (hotel/rooftop/beach/restaurant)
        # when a user writes phrases like "hotel dinner" or "beach dinner".
        if rule_id == "dinner" and (
            venue in ("hotel", "rooftop", "beach", "temple", "wedding_hall", "office")
            or (venue == "restaurant" and occ_rules.has_word(t, "restaurant"))
        ):
            rule_id = None
        if rule_id:
            rule = occ_rules.RULES[rule_id]
            venue = rule_id
            occ = rule["occasion"]
            formality_target = rule["formality"]
            style = "ethnic" if occ == "ethnic" else "minimal"

        # Clear user style language wins over a broad classifier or venue rule.
        if explicit_style:
            style = explicit_style

        # Venue profile overrides allowed_usages cleanly!
        v_prof = VENUE_PROFILES.get(venue)
        if rule_id:
            allowed_usages = ["casual", "smart_casual", "formal", "ethnic", "party"]
        elif v_prof is not None:
            allowed_usages = list(v_prof["allowed_usages"])
            if venue == "beach" and occ == "ethnic":
                allowed_usages.extend(["ethnic", "party"])
        else:
            occ_to_usages = {
                "date_night": ["party", "smart_casual", "formal"],
                "sports": ["sports"],
                "formal": ["formal", "smart_casual"],
                "casual": ["casual", "smart_casual"],
                "party": ["party", "smart_casual"],
                "ethnic": ["ethnic", "party"],
                "smart_casual": ["smart_casual", "formal", "casual"],
            }
            allowed_usages = occ_to_usages.get(occ, ["casual", "smart_casual"])

        requested_items = requested_items_override if requested_items_override is not None else requested_items_from_prompt(t, gender=gender)
        return ParsedIntent(
            raw_query=query,
            gender=gender,
            occasion=occ,
            venue=venue,
            style_vibe=style,
            formality_target=formality_target,
            allowed_usages=allowed_usages,
            # Prompt colours belong to their adjacent requested items. A UI
            # colour control remains a separate, soft whole-look preference.
            preferred_color=color_override or extract_color(query),
            requested_items=requested_items,
            excluded_article_types=sorted(excluded_article_types_from_prompt(t)),
            excluded_colors=sorted(occ_rules.excluded_colors(query, COLOR_KEYWORDS)),
            budget_inr=int(budget_override or extract_budget_inr(query)),
            accessory_mode=accessory_mode,
            build_around=build_around,
        )

    def _row_to_card(
        self,
        idx: int,
        base_url: str,
        *,
        is_requested: bool = False,
        is_owned: bool = False,
        owned_label: Optional[str] = None,
    ) -> ProductCard:
        r = self.cat_df.loc[idx]
        pid = int(r["id"])
        color_name = str(r["baseColour"])
        rgb = COLOR_RGB.get(color_name, (110, 110, 125))
        hex_col = f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
        slot_name = str(r["slot"])
        article = str(r["articleType"])
        # Warn honestly on apparel photos where models may hold unincluded props (e.g., purse/necklace)
        item_note = None
        if slot_name in ("onepiece", "top", "bottom", "outerwear"):
            singular_map = {
                "Dresses": "Dress", "Shirts": "Shirt", "Tshirts": "T-shirt", "Tops": "Top",
                "Kurtas": "Kurta", "Kurtis": "Kurti", "Sarees": "Saree", "Tunics": "Tunic",
                "Blazers": "Blazer", "Jackets": "Jacket", "Sweaters": "Sweater",
                "Sweatshirts": "Sweatshirt", "Skirts": "Skirt", "Jumpsuit": "Jumpsuit",
            }
            item_note = f"{singular_map.get(article, article)} only"
        supabase_img_base = os.getenv("SUPABASE_IMAGE_BASE_URL", "").strip().rstrip("/")
        image_source = os.getenv("IMAGE_SOURCE", "auto").strip().lower()
        local_image_exists = (self.images_dir / f"{pid}.jpg").is_file()
        use_supabase = bool(supabase_img_base) and (
            image_source == "supabase"
            or (image_source == "auto" and not local_image_exists)
        )
        image_url = (
            f"{supabase_img_base}/{pid}.jpg"
            if use_supabase
            else f"{base_url.rstrip('/')}/api/image/{pid}"
        )
        added_at = str(r.get("added_at", "") or "").strip()
        is_new = False
        if added_at:
            try:
                age_days = (date.today() - date.fromisoformat(added_at[:10])).days
                is_new = 0 <= age_days <= 30
            except ValueError:
                is_new = False
        style_tags = [
            tag.strip()
            for tag in str(r.get("style_tags", "") or "").replace(",", ";").split(";")
            if tag.strip()
        ]
        buy_url = str(r.get("buy_url", "") or "").strip()
        is_current = str(r.get("catalogue_source", "")) == "current"
        if is_current and buy_url:
            host = (urllib.parse.urlparse(buy_url).hostname or "").lower()
            if host:
                domain = host[4:] if host.startswith("www.") else host
                buy_url = "https://www.google.com/search?q=" + urllib.parse.quote_plus(
                    f"site:{domain} {str(r['productDisplayName'])}"
                )
        return ProductCard(
            id=pid,
            name=(f"Your {owned_label or article}" if is_owned else str(r["productDisplayName"])),
            slot=slot_name,
            article_type=article,
            gender=str(r["gender"]),
            base_color=color_name,
            color_hex=hex_col,
            pattern=str(r["pattern"]),
            usage=str(r["usage"]),
            formality=int(r["formality"]),
            season=str(r["season"]),
            platform=("Your wardrobe" if is_owned else str(r["platform"])),
            price_inr=(0 if is_owned else int(r["price_inr"])),
            buy_url=("" if is_owned else buy_url),
            image_url=("" if is_owned else image_url),
            item_only_note=("Yours" if is_owned else item_note),
            is_new=(False if is_owned else is_new),
            is_older_catalogue=(False if is_owned else not is_current),
            style_tags=style_tags,
            source_checked_at=(str(r.get("source_checked_at", "")).strip() or None),
            price_is_estimate=(False if is_owned else True),
            link_kind=("product" if is_owned else "store_search" if is_current else "product"),
            is_requested=(is_requested and not is_owned),
            is_owned=is_owned,
        )

    def _filter_by_occasion_rules(
        self, frame: pd.DataFrame, occasion: str, venue: str, night: bool = False
    ) -> pd.DataFrame:
        """Hard AI stylist guardrails using full Venue × Occasion × Dress-Code matrix!"""
        df = frame.copy()
        # The source catalogue includes a small number of children's products
        # under adult and Unisex labels. Never recommend those to this app.
        df = self._adult_catalogue_rows(df)
        ethnic_types = {"Sarees", "Lehenga Choli", "Kurta Sets", "Kurtas", "Kurtis", "Churidar", "Salwar", "Patiala", "Dupatta", "Nehru Jackets"}
        athletic_types = {"Track Pants", "Tracksuits", "Shorts", "Sports Shoes", "Sports Sandals", "Flip Flops", "Leggings"}

        v_prof = VENUE_PROFILES.get(venue)
        if v_prof is not None:
            avoid_types = set(v_prof["avoid_types"])
            # For a beach wedding ("beach" + "ethnic"), allow breezy ethnic wear
            # while still keeping sand-safe footwear (no heels!).
            if venue == "beach" and occasion == "ethnic":
                avoid_types -= {"Sarees", "Lehenga Choli", "Kurta Sets", "Nehru Jackets"}
            cand = df[~df["articleType"].isin(avoid_types)]
            if venue == "beach" and occasion == "ethnic":
                beach_ethnic_types = ethnic_types | {
                    "Flats", "Sandals", "Flip Flops", "Earrings", "Jewellery Set",
                    "Necklace and Chains", "Bangle", "Bracelet", "Watches",
                    "Clutches", "Handbags",
                }
                cand = cand[cand["articleType"].isin(beach_ethnic_types)]
            if venue == "beach" and occasion != "ethnic":
                # Beanies are catalogued as Caps; they are not beach sun hats.
                cand = cand[~cand["productDisplayName"].fillna("").str.contains(r"(?i)\bbeanie\b", regex=True)]
                cand = cand[~((cand["articleType"] == "Shorts") & cand["productDisplayName"].fillna("").str.contains(r"(?i)\b(?:pants|trousers?|denim)\b", regex=True))]
                if not night:
                    sun_gear = cand[(cand["slot"] != "accessory") | cand["articleType"].isin({"Caps", "Sunglasses"})]
                    if sun_gear[sun_gear["slot"] == "accessory"].shape[0] > 0:
                        cand = sun_gear
                    dark_cap_colors = {"Black", "Charcoal", "Coffee Brown", "Maroon", "Burgundy"}
                    light_caps = cand[
                        (cand["articleType"] != "Caps")
                        | (cand["slot"] != "accessory")
                        | (~cand["baseColour"].isin(dark_cap_colors))
                    ]
                    if light_caps[(light_caps["slot"] == "accessory") & (light_caps["articleType"] == "Caps")].shape[0] > 0:
                        cand = light_caps
            if venue in ("temple", "wedding_hall"):
                cand = cand[~cand["articleType"].isin({"Belts", "Wallets", "Ties", "Shirts", "Tops"})]
            if venue not in ("temple", "wedding_hall") and occasion != "ethnic":
                cand = cand[~cand["articleType"].isin(ethnic_types)]
            if venue in ("hotel", "rooftop", "office", "restaurant"):
                no_graphic = cand[~((cand["slot"].isin(["top", "onepiece"])) & (cand["pattern"].isin(["printed", "checked"])))]
                if len(no_graphic) >= 12:
                    cand = no_graphic
            if venue == "office":
                work_garments = cand["slot"].isin({"top", "bottom", "onepiece"})
                unsuitable_words = cand["productDisplayName"].fillna("").str.contains(
                    r"(?i)\b(?:halter|crop(?:ped)?|corset|bandeau|bralette|backless|tube|"
                    r"sequin|mini|micro|partywear|party wear)\b",
                    regex=True,
                )
                party_labeled = cand["usage"].eq("party") & cand["slot"].isin({"top", "onepiece"})
                cand = cand[~(work_garments & (unsuitable_words | party_labeled))]
            if v_prof["avoid_seasons"]:
                seasonal = cand[~cand["season"].isin(v_prof["avoid_seasons"])]
                if len(seasonal) >= 12:
                    cand = seasonal
            # Keep only venue-appropriate footwear. If no suitable shoes exist,
            # return no footwear candidate instead of violating the dress code.
            if v_prof["prefer_footwear"]:
                fw_ok = cand[(cand["slot"] != "footwear") | (cand["articleType"].isin(v_prof["prefer_footwear"]))]
                # The current feed can be much smaller than the legacy training
                # catalogue. Let the ranker consider plausible casual shoes and
                # sandals when the user's budget cannot reach the ideal list.
                if venue in {"hotel", "rooftop", "restaurant"}:
                    fallback_feet = df[
                        (df["slot"] == "footwear")
                        & df["articleType"].isin({"Casual Shoes", "Sandals"})
                    ]
                    fallback_feet = fallback_feet[
                        ~fallback_feet["productDisplayName"].fillna("").str.contains(
                            r"(?i)\b(?:rain|waterproof|running|walking|training|clog)\b",
                            regex=True,
                        )
                    ]
                    if not fallback_feet.empty:
                        fw_ok = pd.concat([fw_ok[fw_ok["slot"] != "footwear"], fallback_feet])
                cand = fw_ok
            # Preserve the venue's hard exclusions even when the remaining
            # catalogue is small. The recommendation layer may relax usage tags,
            # but it should not bring back a forbidden venue item.
            return cand

        if occasion == "sports":
            allowed_sport = athletic_types | {"Tshirts", "Capris", "Watches", "Caps", "Backpacks"}
            cand = df[df["articleType"].isin(allowed_sport)]
            return cand if len(cand) >= 8 else df

        if occasion == "ethnic":
            cand = df[df["articleType"].isin(ethnic_types | {"Heels", "Flats", "Sandals", "Formal Shoes", "Clutches", "Handbags", "Earrings", "Jewellery Set", "Necklace and Chains", "Bangle", "Bracelet", "Watches"})]
            return cand if len(cand) >= 8 else df

        # General western occasions
        df = df[~df["articleType"].isin(ethnic_types)]
        if occasion == "casual":
            # Avoid Shorts & Wallets as default casual picks (e.g., movie night in AC theater)
            casual_clean = df[~df["articleType"].isin({"Shorts", "Wallets"})]
            if len(casual_clean) >= 12:
                return casual_clean
        if occasion in ("date_night", "formal", "party"):
            banned = set(athletic_types) | {"Tshirts", "Sweatshirts", "Backpacks", "Caps"}
            cand = df[~df["articleType"].isin(banned)]
            if len(cand) >= 12:
                return cand
        return df

    def _beach_item_bonus(self, idx: int, slot_name: str, used_accessory_types: Optional[set] = None) -> float:
        """A small, explicit beach-style prior on top of learned pair ranking."""
        article = str(self.cat_df.loc[idx, "articleType"])
        weights = {
            "top": {"Shirts": 0.14, "Tops": 0.13, "Tshirts": 0.11},
            "bottom": {"Shorts": 0.24, "Capris": 0.13, "Skirts": 0.12, "Trousers": -0.03},
            "footwear": {"Flip Flops": 0.12, "Sandals": 0.12, "Flats": 0.08},
            "accessory": {"Caps": 0.16, "Sunglasses": 0.16, "Watches": 0.02},
        }
        bonus = weights.get(slot_name, {}).get(article, -0.12)
        if slot_name == "accessory" and used_accessory_types and article in {"Caps", "Sunglasses"}:
            if article not in used_accessory_types:
                bonus += 0.08
        return bonus

    def _styling_tip(self, intent: ParsedIntent, item_indices: List[int]) -> str:
        by_slot = {str(self.slot_arr[index]): index for index in item_indices}
        requested_anchor = next((
            index for request_item in intent.requested_items for index in item_indices
            if str(self.slot_arr[index]) == request_item.slot
            and (not request_item.article_types or str(self.cat_df.loc[index, "articleType"]) in request_item.article_types)
            and (not request_item.color or str(self.color_arr[index]) == request_item.color)
        ), None)
        anchor = requested_anchor or by_slot.get("onepiece") or by_slot.get("top") or by_slot.get("bottom")
        colors = list(dict.fromkeys(str(self.color_arr[index]).lower() for index in item_indices))
        palette = ", ".join(colors[:3])
        style_name = {
            "streetwear": "Gen Z streetwear",
            "minimal": "minimalist",
            "classy": "polished",
            "sporty": "sporty",
            "bold": "statement",
            "ethnic": "Indian occasionwear",
        }.get(intent.style_vibe, "coordinated")
        if anchor is not None:
            article = str(self.cat_df.loc[anchor, "articleType"]).lower()
            tip = f"Let the {article} lead this {style_name} look and keep the palette connected with {palette}."
        else:
            tip = f"Keep this {style_name} look balanced with a connected {palette} palette."
        accessories = [
            str(self.cat_df.loc[index, "articleType"]).lower()
            for index in item_indices
            if self.slot_arr[index] == "accessory"
        ]
        if accessories:
            tip += f" Finish with the {', '.join(accessories)} without adding another focal piece."
        elif intent.venue in {"funeral", "funeral_christian"}:
            tip += " Keep accessories understated for the occasion."
        else:
            tip += " Accessories are optional; add one only if you want a little more detail."
        return tip

    def _beach_pair_bonus(self, left_idx: int, right_idx: int, night: bool = False) -> float:
        """Prefer a restrained coastal palette and repeat colors to unify a look."""
        left = str(self.color_arr[left_idx])
        right = str(self.color_arr[right_idx])
        left_group = self._beach_color_group(left)
        right_group = self._beach_color_group(right)
        base = -0.025
        if left == right:
            base = 0.07
        elif left_group == right_group and left_group in {"neutral", "ocean", "earth", "purple"}:
            base = 0.07
        elif "neutral" in {left_group, right_group}:
            base = 0.12
        elif {left_group, right_group} == {"ocean", "earth"}:
            base = 0.07
        elif {left_group, right_group} == {"warm", "ocean"}:
            base = 0.035
        elif {left_group, right_group} == {"warm", "earth"}:
            base = 0.09
        elif {left_group, right_group} == {"warm", "purple"}:
            base = -0.12
        elif left_group == right_group == "warm":
            base = 0.02
        elif {left_group, right_group} == {"purple", "ocean"}:
            base = 0.05
        else:
            harmony = self._color_harmony(left_idx, right_idx)[0]
            base = 0.025 if harmony >= 0.78 else -0.025

        if not night:
            beach_avoid = {"Black", "Charcoal", "Coffee Brown", "Maroon", "Burgundy"}
            for idx, color in ((left_idx, left), (right_idx, right)):
                if color in beach_avoid and self.slot_arr[idx] in {"top", "bottom", "onepiece"}:
                    base -= 0.18
        return base

    @staticmethod
    def _beach_color_group(color: str) -> str:
        if color in {"White", "Off White", "Cream", "Beige", "Nude", "Grey", "Grey Melange", "Silver", "Khaki", "Tan"}:
            return "neutral"
        if color in {"Blue", "Navy Blue", "Turquoise Blue", "Teal", "Sea Green", "Mint", "Green"}:
            return "ocean"
        if color in {"Brown", "Coffee Brown", "Olive"}:
            return "earth"
        if color in {"Peach", "Pink", "Rose", "Yellow", "Mustard", "Orange", "Red", "Rust"}:
            return "warm"
        if color in {"Lavender", "Purple", "Mauve", "Magenta"}:
            return "purple"
        return "dark"

    def recommend(
        self,
        query: str,
        base_url: str,
        gender_override: Optional[str] = None,
        budget_override: Optional[int] = None,
        color_override: Optional[str] = None,
        n_outfits: int = 3,
        accessory_mode: str = "auto",
        build_around: str = "auto",
        requested_items_override: Optional[List[RequestedItem]] = None,
    ) -> Tuple[ParsedIntent, List[MoodBoardOutfit]]:
        intent = self.parse_intent(
            query, gender_override, budget_override, color_override,
            accessory_mode, build_around,
            requested_items_override,
        )
        if self.current_catalogue_error or not self.current_item_ids:
            return intent, []
        requested_by_slot = requested_types_by_slot(query)
        requested_items = intent.requested_items
        for item in requested_items:
            if item.article_types:
                requested_by_slot.setdefault(item.slot, set()).update(item.article_types)
        query_has_occasion = (
            occ_rules.detect(query) is not None
            or bool(occ_rules.KNOWN.search(query))
            or any(
                occ_rules.has_word(query, word) for word in VENUE_HINTS
            )
        )
        if not query_has_occasion and not requested_by_slot and not explicit_style_vibe(query):
            return intent, []

        gender_df = self._gender_current_frame(intent.gender, requested_by_slot).copy()
        gender_df = self._apply_gender_type_rules(gender_df, intent.gender, requested_by_slot)
        excluded_types = set(intent.excluded_article_types)
        if excluded_types:
            gender_df = gender_df[~gender_df["articleType"].isin(excluded_types)]

        rule_id = occ_rules.detect(query)
        if rule_id == "dinner" and (
            intent.venue in ("hotel", "rooftop", "beach", "temple", "wedding_hall", "office")
            or (intent.venue == "restaurant" and occ_rules.has_word(query, "restaurant"))
        ):
            rule_id = None
        if rule_id:
            rule = occ_rules.RULES[rule_id]
            intent = intent.model_copy(update={
                "venue": rule_id,
                "occasion": rule["occasion"],
                "formality_target": rule["formality"],
                "allowed_usages": ["casual", "smart_casual", "formal", "ethnic", "party"],
            })
            rule_gender_df = self._gender_full_frame(intent.gender, requested_by_slot).copy()
            rule_gender_df = self._apply_gender_type_rules(rule_gender_df, intent.gender, requested_by_slot)
            if excluded_types:
                rule_gender_df = rule_gender_df[~rule_gender_df["articleType"].isin(excluded_types)]
            return intent, self._rule_outfits(
                intent,
                rule,
                rule_gender_df,
                occ_rules.excluded_colors(query, COLOR_KEYWORDS),
                base_url,
                n_outfits,
            )

        is_night = bool(re.search(r"\b(?:night|evening|sunset|after dark)\b", query.lower()))
        strict_df = self._filter_by_occasion_rules(
            gender_df, intent.occasion, intent.venue, night=is_night
        )
        banned_colors = occ_rules.excluded_colors(query, COLOR_KEYWORDS)
        strict_df = strict_df[~strict_df["baseColour"].isin(banned_colors)]
        full_gender_df = self._gender_full_frame(intent.gender, requested_by_slot).copy()
        full_gender_df = self._apply_gender_type_rules(full_gender_df, intent.gender, requested_by_slot)
        if excluded_types:
            full_gender_df = full_gender_df[~full_gender_df["articleType"].isin(excluded_types)]
        legacy_gender_df = full_gender_df[full_gender_df["catalogue_source"].eq("legacy")]
        legacy_strict_df = self._filter_by_occasion_rules(
            legacy_gender_df, intent.occasion, intent.venue, night=is_night
        )
        legacy_strict_df = legacy_strict_df[~legacy_strict_df["baseColour"].isin(banned_colors)]
        legacy_sub = legacy_strict_df[legacy_strict_df["usage"].isin(intent.allowed_usages)].copy()
        if len(legacy_sub) < 18:
            legacy_sub = legacy_strict_df.copy()
        sub = strict_df[strict_df["usage"].isin(intent.allowed_usages)].copy()
        requested_accessories = requested_by_slot.get("accessory", set())
        beach_sun_accessories = (
            intent.venue == "beach"
            and intent.occasion != "ethnic"
            and not is_night
            and not requested_accessories - {"Caps", "Sunglasses"}
        )
        # Keep strict occasion rules even when relaxing usage tag!
        if len(sub) < 18:
            sub = strict_df.copy()
        explicitly_wants_shorts = bool(re.search(r"\bshorts?\b", query.lower()))
        beach_footwear_prices = strict_df[
            (strict_df["slot"] == "footwear")
            & strict_df["articleType"].isin({"Flats", "Sandals", "Flip Flops"})
        ]["price_inr"]
        min_beach_footwear = int(beach_footwear_prices.min()) if len(beach_footwear_prices) else 900

        def owned_request_for_slot(slot_name: str) -> Optional[RequestedItem]:
            return next((item for item in requested_items if item.slot == slot_name and item.is_owned), None)

        def owned_match(index: int, slot_name: str) -> Optional[RequestedItem]:
            row = self.cat_df.loc[index]
            return next((
                item for item in requested_items
                if item.is_owned and item.slot == slot_name and _request_matches_catalogue_item(item, row)
            ), None)

        def candidate_cost(index: int, slot_name: str) -> int:
            return 0 if owned_match(index, slot_name) else int(self.cat_df.loc[index, "price_inr"])

        def slot_pool(slot_name: str, max_price: int, exclude_ids: set) -> List[int]:
            # Never relax the price ceiling: doing so can make the final look
            # exceed the user's total budget before the UI has a chance to warn.
            def from_source(source: pd.DataFrame) -> pd.DataFrame:
                slot_owner = owned_request_for_slot(slot_name)
                exempt_owned_ids: set[int] = set()
                if slot_owner is not None:
                    owner_mask = source["slot"].eq(slot_name) & source["articleType"].isin(slot_owner.article_types)
                    if slot_owner.color:
                        owner_mask &= source["baseColour"].eq(slot_owner.color)
                    exempt_owned_ids = set(source.loc[owner_mask, "id"].astype(int))
                p = source[
                    (source["slot"] == slot_name)
                    & ((source["price_inr"] <= max_price) | source["id"].isin(exempt_owned_ids))
                    & (~source["id"].isin(set(exclude_ids) - exempt_owned_ids))
                ]
                p = self._apply_style_type_filter(p, intent, slot_name)
                slot_requests = [item for item in requested_items if item.slot == slot_name]
                if slot_requests:
                    allowed_types = {article for item in slot_requests for article in item.article_types}
                    if allowed_types:
                        p = p[p["articleType"].isin(allowed_types)]
                    required_colors = {item.color for item in slot_requests if item.color}
                    if required_colors:
                        p = p[p["baseColour"].isin(required_colors)]
                    lower_bounds = [
                        item.min_price_inr for item in slot_requests
                        if item.min_price_inr is not None and not item.is_owned
                    ]
                    upper_bounds = [
                        item.max_price_inr for item in slot_requests
                        if item.max_price_inr is not None and not item.is_owned
                    ]
                    if lower_bounds:
                        p = p[p["price_inr"] >= max(lower_bounds)]
                    if upper_bounds:
                        p = p[p["price_inr"] <= min(upper_bounds)]
                requested_types = requested_by_slot.get(slot_name)
                if requested_types:
                    p = p[p["articleType"].isin(requested_types)]
                if slot_name == "footwear" and intent.venue not in {"home", "beach"} and any(
                    self.cat_df.loc[index, "articleType"] in {"Shirts", "Tshirts"}
                    for index in picked
                ):
                    p = p[~p["productDisplayName"].fillna("").str.contains(r"\b(?:clogs?|slides?)\b", case=False, regex=True)]
                if slot_name == "accessory":
                    explicitly_named = explicitly_requests_special_accessory(query)
                    if not explicitly_named:
                        p = p[~p["productDisplayName"].fillna("").str.contains(r"\b(?:mangalsutra|anklet)\b", case=False, regex=True)]
                    if not requested_by_slot.get("accessory"):
                        p = p[p["articleType"].isin(self._accessory_types_for_context(intent, is_night))]
                    if used_accessory_types:
                        p = p[~p["articleType"].isin(used_accessory_types)]
                    if beach_sun_accessories and used_accessory_types:
                        p = p[p["articleType"].isin({"Caps", "Sunglasses"} - used_accessory_types)]
                if intent.venue == "beach" and slot_name == "bottom" and explicitly_wants_shorts:
                    shorts = p[p["articleType"] == "Shorts"]
                    if len(shorts):
                        p = shorts
                return p

            if slot_name == "accessory" and intent.venue in {
                "funeral", "funeral_christian", "temple", "gurdwara_mosque"
            }:
                return []
            p = from_source(sub)
            if p.empty:
                p = from_source(strict_df)
            if p.empty:
                p = from_source(legacy_sub)
            if p.empty:
                p = from_source(legacy_strict_df)
            if len(p) == 0:
                return []
            v_prof = VENUE_PROFILES.get(intent.venue)
            form_dist = (p["formality"] - intent.formality_target).abs()
            # Keep the legacy summary field populated for the UI, but don't
            # apply an item-specific colour to every other slot.
            has_item_colors = any(item.color for item in requested_items)
            color_bonus = (p["baseColour"] == intent.preferred_color).astype(float) * 2.5 if intent.preferred_color and not has_item_colors else 0.0
            venue_color_bonus = (p["baseColour"].isin(v_prof["preferred_colors"]).astype(float) * 1.15 - p["baseColour"].isin(v_prof["avoid_colors"]).astype(float) * 1.6) if v_prof else 0.0
            venue_pat_bonus = (p["pattern"].isin(v_prof["prefer_patterns"]).astype(float) * 0.55) if v_prof else 0.0
            venue_season_bonus = (p["season"].isin(v_prof["prefer_seasons"]).astype(float) * 0.35) if v_prof else 0.0
            venue_shoe_bonus = (
                p["articleType"].isin(v_prof["prefer_footwear"]).astype(float) * 2.0
                if v_prof and slot_name == "footwear"
                else 0.0
            )
            solid_bonus = (p["pattern"].isin(["solid", "textured"])).astype(float) * 0.7 if intent.formality_target >= 4 else 0.0
            print_penalty = (p["pattern"].isin(["printed", "checked"])).astype(float) * 1.4 if intent.formality_target >= 4 else 0.0
            tshirt_penalty = (p["articleType"] == "Tshirts").astype(float) * 2.5 if intent.occasion in ("date_night", "formal", "party") else 0.0
            jeans_penalty = (p["articleType"] == "Jeans").astype(float) * 1.6 if intent.venue in ("hotel", "rooftop", "office") else 0.0
            usage_bonus = p["usage"].isin(intent.allowed_usages).astype(float) * 0.8
            beach_type_bonus = 0.0
            if intent.venue == "beach":
                beach_type_bonus = pd.Series(
                    [self._beach_item_bonus(idx, slot_name, used_accessory_types) * 10.0 for idx in p.index],
                    index=p.index,
                )
            style_bonus = pd.Series(
                [self._style_item_score(idx, intent, slot_name) * 3.0 for idx in p.index],
                index=p.index,
            )
            style_type_bonus = 0.0
            if intent.style_vibe in STYLE_TYPE_AFFINITY:
                affinity = STYLE_TYPE_AFFINITY[intent.style_vibe].get(slot_name, {})
                style_type_bonus = p["articleType"].map(affinity).fillna(0.0) * 4.0
            rank_score = color_bonus + venue_color_bonus + venue_pat_bonus + venue_season_bonus + venue_shoe_bonus + solid_bonus + usage_bonus + beach_type_bonus + style_bonus + style_type_bonus - form_dist * 0.9 - print_penalty - tshirt_penalty - jeans_penalty
            return p.assign(_r=rank_score).sort_values("_r", ascending=False).head(80).index.tolist()

        requested_onepiece_types = requested_by_slot.get("onepiece", set())
        requested_anchor = requested_anchor_slot(query)
        anchor_slot = intent.build_around if intent.build_around != "auto" else requested_anchor
        explicit_onepiece = bool(re.search(
            r"\b(?:dress|sundress|jumpsuit|one[- ]piece|swimsuit|cover[- ]?up|saree|sari|co[- ]?ords?|matching set)\b",
            query.lower(),
        ))
        use_onepiece = (
            intent.gender == "Women"
            and (
                explicit_onepiece
                or bool(requested_onepiece_types)
                or intent.build_around == "onepiece"
                or (
                    intent.build_around == "auto"
                    and not requested_by_slot.get("top")
                    and not requested_by_slot.get("bottom")
                    and intent.occasion in ("date_night", "party", "ethnic")
                    and intent.venue != "restaurant"
                )
            )
            and (
                len(sub[sub["slot"] == "onepiece"]) >= 3
                or bool(requested_onepiece_types)
            )
        )

        outfits: List[MoodBoardOutfit] = []
        used_anchors = set()
        used_hero_colors = set()
        if intent.style_vibe == "streetwear":
            board_labels = ["Gen Z Streetwear", "Fresh Street Mix", "Relaxed Contrast", "Streetwear Edit", "Everyday Street Style"]
        elif intent.style_vibe == "minimal":
            board_labels = ["Minimalist Pick", "Clean Contrast", "Quiet-Luxury Mix", "Soft Neutral Edit", "Classic Minimal"]
        elif intent.style_vibe == "classy":
            board_labels = ["Stylist Pick", "Tailored Contrast", "Polished Mix", "Classic Edit", "Elevated Minimal"]
        else:
            board_labels = ["Stylist Pick", "Elevated Contrast", "Fresh Mix", "Smart Alternate", "Occasion Edit"]
        evening_hero_colors = {"Black", "Navy Blue", "Maroon", "Burgundy", "Teal", "Olive", "Purple"}

        for k in range(n_outfits):
            used_accessory_types: set = set()
            explicit_streetwear = (
                intent.style_vibe == "streetwear"
                and explicit_style_vibe(intent.raw_query) == "streetwear"
            )
            streetwear_accessory_min = None
            if explicit_streetwear:
                accessory_pool = self._apply_style_type_filter(
                    strict_df[strict_df["slot"] == "accessory"],
                    intent,
                    "accessory",
                )
                if not accessory_pool.empty:
                    streetwear_accessory_min = int(accessory_pool["price_inr"].min())
            if intent.venue == "beach":
                available_for_look = strict_df[~strict_df["id"].isin(used_anchors)]
                footwear_prices = available_for_look.loc[
                    (available_for_look["slot"] == "footwear")
                    & available_for_look["articleType"].isin({"Flats", "Sandals", "Flip Flops"}),
                    "price_inr",
                ]
                min_beach_footwear = int(footwear_prices.min()) if len(footwear_prices) else min_beach_footwear
            if use_onepiece and k < 2:
                if intent.venue == "beach":
                    slots_order = [("onepiece", 0.42), ("footwear", 0.24), ("accessory", 0.17), ("accessory", 0.17)]
                else:
                    slots_order = [("onepiece", 0.50), ("footwear", 0.30), ("accessory", 0.12), ("accessory", 0.08)]
            elif intent.venue == "beach":
                slots_order = [("top", 0.27), ("bottom", 0.25), ("footwear", 0.22), ("accessory", 0.13), ("accessory", 0.13)]
            else:
                slots_order = [("top", 0.30), ("bottom", 0.28), ("footwear", 0.24), ("accessory", 0.10), ("accessory", 0.08)]

            if requested_by_slot.get("outerwear") or intent.build_around == "outerwear":
                insert_at = 1 if slots_order and slots_order[0][0] in {"top", "onepiece"} else 0
                slots_order.insert(insert_at, ("outerwear", 0.18))
                accessory_slots = [i for i, (slot, _) in enumerate(slots_order) if slot == "accessory"]
                if len(accessory_slots) > 1:
                    slots_order.pop(accessory_slots[-1])

            if anchor_slot:
                anchor_at = next(
                    (i for i, (slot, _) in enumerate(slots_order) if slot == anchor_slot),
                    None,
                )
                if anchor_at is not None and anchor_at > 0:
                    slots_order = slots_order[anchor_at:] + slots_order[:anchor_at]

            picked: List[int] = []
            spent = 0
            remaining = intent.budget_inr

            def minimum_price(slot_name: str) -> Optional[int]:
                if owned_request_for_slot(slot_name) is not None:
                    return 0
                candidates = self._apply_style_type_filter(
                    strict_df[strict_df["slot"] == slot_name], intent, slot_name
                )
                wanted = requested_by_slot.get(slot_name)
                if wanted:
                    candidates = candidates[candidates["articleType"].isin(wanted)]
                slot_requests = [item for item in requested_items if item.slot == slot_name]
                required_colors = {item.color for item in slot_requests if item.color}
                if required_colors:
                    candidates = candidates[candidates["baseColour"].isin(required_colors)]
                lower_bounds = [item.min_price_inr for item in slot_requests if item.min_price_inr is not None]
                upper_bounds = [item.max_price_inr for item in slot_requests if item.max_price_inr is not None]
                if lower_bounds:
                    candidates = candidates[candidates["price_inr"] >= max(lower_bounds)]
                if upper_bounds:
                    candidates = candidates[candidates["price_inr"] <= min(upper_bounds)]
                if slot_name == "accessory" and not requested_specific_accessory_types(query):
                    candidates = candidates[candidates["articleType"].isin(
                        self._accessory_types_for_context(intent, is_night)
                    )]
                if candidates.empty:
                    return None
                return int(candidates["price_inr"].min())

            solemn_look = intent.venue in {
                "funeral", "funeral_christian", "temple", "gurdwara_mosque"
            }
            include_accessory_min = (
                minimum_price("accessory")
                if intent.accessory_mode == "include" and not solemn_look
                else None
            )
            minimum_core_total = sum(
                min_price
                for slot_name, _ in slots_order
                if slot_name != "accessory"
                if (min_price := minimum_price(slot_name)) is not None
            )
            if (
                include_accessory_min is not None
                and minimum_core_total + include_accessory_min > intent.budget_inr
            ):
                include_accessory_min = None

            for s_idx, (slot_name, share) in enumerate(slots_order):
                is_last = (s_idx == len(slots_order) - 1)
                cap = int(remaining if is_last else intent.budget_inr * share * 1.25)
                if (
                    is_last
                    and slot_name == "accessory"
                    and remaining < 299
                    and len(picked) >= 2
                    and not requested_specific_accessory_types(query)
                ):
                    continue
                reserve_for_streetwear_accessory = (
                    streetwear_accessory_min
                    if (
                        explicit_streetwear
                        and streetwear_accessory_min is not None
                        and slot_name != "accessory"
                        and any(next_slot == "accessory" for next_slot, _ in slots_order[s_idx + 1:])
                    )
                    else 0
                )
                reserve_for_future_core = sum(
                    min_price
                    for next_slot, _ in slots_order[s_idx + 1:]
                    if next_slot != "accessory"
                    if (min_price := minimum_price(next_slot)) is not None
                )
                reserve_for_accessory = (
                    include_accessory_min
                    if slot_name != "accessory"
                    and include_accessory_min is not None
                    and any(next_slot == "accessory" for next_slot, _ in slots_order[s_idx + 1:])
                    else 0
                )
                pool = slot_pool(
                    slot_name,
                    max(0, remaining - reserve_for_streetwear_accessory - reserve_for_future_core - reserve_for_accessory),
                    used_anchors,
                )
                if not pool:
                    continue
                if not is_last:
                    within_slot_cap = [
                        c for c in pool if candidate_cost(c, slot_name) <= cap
                    ]
                    if intent.venue == "beach":
                        # Protect the core beach outfit first. Accessories are
                        # optional and use only the budget left after footwear.
                        reserve = 0
                        if slot_name in {"top", "bottom"}:
                            reserve = min_beach_footwear
                        within_slot_cap = []
                        for candidate_idx in pool:
                            reserve_cap = max(0, remaining - reserve)
                            if candidate_cost(candidate_idx, slot_name) <= min(cap, reserve_cap):
                                within_slot_cap.append(candidate_idx)
                        if not within_slot_cap:
                            within_slot_cap = []
                            for candidate_idx in pool:
                                if candidate_cost(candidate_idx, slot_name) <= max(0, remaining - reserve):
                                    within_slot_cap.append(candidate_idx)
                        if within_slot_cap:
                            pool = within_slot_cap
                        else:
                            continue
                    elif within_slot_cap:
                        pool = within_slot_cap
                if not picked:
                    # Differentiate evening venues so hotel, restaurant, and club don't repeat the same black dress!
                    if intent.venue == "club" and intent.occasion in ("date_night", "party"):
                        club_colors = {"Purple", "Red", "Maroon", "Burgundy", "Magenta", "Silver", "Gold", "Orange"}
                        club_pool = [c for c in pool if self.color_arr[c] in club_colors and self.color_arr[c] not in used_hero_colors]
                        if not club_pool and slot_name == "onepiece":
                            # Expand slightly beyond party-only tags if only Black dresses exist in party usage
                            extra_club = strict_df[
                                (strict_df["slot"] == "onepiece")
                                & (strict_df["baseColour"].isin(club_colors))
                                & (strict_df["price_inr"] <= cap)
                                & (~strict_df["id"].isin(used_anchors))
                            ].sort_values("formality", ascending=False).head(20).index.tolist()
                            club_pool = [c for c in extra_club if self.color_arr[c] not in used_hero_colors]
                        if club_pool:
                            pool = club_pool
                    elif intent.venue == "restaurant" and intent.occasion in ("date_night", "smart_casual"):
                        rest_colors = {"Maroon", "Burgundy", "Teal", "Olive", "Navy Blue", "Beige", "Rose", "Rust"}
                        rest_pool = [c for c in pool if self.color_arr[c] in rest_colors and self.color_arr[c] not in used_hero_colors]
                        if rest_pool:
                            pool = rest_pool
                    elif intent.venue in ("hotel", "rooftop") and intent.occasion in ("date_night", "party"):
                        ev_pool = [c for c in pool if self.color_arr[c] in evening_hero_colors and self.color_arr[c] not in used_hero_colors]
                        if ev_pool:
                            pool = ev_pool
                    diff_col_pool = [c for c in pool if self.color_arr[c] not in used_hero_colors]
                    if diff_col_pool:
                        pool = diff_col_pool
                    choice = pool[0]
                    used_hero_colors.add(str(self.color_arr[choice]))
                else:
                    avg_scores = np.zeros(len(pool), dtype=np.float32)
                    for p_i in picked:
                        avg_scores += self.score_pair_batch(p_i, pool)
                    avg_scores /= len(picked)
                    affinity = STYLE_TYPE_AFFINITY.get(intent.style_vibe, {}).get(slot_name, {})
                    if affinity:
                        avg_scores += np.asarray([
                            affinity.get(str(self.cat_df.loc[c, "articleType"]), 0.0) * 4.0
                            for c in pool
                        ], dtype=np.float32)
                    if intent.venue == "beach":
                        pair_style_bonus = np.asarray([
                            np.mean([self._beach_pair_bonus(p_i, c, night=is_night) for p_i in picked])
                            for c in pool
                        ], dtype=np.float32)
                        item_style_bonus = np.asarray([
                            self._beach_item_bonus(c, slot_name, used_accessory_types)
                            for c in pool
                        ], dtype=np.float32)
                        beach_dark_colors = {"Black", "Charcoal", "Coffee Brown", "Maroon", "Burgundy"}
                        palette_item_bonus = np.asarray([
                            -0.22
                            if str(self.color_arr[c]) in beach_dark_colors
                            and self.slot_arr[c] in {"top", "bottom", "onepiece"}
                            and intent.preferred_color != str(self.color_arr[c])
                            else 0.0
                            for c in pool
                        ], dtype=np.float32)
                        picked_families = {
                            self._beach_color_group(str(self.color_arr[p_i]))
                            for p_i in picked
                        }
                        palette_penalty = np.asarray([
                            (
                                -0.35
                                if self._beach_color_group(str(self.color_arr[c])) not in picked_families and len(picked_families) >= 3
                                else -0.10
                                if self._beach_color_group(str(self.color_arr[c])) not in picked_families and len(picked_families) == 2
                                else 0.04
                                if self._beach_color_group(str(self.color_arr[c])) in picked_families
                                else 0.0
                            )
                            for c in pool
                        ], dtype=np.float32)
                        avg_scores += pair_style_bonus + item_style_bonus + palette_item_bonus + palette_penalty
                    if slot_name == "accessory" and not requested_by_slot.get("accessory"):
                        # Leave a slot empty when its best item has weak
                        # compatibility; accessories are optional, not filler.
                        if (
                            intent.accessory_mode != "include"
                            and float(np.max(avg_scores)) < 0.48
                        ):
                            continue
                    used_plats = {self.cat_df.loc[x, "platform"] for x in picked}
                    plat_bonus = np.array([0.035 if self.cat_df.loc[c, "platform"] not in used_plats else 0.0 for c in pool], dtype=np.float32)
                    choice = pool[int(np.argmax(avg_scores + plat_bonus))]
                picked.append(choice)
                if slot_name == "accessory":
                    used_accessory_types.add(str(self.cat_df.loc[choice, "articleType"]))
                used_anchors.add(int(self.cat_df.loc[choice, "id"]))
                spent += candidate_cost(choice, slot_name)
                remaining = intent.budget_inr - spent

            # A single item is not a coordinated outfit. Omit this board when
            # the requested budget cannot cover at least two pieces.
            if any(
                not any(
                    self.slot_arr[index] == requested_slot
                    and str(self.cat_df.loc[index, "articleType"]) in requested_types
                    for index in picked
                )
                for requested_slot, requested_types in requested_by_slot.items()
                if requested_slot != "accessory"
            ):
                continue
            required_slots = {slot for slot, _ in slots_order if slot != "accessory"}
            if not required_slots.issubset({str(self.slot_arr[index]) for index in picked}):
                continue
            if anchor_slot and anchor_slot not in {str(self.slot_arr[index]) for index in picked}:
                continue
            specific_accessories = requested_specific_accessory_types(query)
            if not solemn_look and specific_accessories and not specific_accessories.issubset(
                {str(self.cat_df.loc[index, "articleType"]) for index in picked}
            ):
                continue
            if len(picked) < 2:
                continue
            requested_indices = [
                index for request_item in requested_items if not request_item.is_owned for index in picked
                if str(self.slot_arr[index]) == request_item.slot
                and (not request_item.article_types or str(self.cat_df.loc[index, "articleType"]) in request_item.article_types)
                and (not request_item.color or str(self.color_arr[index]) == request_item.color)
            ]
            slot_order = {"top": 0, "bottom": 1, "footwear": 2, "accessory": 3, "outerwear": 4, "onepiece": 5}
            anchor_indices = [index for index in picked if anchor_slot and str(self.slot_arr[index]) == anchor_slot]
            ordered_picked = list(dict.fromkeys(
                requested_indices + anchor_indices
                + sorted(picked, key=lambda index: slot_order.get(str(self.slot_arr[index]), 9))
            ))
            cards = [
                self._row_to_card(
                    index, base_url,
                    is_requested=index in requested_indices,
                    is_owned=bool(owned_match(index, str(self.slot_arr[index]))),
                    owned_label=(owned_match(index, str(self.slot_arr[index])).label if owned_match(index, str(self.slot_arr[index])) else None),
                )
                for index in ordered_picked
            ]
            plats = sorted(list({c.platform for c in cards}))
            lead_type = str(self.cat_df.loc[ordered_picked[0], "articleType"]).lower()
            outfits.append(MoodBoardOutfit(
                outfit_no=len(outfits) + 1,
                title=f"{lead_type.title()} • {board_labels[k % len(board_labels)]}",
                match_score=round(self.score_outfit(picked, intent) * 100, 1),
                total_inr=spent,
                within_budget=spent <= intent.budget_inr,
                platforms_used=plats,
                items=cards,
                styling_tip=self._styling_tip(intent, ordered_picked),
            ))
        outfits.sort(key=lambda o: o.match_score, reverse=True)
        for rank, outfit in enumerate(outfits, start=1):
            outfit.outfit_no = rank
        return intent, outfits

    def _rule_pool(
        self, frame: pd.DataFrame, rule: dict, slot: str, types: set[str]
    ) -> pd.DataFrame:
        if slot == "footwear":
            colors = rule.get("footwear_colors")
        elif slot == "bottom" and rule.get("support_colors"):
            colors = rule["support_colors"]
        else:
            colors = rule.get("colors")

        pool = frame[
            (frame["slot"] == slot)
            & frame["articleType"].isin(types)
        ]
        if colors:
            pool = pool[pool["baseColour"].isin(colors)]
        if "patterns" in rule and slot != "footwear":
            pool = pool[pool["pattern"].isin(rule["patterns"])]
        # Prefer formal-tagged shirts/trousers on western formal rules (court, convocation, Christian funeral)
        if rule.get("western") and rule.get("occasion") == "formal" and slot in {"top", "bottom"}:
            formal_tagged = pool[pool["usage"].isin({"formal", "smart_casual"})]
            if len(formal_tagged) >= 3:
                pool = formal_tagged
        return self._adult_catalogue_rows(pool)

    def _rule_outfits(
        self,
        intent: ParsedIntent,
        rule: dict,
        frame: pd.DataFrame,
        banned_colors: set[str],
        base_url: str,
        n_outfits: int,
    ) -> List[MoodBoardOutfit]:
        frame = frame[~frame["baseColour"].isin(banned_colors)]
        if intent.excluded_article_types:
            frame = frame[~frame["articleType"].isin(set(intent.excluded_article_types))]
        options = occ_rules.templates(rule, intent.gender)
        requested_by_slot = requested_types_by_slot(intent.raw_query)
        for item in intent.requested_items:
            if item.article_types:
                requested_by_slot.setdefault(item.slot, set()).update(item.article_types)
        requested_anchor = requested_anchor_slot(intent.raw_query)
        anchor_slot = intent.build_around if intent.build_around != "auto" else requested_anchor
        requested_onepiece = requested_by_slot.get("onepiece")
        has_requested_onepiece = any(
            slot == "onepiece"
            and (not requested_onepiece or bool(types & requested_onepiece))
            for template in options
            for slot, types in template
        )
        if (requested_onepiece or anchor_slot == "onepiece") and not has_requested_onepiece:
            # Occasion templates usually favour separates, but an explicit
            # request such as “a dress for Holi” must make the requested
            # one-piece the outfit anchor instead of silently returning a top.
            footwear_types = set(rule.get("footwear_types", ["Flats", "Sandals"]))
            onepiece_types = requested_onepiece or set(
                frame.loc[frame["slot"] == "onepiece", "articleType"].dropna().astype(str)
            )
            options = [[("onepiece", onepiece_types), ("footwear", footwear_types)]]
        if requested_by_slot:
            updated_options = []
            for template in options:
                rewritten = []
                compatible = True
                for slot, types in template:
                    requested = requested_by_slot.get(slot)
                    allowed_types = types & requested if requested else types
                    if not allowed_types:
                        compatible = False
                        break
                    rewritten.append((slot, allowed_types))
                if any(
                    requested_slot != "accessory"
                    and requested_slot not in {slot for slot, _ in template}
                    for requested_slot in requested_by_slot
                ):
                    compatible = False
                if compatible:
                    updated_options.append(rewritten)
            if updated_options:
                options = updated_options
            elif any(slot != "accessory" for slot in requested_by_slot):
                return []
        if anchor_slot and anchor_slot != "accessory":
            if not any(any(slot == anchor_slot for slot, _ in template) for template in options):
                return []
            options = [
                sorted(template, key=lambda pair: pair[0] != anchor_slot)
                for template in options
            ]
        outfits: List[MoodBoardOutfit] = []
        used: set[int] = set()
        used_hero_colors: set[str] = set()

        def owner_for_slot(slot_name: str) -> Optional[RequestedItem]:
            return next((item for item in intent.requested_items if item.slot == slot_name and item.is_owned), None)

        def owned_item(index: int, slot_name: str) -> Optional[RequestedItem]:
            row = self.cat_df.loc[index]
            return next((
                item for item in intent.requested_items
                if item.is_owned and item.slot == slot_name and _request_matches_catalogue_item(item, row)
            ), None)

        def item_cost(index: int, slot_name: str) -> int:
            return 0 if owned_item(index, slot_name) else int(self.cat_df.loc[index, "price_inr"])

        for attempt in range(n_outfits * len(options)):
            template = options[attempt % len(options)]
            picked: List[int] = []
            remaining = intent.budget_inr
            solemn = rule.get("venue") in {
                "funeral", "funeral_christian", "temple", "gurdwara_mosque"
            } or rule.get("solemn", False)
            accessory_types_requested = requested_specific_accessory_types(intent.raw_query)
            accessory_types_requested.update(requested_by_slot.get("accessory", set()))
            accessory_frame = self._filter_by_occasion_rules(
                frame, intent.occasion, str(rule.get("venue", intent.venue))
            )
            accessory_frame = accessory_frame[
                (accessory_frame["slot"] == "accessory")
                & (~accessory_frame["baseColour"].isin(banned_colors))
            ]
            if not accessory_types_requested:
                accessory_frame = accessory_frame[
                    accessory_frame["articleType"].isin(
                        self._accessory_types_for_context(intent, False)
                    )
                ]
            accessory_frame = self._apply_style_type_filter(accessory_frame, intent, "accessory")
            include_accessory_min = (
                int(accessory_frame["price_inr"].min())
                if intent.accessory_mode == "include" and not solemn and not accessory_frame.empty
                else None
            )
            min_template_total = sum(
                (0 if owner_for_slot(slot_name) else int(pool["price_inr"].min()))
                for slot_name, slot_types in template
                if len(pool := self._apply_style_type_filter(
                    self._rule_pool(frame, rule, slot_name, slot_types), intent, slot_name
                ))
            )
            if (
                include_accessory_min is not None
                and min_template_total + include_accessory_min > intent.budget_inr
            ):
                include_accessory_min = None

            for position, (slot, types) in enumerate(template):
                pool = self._rule_pool(frame, rule, slot, types)
                pool = self._apply_style_type_filter(pool, intent, slot)
                slot_requests = [item for item in intent.requested_items if item.slot == slot]
                if slot_requests:
                    requested_types = {article for item in slot_requests for article in item.article_types}
                    if requested_types:
                        pool = pool[pool["articleType"].isin(requested_types)]
                    required_colors = {item.color for item in slot_requests if item.color}
                    if required_colors:
                        pool = pool[pool["baseColour"].isin(required_colors)]
                    lower_bounds = [
                        item.min_price_inr for item in slot_requests
                        if item.min_price_inr is not None and not item.is_owned
                    ]
                    upper_bounds = [
                        item.max_price_inr for item in slot_requests
                        if item.max_price_inr is not None and not item.is_owned
                    ]
                    if lower_bounds:
                        pool = pool[pool["price_inr"] >= max(lower_bounds)]
                    if upper_bounds:
                        pool = pool[pool["price_inr"] <= min(upper_bounds)]
                requested_shirt = any(
                    item.slot == "top" and set(item.article_types) & {"Shirts", "Tshirts"}
                    for item in intent.requested_items
                )
                if slot == "footwear" and intent.venue not in {"home", "beach"} and (requested_shirt or any(
                    str(self.cat_df.loc[index, "articleType"]) in {"Shirts", "Tshirts"}
                    for index in picked
                )):
                    pool = pool[~pool["productDisplayName"].fillna("").str.contains(r"\b(?:clogs?|slides?)\b", case=False, regex=True)]
                reserve = sum(
                    int(next_pool["price_inr"].min())
                    for next_slot, next_types in template[position + 1:]
                    if len(next_pool := self._rule_pool(
                        frame, rule, next_slot, next_types
                    ))
                )
                if (
                    include_accessory_min is not None
                    and not any(next_slot == "accessory" for next_slot, _ in template[position + 1:])
                ):
                    reserve += include_accessory_min
                pool = pool[(pool["price_inr"] <= remaining - reserve) | pool.index.to_series().map(
                    lambda index: owner_for_slot(slot) is not None and owned_item(int(index), slot) is not None
                ).to_numpy()]
                fresh = pool[~pool.index.isin(used)]
                if len(fresh):
                    pool = fresh
                if pool.empty:
                    break

                current_pool = pool[pool.get("catalogue_source", pd.Series("legacy", index=pool.index)).eq("current")]
                if not current_pool.empty:
                    pool = current_pool
                else:
                    pool = pool[pool.get("catalogue_source", pd.Series("legacy", index=pool.index)).eq("legacy")]
                if pool.empty:
                    break

                indices = pool.index.tolist()
                scores = np.asarray([
                    self._style_item_score(index, intent, slot)
                    for index in indices
                ], dtype=np.float32)
                for selected in picked:
                    scores += self.score_pair_batch(selected, indices)
                preferred_color = intent.preferred_color
                if preferred_color and preferred_color in rule.get("colors", []):
                    scores += (
                        pool["baseColour"].to_numpy() == preferred_color
                    ) * 2.0
                if position == 0:
                    # Keep hero colors diverse across boards and break ties by
                    # prompt/budget/product ID instead of CSV row position.
                    scores += np.asarray([
                        -0.20 if str(self.color_arr[index]) in used_hero_colors else 0.0
                        for index in indices
                    ], dtype=np.float32)
                slot_budget = max(1, remaining - reserve)
                target_item_price = slot_budget / max(1, len(template) - position)
                scores += np.asarray([
                    -0.055 * min(
                        abs(math.log((int(self.cat_df.loc[index, "price_inr"]) + 1) / (target_item_price + 1))),
                        2.5,
                    )
                    for index in indices
                ], dtype=np.float32)
                scores += np.asarray([
                    int.from_bytes(
                        hashlib.blake2b(
                            f"{intent.raw_query}|{intent.budget_inr}|{attempt}|{int(self.cat_df.loc[index, 'id'])}".encode(),
                            digest_size=4,
                        ).digest(),
                        "big",
                    ) / 2**32 * 1e-5
                    for index in indices
                ], dtype=np.float32)
                choice = indices[int(np.argmax(scores))]
                picked.append(choice)
                remaining -= item_cost(choice, slot)
                if position == 0:
                    used_hero_colors.add(str(self.color_arr[choice]))

            if len(picked) != len(template):
                continue

            # Add up to two compatible extras when the prompt or occasion
            # supports them. Funeral looks stay accessory-free.
            if not solemn:
                if rule.get("colors"):
                    accessory_frame = accessory_frame[
                        accessory_frame["baseColour"].isin(rule["colors"])
                    ]
                if rule.get("patterns"):
                    accessory_frame = accessory_frame[
                        accessory_frame["pattern"].isin(rule["patterns"])
                    ]
                used_types = {
                    str(self.cat_df.loc[index, "articleType"])
                    for index in picked
                    if self.slot_arr[index] == "accessory"
                }
                for accessory_number in range(2):
                    remaining_types = accessory_types_requested - used_types
                    pool = accessory_frame[
                        (accessory_frame["price_inr"] <= remaining)
                        & (~accessory_frame["articleType"].isin(used_types))
                    ]
                    if remaining_types:
                        pool = pool[pool["articleType"].isin(remaining_types)]
                    elif accessory_types_requested:
                        break
                    elif not accessory_types_requested:
                        pool = pool[pool["articleType"].isin(
                            self._accessory_types_for_context(intent, False)
                        )]
                    pool = self._apply_style_type_filter(pool, intent, "accessory")
                    if not explicitly_requests_special_accessory(intent.raw_query):
                        pool = pool[~pool["productDisplayName"].fillna("").str.contains(r"\b(?:mangalsutra|anklet)\b", case=False, regex=True)]
                    if pool.empty:
                        break
                    indices = pool.index.tolist()
                    pair_scores = np.zeros(len(indices), dtype=np.float32)
                    for selected in picked:
                        pair_scores += self.score_pair_batch(selected, indices)
                    pair_scores /= max(1, len(picked))
                    style_scores = np.asarray([
                        self._style_item_score(index, intent, "accessory")
                        for index in indices
                    ], dtype=np.float32)
                    combined = pair_scores + style_scores
                    if (
                        not accessory_types_requested
                        and intent.accessory_mode != "include"
                        and float(np.max(combined)) < 0.48
                    ):
                        break
                    choice = indices[int(np.argmax(combined))]
                    picked.append(choice)
                    remaining -= int(self.cat_df.loc[choice, "price_inr"])
                    used_types.add(str(self.cat_df.loc[choice, "articleType"]))

            if not solemn and accessory_types_requested and not accessory_types_requested.issubset(
                {str(self.cat_df.loc[index, "articleType"]) for index in picked}
            ):
                continue

            if anchor_slot:
                picked.sort(key=lambda index: str(self.slot_arr[index]) != anchor_slot)

            used.update(picked)
            requested_indices = [
                index for request_item in intent.requested_items if not request_item.is_owned for index in picked
                if str(self.slot_arr[index]) == request_item.slot
                and (not request_item.article_types or str(self.cat_df.loc[index, "articleType"]) in request_item.article_types)
                and (not request_item.color or str(self.color_arr[index]) == request_item.color)
            ]
            slot_order = {"top": 0, "bottom": 1, "footwear": 2, "accessory": 3, "outerwear": 4, "onepiece": 5}
            anchor_indices = [index for index in picked if anchor_slot and str(self.slot_arr[index]) == anchor_slot]
            ordered_picked = list(dict.fromkeys(
                requested_indices + anchor_indices
                + sorted(picked, key=lambda index: slot_order.get(str(self.slot_arr[index]), 9))
            ))
            cards = [
                self._row_to_card(
                    index, base_url,
                    is_requested=index in requested_indices,
                    is_owned=bool(owned_item(index, str(self.slot_arr[index]))),
                    owned_label=(owned_item(index, str(self.slot_arr[index])).label if owned_item(index, str(self.slot_arr[index])) else None),
                )
                for index in ordered_picked
            ]
            total = sum(card.price_inr for card in cards)
            lead_type = str(self.cat_df.loc[ordered_picked[0], "articleType"]).lower()
            outfits.append(MoodBoardOutfit(
                outfit_no=len(outfits) + 1,
                title=f"{lead_type.title()} • Occasion rule pick",
                match_score=round(self.score_outfit(ordered_picked, intent) * 100, 1),
                total_inr=total,
                within_budget=total <= intent.budget_inr,
                platforms_used=sorted({card.platform for card in cards}),
                items=cards,
                styling_tip=self._styling_tip(intent, ordered_picked),
            ))
            if len(outfits) == n_outfits:
                break

        # Present highest-scoring look first as Look #1
        outfits.sort(key=lambda o: o.match_score, reverse=True)
        for rank, outfit in enumerate(outfits, start=1):
            outfit.outfit_no = rank
        return outfits

    def _explain_swap(self, cand_idx: int, locked_indices: List[int]) -> str:
        c_col = self.color_arr[cand_idx]
        c_pat = self.pattern_arr[cand_idx]
        parts = []
        if c_col in NEUTRAL_COLORS:
            parts.append(f"Versatile {c_col.lower()} tone")
        else:
            best_h = max(self._color_harmony(cand_idx, l)[0] for l in locked_indices)
            if best_h >= 0.8:
                parts.append(f"Harmonizes in {c_col.lower()}")
        if c_pat == "solid":
            parts.append("clean solid finish")
        # Mention leather match if applicable
        for l in locked_indices:
            if {self.slot_arr[cand_idx], self.slot_arr[l]} == {"footwear", "accessory"}:
                if (c_col in BROWN_FAMILY and self.color_arr[l] in BROWN_FAMILY) or (c_col in BLACK_FAMILY and self.color_arr[l] in BLACK_FAMILY):
                    parts.append("matches leather tone")
                    break
        if not parts:
            parts.append("balanced style & formality")
        return " • ".join(parts[:2])

    def swap_item(
        self,
        gender: str,
        occasion: str,
        venue: str,
        allowed_usages: List[str],
        formality_target: int,
        budget_inr: int,
        outfit_item_ids: List[int],
        slot_to_swap: str,
        exclude_ids: List[int],
        top_k: int,
        base_url: str,
        item_id_to_swap: Optional[int] = None,
        excluded_colors: Optional[List[str]] = None,
        style_vibe: Optional[str] = None,
        requested_items: Optional[List[RequestedItem]] = None,
        excluded_article_types: Optional[List[str]] = None,
    ) -> Tuple[List[int], int, List[SwapCandidate]]:
        locked_indices: List[int] = []
        current_slot_ids: List[int] = []
        banned_colors = {c.strip() for c in (excluded_colors or []) if c and c.strip()}
        requested_items = requested_items or []
        excluded_types = set(excluded_article_types or [])

        for pid in outfit_item_ids:
            idx = self.id_to_idx.get(int(pid))
            if idx is None:
                continue
            if (
                self.slot_arr[idx] == slot_to_swap
                and (item_id_to_swap is None or int(pid) == int(item_id_to_swap))
            ):
                current_slot_ids.append(int(pid))
            else:
                locked_indices.append(idx)

        locked_cost = sum(
            0 if any(
                item.is_owned and item.slot == str(self.slot_arr[i])
                and _request_matches_catalogue_item(item, self.cat_df.loc[i])
                for item in requested_items
            ) else int(self.cat_df.loc[i, "price_inr"])
            for i in locked_indices
        )
        rem_budget = max(0, budget_inr - locked_cost)
        banned = set(current_slot_ids) | set(exclude_ids)

        if not current_slot_ids or not locked_indices or rem_budget <= 0:
            return [int(self.cat_df.loc[i, "id"]) for i in locked_indices], rem_budget, []

        requested_types_by_slot: Dict[str, set[str]] = {}
        for item in requested_items:
            requested_types_by_slot.setdefault(item.slot, set()).update(item.article_types)
        gender_catalogue = self._gender_full_frame(gender, requested_types_by_slot)
        gender_catalogue = self._apply_gender_type_rules(
            gender_catalogue, gender, requested_types_by_slot
        )
        active_gender = gender_catalogue[gender_catalogue["catalogue_source"].eq("current")]
        older_gender = gender_catalogue[gender_catalogue["catalogue_source"].eq("legacy")]

        def candidates_in(source_frame: pd.DataFrame) -> pd.DataFrame:
            strict_gender = self._filter_by_occasion_rules(source_frame, occasion, venue)
            if excluded_types:
                strict_gender = strict_gender[~strict_gender["articleType"].isin(excluded_types)]
            if banned_colors:
                strict_gender = strict_gender[~strict_gender["baseColour"].isin(banned_colors)]
            slot_requests = [item for item in requested_items if item.slot == slot_to_swap]
            base_candidates = strict_gender[
                (strict_gender["slot"] == slot_to_swap)
                & (strict_gender["price_inr"] <= rem_budget)
                & (~strict_gender["id"].isin(banned))
            ]
            usage_candidates = base_candidates[base_candidates["usage"].isin(allowed_usages)]
            candidates = usage_candidates if len(usage_candidates) >= top_k else base_candidates
            if slot_requests:
                requested_types = {article for item in slot_requests for article in item.article_types}
                if requested_types:
                    candidates = candidates[candidates["articleType"].isin(requested_types)]
                required_colors = {item.color for item in slot_requests if item.color}
                if required_colors:
                    candidates = candidates[candidates["baseColour"].isin(required_colors)]
                lower_bounds = [item.min_price_inr for item in slot_requests if item.min_price_inr is not None]
                upper_bounds = [item.max_price_inr for item in slot_requests if item.max_price_inr is not None]
                if lower_bounds:
                    candidates = candidates[candidates["price_inr"] >= max(lower_bounds)]
                if upper_bounds:
                    candidates = candidates[candidates["price_inr"] <= min(upper_bounds)]
                # A broad usage pool can be large while the exact requested
                # product exists only under a different usage tag. Keep the
                # item's explicit type/colour hard and use that real match.
                if candidates.empty:
                    candidates = base_candidates
                    if requested_types:
                        candidates = candidates[candidates["articleType"].isin(requested_types)]
                    if required_colors:
                        candidates = candidates[candidates["baseColour"].isin(required_colors)]
            if slot_to_swap == "footwear" and venue not in {"home", "beach"} and any(
                self.cat_df.loc[idx, "articleType"] in {"Shirts", "Tshirts"}
                for idx in locked_indices
            ):
                candidates = candidates[~candidates["productDisplayName"].fillna("").str.contains(r"\b(?:clogs?|slides?)\b", case=False, regex=True)]
            if slot_to_swap == "accessory" and not any(
                item.slot == "accessory" and item.label.lower() in {"mangalsutra", "anklet"}
                and explicitly_requests_special_accessory(item.label)
                for item in requested_items
            ):
                candidates = candidates[~candidates["productDisplayName"].fillna("").str.contains(r"\b(?:mangalsutra|anklet)\b", case=False, regex=True)]
            if venue == "beach" and slot_to_swap == "accessory":
                locked_accessory_types = {
                    str(self.cat_df.loc[idx, "articleType"])
                    for idx in locked_indices
                    if self.slot_arr[idx] == "accessory"
                }
                alternate_type = candidates[~candidates["articleType"].isin(locked_accessory_types)]
                if len(alternate_type):
                    candidates = alternate_type

            rule = occ_rules.RULES.get(venue)
            if rule:
                rule_types: set[str] = set()
                for template in occ_rules.templates(rule, gender):
                    for rule_slot, types in template:
                        if rule_slot == slot_to_swap:
                            rule_types.update(types)
                rule_frame = source_frame
                if banned_colors:
                    rule_frame = rule_frame[~rule_frame["baseColour"].isin(banned_colors)]
                if excluded_types:
                    rule_frame = rule_frame[~rule_frame["articleType"].isin(excluded_types)]
                candidates = self._rule_pool(rule_frame, rule, slot_to_swap, rule_types)
                candidates = candidates[
                    (candidates["price_inr"] <= rem_budget)
                    & (~candidates["id"].isin(banned))
                ]

            # Occasion rule pools replace the general pool, so reapply exact
            # requested type/colour and footwear/accessory safety constraints.
            slot_requests = [item for item in requested_items if item.slot == slot_to_swap]
            if slot_requests:
                requested_types = {article for item in slot_requests for article in item.article_types}
                if requested_types:
                    candidates = candidates[candidates["articleType"].isin(requested_types)]
                required_colors = {item.color for item in slot_requests if item.color}
                if required_colors:
                    candidates = candidates[candidates["baseColour"].isin(required_colors)]
                lower_bounds = [item.min_price_inr for item in slot_requests if item.min_price_inr is not None]
                upper_bounds = [item.max_price_inr for item in slot_requests if item.max_price_inr is not None]
                if lower_bounds:
                    candidates = candidates[candidates["price_inr"] >= max(lower_bounds)]
                if upper_bounds:
                    candidates = candidates[candidates["price_inr"] <= min(upper_bounds)]
            if slot_to_swap == "footwear" and venue not in {"home", "beach"} and any(
                self.cat_df.loc[idx, "articleType"] in {"Shirts", "Tshirts"}
                for idx in locked_indices
            ):
                candidates = candidates[~candidates["productDisplayName"].fillna("").str.contains(r"\b(?:clogs?|slides?)\b", case=False, regex=True)]
            if slot_to_swap == "accessory" and not explicitly_requests_special_accessory(" ".join(item.label for item in requested_items)):
                candidates = candidates[~candidates["productDisplayName"].fillna("").str.contains(r"\b(?:mangalsutra|anklet)\b", case=False, regex=True)]

            if style_vibe == "streetwear":
                style_types = self._streetwear_types_for_slot(slot_to_swap)
                if style_types:
                    styled_candidates = candidates[candidates["articleType"].isin(style_types)]
                    if not styled_candidates.empty:
                        candidates = styled_candidates
            return candidates

        cands_df = candidates_in(active_gender)
        if cands_df.empty:
            cands_df = candidates_in(older_gender)

        pool = cands_df.copy()
        pool["_fd"] = (pool["formality"] - formality_target).abs()
        pool_indices = pool.sort_values("_fd").head(140).index.tolist()

        if not pool_indices:
            return [int(self.cat_df.loc[i, "id"]) for i in locked_indices], rem_budget, []

        avg_pair = np.zeros(len(pool_indices), dtype=np.float32)
        for l_idx in locked_indices:
            avg_pair += self.score_pair_batch(l_idx, pool_indices)
        avg_pair /= len(locked_indices)
        if venue == "beach":
            locked_colors = {str(self.color_arr[l_idx]) for l_idx in locked_indices}
            avg_pair += np.asarray([
                self._beach_item_bonus(cand_idx, slot_to_swap)
                + float(np.mean([self._beach_pair_bonus(l_idx, cand_idx) for l_idx in locked_indices]))
                + (-0.09 if str(self.color_arr[cand_idx]) not in locked_colors and len(locked_colors) >= 3 else 0.0)
                for cand_idx in pool_indices
            ], dtype=np.float32)
        # Venue priors are additive; keep the public pair score in its schema's
        # documented 0–100 range even when several bonuses stack.
        avg_pair = np.clip(avg_pair, 0.05, 0.99)
        if style_vibe:
            avg_pair += np.asarray([
                0.10 * self._style_vibe_item_score(
                    cand_idx, style_vibe, slot_to_swap
                )
                for cand_idx in pool_indices
            ], dtype=np.float32)
            avg_pair = np.clip(avg_pair, 0.05, 0.99)

        ranked_order = np.argsort(-avg_pair)[:top_k]
        candidates: List[SwapCandidate] = []
        for o in ranked_order:
            cand_idx = pool_indices[int(o)]
            new_total = locked_cost + int(self.cat_df.loc[cand_idx, "price_inr"])
            new_score = self.score_outfit(
                locked_indices + [cand_idx], style_vibe=style_vibe
            )
            candidates.append(SwapCandidate(
                item=self._row_to_card(cand_idx, base_url),
                new_match_score=round(new_score * 100, 1),
                pair_score=round(float(avg_pair[int(o)]) * 100, 1),
                new_total_inr=new_total,
                within_budget=new_total <= budget_inr,
                reason=self._explain_swap(cand_idx, locked_indices),
            ))

        return [int(self.cat_df.loc[i, "id"]) for i in locked_indices], rem_budget, candidates
