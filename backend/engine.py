import colorsys
import json
import math
import os
import re
import urllib.parse
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn

import occasion_rules as occ_rules
from schemas import MoodBoardOutfit, ParsedIntent, ProductCard, SwapCandidate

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
            self.embs = np.load(emb_npy).astype(np.float32)
            # Ensure buy_url / is_neutral exist cleanly
            if "is_neutral" not in self.cat_df.columns:
                self.cat_df["is_neutral"] = self.cat_df["baseColour"].isin(NEUTRAL_COLORS).astype(int)
            if "buy_url" not in self.cat_df.columns:
                self.cat_df["buy_url"] = [
                    make_platform_url(p, t)
                    for p, t in zip(self.cat_df["platform"], self.cat_df["productDisplayName"])
                ]
            self.using_trained_models = True
        else:
            self.cat_df, self.embs = _build_demo_fallback_catalogue()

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

    def score_outfit(self, item_indices: List[int]) -> float:
        scores: List[float] = []
        for a in range(len(item_indices)):
            for b in range(a + 1, len(item_indices)):
                scores.append(float(self.score_pair_batch(item_indices[a], [item_indices[b]])[0]))
        return float(np.mean(scores)) if scores else 0.5

    def parse_intent(
        self,
        query: str,
        gender_override: Optional[str] = None,
        budget_override: Optional[int] = None,
        color_override: Optional[str] = None,
    ) -> ParsedIntent:
        t = query.lower()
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

        rule_id = occ_rules.detect(query)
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

        return ParsedIntent(
            raw_query=query,
            gender=gender,
            occasion=occ,
            venue=venue,
            style_vibe=style,
            formality_target=formality_target,
            allowed_usages=allowed_usages,
            preferred_color=color_override or extract_color(query),
            excluded_colors=sorted(occ_rules.excluded_colors(query, COLOR_KEYWORDS)),
            budget_inr=int(budget_override or extract_budget_inr(query)),
        )

    def _row_to_card(self, idx: int, base_url: str) -> ProductCard:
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
        return ProductCard(
            id=pid,
            name=str(r["productDisplayName"]),
            slot=slot_name,
            article_type=article,
            gender=str(r["gender"]),
            base_color=color_name,
            color_hex=hex_col,
            pattern=str(r["pattern"]),
            usage=str(r["usage"]),
            formality=int(r["formality"]),
            season=str(r["season"]),
            platform=str(r["platform"]),
            price_inr=int(r["price_inr"]),
            buy_url=str(r["buy_url"]),
            image_url=image_url,
            item_only_note=item_note,
        )

    def _filter_by_occasion_rules(self, frame: pd.DataFrame, occasion: str, venue: str) -> pd.DataFrame:
        """Hard AI stylist guardrails using full Venue × Occasion × Dress-Code matrix!"""
        df = frame.copy()
        # The source catalogue includes a small number of children's products
        # under adult and Unisex labels. Never recommend those to this app.
        youth_name = r"(?i)\b(?:kids?|boys?|girls?|infants?|toddlers?|children|youth)\b"
        df = df[~df["productDisplayName"].fillna("").str.contains(youth_name, regex=True)]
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
                # Keep the beach accessory pin focused on sun gear. The source
                # catalogue contains many handbags and watches, but almost no
                # beach tote metadata to distinguish a useful bag.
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
            if v_prof["avoid_seasons"]:
                seasonal = cand[~cand["season"].isin(v_prof["avoid_seasons"])]
                if len(seasonal) >= 12:
                    cand = seasonal
            # Keep only venue-appropriate footwear. If no suitable shoes exist,
            # return no footwear candidate instead of violating the dress code.
            if v_prof["prefer_footwear"]:
                fw_ok = cand[(cand["slot"] != "footwear") | (cand["articleType"].isin(v_prof["prefer_footwear"]))]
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

    def _beach_pair_bonus(self, left_idx: int, right_idx: int) -> float:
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
    ) -> Tuple[ParsedIntent, List[MoodBoardOutfit]]:
        intent = self.parse_intent(query, gender_override, budget_override, color_override)
        query_has_occasion = (
            occ_rules.detect(query) is not None
            or bool(occ_rules.KNOWN.search(query))
            or any(
                occ_rules.has_word(query, word) for word in VENUE_HINTS
            )
        )
        if not query_has_occasion:
            return intent, []

        gender_df = self.cat_df[self.cat_df["gender"].isin([intent.gender, "Unisex"])].copy()
        # Clean mislabeled Kaggle Unisex rows (e.g., 1 Heel tagged Unisex!)
        if intent.gender == "Men":
            mens_exclude = {"Heels", "Sarees", "Skirts", "Dresses", "Lehenga Choli", "Clutches", "Kurtis", "Leggings", "Palazzos", "Camisoles", "Jeggings", "Bangle", "Earrings", "Jewellery Set"}
            gender_df = gender_df[~gender_df["articleType"].isin(mens_exclude)]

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
            return intent, self._rule_outfits(
                intent,
                rule,
                gender_df,
                occ_rules.excluded_colors(query, COLOR_KEYWORDS),
                base_url,
                n_outfits,
            )

        strict_df = self._filter_by_occasion_rules(gender_df, intent.occasion, intent.venue)
        banned_colors = occ_rules.excluded_colors(query, COLOR_KEYWORDS)
        strict_df = strict_df[~strict_df["baseColour"].isin(banned_colors)]
        sub = strict_df[strict_df["usage"].isin(intent.allowed_usages)].copy()
        beach_sun_accessories = intent.venue == "beach" and intent.occasion != "ethnic"
        # Keep strict occasion rules even when relaxing usage tag!
        if len(sub) < 18:
            sub = strict_df.copy()
        explicitly_wants_shorts = bool(re.search(r"\bshorts?\b", query.lower()))
        beach_accessory_prices = strict_df[
            (strict_df["slot"] == "accessory")
            & strict_df["articleType"].isin({"Caps", "Sunglasses"})
        ]["price_inr"]
        beach_footwear_prices = strict_df[
            (strict_df["slot"] == "footwear")
            & strict_df["articleType"].isin({"Flats", "Sandals", "Flip Flops"})
        ]["price_inr"]
        min_beach_accessory = int(beach_accessory_prices.min()) if len(beach_accessory_prices) else 600
        min_beach_footwear = int(beach_footwear_prices.min()) if len(beach_footwear_prices) else 900
        min_beach_accessory_by_type = {}
        for accessory_type in ("Caps", "Sunglasses"):
            prices = strict_df.loc[
                (strict_df["slot"] == "accessory")
                & (strict_df["articleType"] == accessory_type),
                "price_inr",
            ]
            min_beach_accessory_by_type[accessory_type] = (
                int(prices.min()) if len(prices) else min_beach_accessory
            )

        def slot_pool(slot_name: str, max_price: int, exclude_ids: set) -> List[int]:
            # Never relax the price ceiling: doing so can make the final look
            # exceed the user's total budget before the UI has a chance to warn.
            p = sub[
                (sub["slot"] == slot_name)
                & (sub["price_inr"] <= max_price)
                & (~sub["id"].isin(exclude_ids))
            ]
            if len(p) == 0:
                p = strict_df[
                    (strict_df["slot"] == slot_name)
                    & (strict_df["price_inr"] <= max_price)
                    & (~strict_df["id"].isin(exclude_ids))
                ]
            if beach_sun_accessories and slot_name == "accessory" and used_accessory_types:
                missing_sun_gear = {"Caps", "Sunglasses"} - used_accessory_types
                alternate = p[p["articleType"].isin(missing_sun_gear)]
                p = alternate
            elif intent.venue == "beach" and slot_name == "accessory" and used_accessory_types:
                alternate = p[~p["articleType"].isin(used_accessory_types)]
                if len(alternate):
                    p = alternate
            if intent.venue == "beach" and slot_name == "bottom" and explicitly_wants_shorts:
                shorts = p[p["articleType"] == "Shorts"]
                if len(shorts):
                    p = shorts
            if len(p) == 0:
                return []
            v_prof = VENUE_PROFILES.get(intent.venue)
            form_dist = (p["formality"] - intent.formality_target).abs()
            color_bonus = (p["baseColour"] == intent.preferred_color).astype(float) * 2.5 if intent.preferred_color else 0.0
            venue_color_bonus = (p["baseColour"].isin(v_prof["preferred_colors"]).astype(float) * 1.15 - p["baseColour"].isin(v_prof["avoid_colors"]).astype(float) * 1.6) if v_prof else 0.0
            venue_pat_bonus = (p["pattern"].isin(v_prof["prefer_patterns"]).astype(float) * 0.55) if v_prof else 0.0
            venue_season_bonus = (p["season"].isin(v_prof["prefer_seasons"]).astype(float) * 0.35) if v_prof else 0.0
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
            rank_score = color_bonus + venue_color_bonus + venue_pat_bonus + venue_season_bonus + solid_bonus + usage_bonus + beach_type_bonus - form_dist * 0.9 - print_penalty - tshirt_penalty - jeans_penalty
            return p.assign(_r=rank_score).sort_values("_r", ascending=False).head(80).index.tolist()

        explicit_onepiece = bool(re.search(r"\b(?:dress|sundress|one[- ]piece|swimsuit|cover[- ]?up)\b", query.lower()))
        use_onepiece = (
            intent.gender == "Women"
            and (
                (intent.occasion in ("date_night", "party", "ethnic") and (intent.venue != "restaurant" or explicit_onepiece))
                or (intent.venue == "beach" and explicit_onepiece)
            )
            and len(sub[sub["slot"] == "onepiece"]) >= 3
        )

        outfits: List[MoodBoardOutfit] = []
        used_anchors = set()
        used_hero_colors = set()
        board_labels = ["Stylist Pick", "Elevated Contrast", "Fresh Cross-Store Mix", "Smart Alternate", "Classic Minimal"]
        evening_hero_colors = {"Black", "Navy Blue", "Maroon", "Burgundy", "Teal", "Olive", "Purple"}

        for k in range(n_outfits):
            used_accessory_types: set = set()
            if intent.venue == "beach":
                available_for_look = strict_df[~strict_df["id"].isin(used_anchors)]
                footwear_prices = available_for_look.loc[
                    (available_for_look["slot"] == "footwear")
                    & available_for_look["articleType"].isin({"Flats", "Sandals", "Flip Flops"}),
                    "price_inr",
                ]
                min_beach_footwear = int(footwear_prices.min()) if len(footwear_prices) else min_beach_footwear
                for accessory_type in ("Caps", "Sunglasses"):
                    accessory_prices = available_for_look.loc[
                        (available_for_look["slot"] == "accessory")
                        & (available_for_look["articleType"] == accessory_type),
                        "price_inr",
                    ]
                    if len(accessory_prices):
                        min_beach_accessory_by_type[accessory_type] = int(accessory_prices.min())
            if use_onepiece and k < 2:
                if intent.venue == "beach":
                    slots_order = [("onepiece", 0.42), ("footwear", 0.24), ("accessory", 0.17), ("accessory", 0.17)]
                else:
                    slots_order = [("onepiece", 0.50), ("footwear", 0.30), ("accessory", 0.20)]
            elif intent.venue == "beach":
                slots_order = [("top", 0.27), ("bottom", 0.25), ("footwear", 0.22), ("accessory", 0.13), ("accessory", 0.13)]
            else:
                slots_order = [("top", 0.32), ("bottom", 0.30), ("footwear", 0.26), ("accessory", 0.12)]

            picked: List[int] = []
            spent = 0
            remaining = intent.budget_inr

            for s_idx, (slot_name, share) in enumerate(slots_order):
                is_last = (s_idx == len(slots_order) - 1)
                cap = int(remaining if is_last else intent.budget_inr * share * 1.25)
                if is_last and slot_name == "accessory" and remaining < 299 and len(picked) >= 2:
                    continue
                pool = slot_pool(slot_name, remaining, used_anchors)
                if not pool:
                    continue
                if not is_last:
                    within_slot_cap = [
                        c for c in pool if int(self.cat_df.loc[c, "price_inr"]) <= cap
                    ]
                    if intent.venue == "beach":
                        # Keep enough budget for beach footwear and, for casual
                        # beach boards, one cap and one pair of sunglasses.
                        reserve = 0
                        if slot_name in {"top", "bottom"}:
                            reserve = min_beach_footwear
                            if beach_sun_accessories:
                                reserve += sum(min_beach_accessory_by_type.values())
                        elif slot_name == "footwear" and beach_sun_accessories:
                            reserve = sum(min_beach_accessory_by_type.values())
                        within_slot_cap = []
                        for candidate_idx in pool:
                            candidate_reserve = reserve
                            if slot_name == "accessory" and beach_sun_accessories:
                                selected_type = str(self.cat_df.loc[candidate_idx, "articleType"])
                                missing_after_choice = {"Caps", "Sunglasses"} - used_accessory_types - {selected_type}
                                candidate_reserve = sum(
                                    min_beach_accessory_by_type[item_type]
                                    for item_type in missing_after_choice
                                )
                            reserve_cap = max(0, remaining - candidate_reserve)
                            if int(self.cat_df.loc[candidate_idx, "price_inr"]) <= min(cap, reserve_cap):
                                within_slot_cap.append(candidate_idx)
                        if not within_slot_cap:
                            within_slot_cap = []
                            for candidate_idx in pool:
                                candidate_reserve = reserve
                                if slot_name == "accessory" and beach_sun_accessories:
                                    selected_type = str(self.cat_df.loc[candidate_idx, "articleType"])
                                    missing_after_choice = {"Caps", "Sunglasses"} - used_accessory_types - {selected_type}
                                    candidate_reserve = sum(
                                        min_beach_accessory_by_type[item_type]
                                        for item_type in missing_after_choice
                                    )
                                if int(self.cat_df.loc[candidate_idx, "price_inr"]) <= max(0, remaining - candidate_reserve):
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
                    if intent.venue == "beach":
                        pair_style_bonus = np.asarray([
                            np.mean([self._beach_pair_bonus(p_i, c) for p_i in picked])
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
                    used_plats = {self.cat_df.loc[x, "platform"] for x in picked}
                    plat_bonus = np.array([0.035 if self.cat_df.loc[c, "platform"] not in used_plats else 0.0 for c in pool], dtype=np.float32)
                    choice = pool[int(np.argmax(avg_scores + plat_bonus))]
                picked.append(choice)
                if intent.venue == "beach" and slot_name == "accessory":
                    used_accessory_types.add(str(self.cat_df.loc[choice, "articleType"]))
                used_anchors.add(int(self.cat_df.loc[choice, "id"]))
                spent += int(self.cat_df.loc[choice, "price_inr"])
                remaining = intent.budget_inr - spent

            # A single item is not a coordinated outfit. Omit this board when
            # the requested budget cannot cover at least two pieces.
            if len(picked) < 2:
                continue
            cards = [self._row_to_card(i, base_url) for i in picked]
            plats = sorted(list({c.platform for c in cards}))
            outfits.append(MoodBoardOutfit(
                outfit_no=len(outfits) + 1,
                title=f"{board_labels[k % len(board_labels)]}",
                match_score=round(self.score_outfit(picked) * 100, 1),
                total_inr=spent,
                within_budget=spent <= intent.budget_inr,
                platforms_used=plats,
                items=cards,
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
        youth = r"(?i)\b(?:kids?|boys?|girls?|infants?|toddlers?|children|youth)\b"
        return pool[
            ~pool["productDisplayName"].fillna("").str.contains(youth, regex=True)
        ]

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
        options = occ_rules.templates(rule, intent.gender)
        outfits: List[MoodBoardOutfit] = []
        used: set[int] = set()

        for attempt in range(n_outfits * len(options)):
            template = options[attempt % len(options)]
            picked: List[int] = []
            remaining = intent.budget_inr

            for position, (slot, types) in enumerate(template):
                pool = self._rule_pool(frame, rule, slot, types)
                reserve = sum(
                    int(next_pool["price_inr"].min())
                    for next_slot, next_types in template[position + 1:]
                    if len(next_pool := self._rule_pool(
                        frame, rule, next_slot, next_types
                    ))
                )
                pool = pool[pool["price_inr"] <= remaining - reserve]
                fresh = pool[~pool.index.isin(used)]
                if len(fresh):
                    pool = fresh
                if pool.empty:
                    break

                indices = pool.index.tolist()
                scores = np.zeros(len(indices), dtype=np.float32)
                for selected in picked:
                    scores += self.score_pair_batch(selected, indices)
                preferred_color = intent.preferred_color
                if preferred_color and preferred_color in rule.get("colors", []):
                    scores += (
                        pool["baseColour"].to_numpy() == preferred_color
                    ) * 2.0
                choice = indices[int(np.argmax(scores))]
                picked.append(choice)
                remaining -= int(self.cat_df.loc[choice, "price_inr"])

            if len(picked) != len(template):
                continue

            used.update(picked)
            cards = [self._row_to_card(index, base_url) for index in picked]
            total = sum(card.price_inr for card in cards)
            outfits.append(MoodBoardOutfit(
                outfit_no=len(outfits) + 1,
                title="Occasion rule pick",
                match_score=round(self.score_outfit(picked) * 100, 1),
                total_inr=total,
                within_budget=total <= intent.budget_inr,
                platforms_used=sorted({card.platform for card in cards}),
                items=cards,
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
    ) -> Tuple[List[int], int, List[SwapCandidate]]:
        locked_indices: List[int] = []
        current_slot_ids: List[int] = []
        banned_colors = {c.strip() for c in (excluded_colors or []) if c and c.strip()}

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

        locked_cost = sum(int(self.cat_df.loc[i, "price_inr"]) for i in locked_indices)
        rem_budget = max(0, budget_inr - locked_cost)
        banned = set(current_slot_ids) | set(exclude_ids)

        if not current_slot_ids or not locked_indices or rem_budget <= 0:
            return [int(self.cat_df.loc[i, "id"]) for i in locked_indices], rem_budget, []

        strict_gender = self._filter_by_occasion_rules(
            self.cat_df[self.cat_df["gender"].isin([gender, "Unisex"])], occasion, venue
        )
        if banned_colors:
            strict_gender = strict_gender[~strict_gender["baseColour"].isin(banned_colors)]
        cands_df = strict_gender[
            (strict_gender["slot"] == slot_to_swap)
            & (strict_gender["usage"].isin(allowed_usages))
            & (strict_gender["price_inr"] <= rem_budget)
            & (~strict_gender["id"].isin(banned))
        ]
        if len(cands_df) < top_k:
            cands_df = strict_gender[
                (strict_gender["slot"] == slot_to_swap)
                & (strict_gender["price_inr"] <= rem_budget)
                & (~strict_gender["id"].isin(banned))
            ]
        if venue == "beach" and slot_to_swap == "accessory":
            locked_accessory_types = {
                str(self.cat_df.loc[idx, "articleType"])
                for idx in locked_indices
                if self.slot_arr[idx] == "accessory"
            }
            alternate_type = cands_df[~cands_df["articleType"].isin(locked_accessory_types)]
            if len(alternate_type):
                cands_df = alternate_type

        rule = occ_rules.RULES.get(venue)
        if rule:
            rule_types: set[str] = set()
            for template in occ_rules.templates(rule, gender):
                for slot, types in template:
                    if slot == slot_to_swap:
                        rule_types.update(types)
            rule_frame = self.cat_df[self.cat_df["gender"].isin([gender, "Unisex"])]
            if banned_colors:
                rule_frame = rule_frame[~rule_frame["baseColour"].isin(banned_colors)]
            cands_df = self._rule_pool(
                rule_frame,
                rule,
                slot_to_swap,
                rule_types,
            )
            cands_df = cands_df[
                (cands_df["price_inr"] <= rem_budget)
                & (~cands_df["id"].isin(banned))
            ]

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

        ranked_order = np.argsort(-avg_pair)[:top_k]
        candidates: List[SwapCandidate] = []
        for o in ranked_order:
            cand_idx = pool_indices[int(o)]
            new_total = locked_cost + int(self.cat_df.loc[cand_idx, "price_inr"])
            new_score = self.score_outfit(locked_indices + [cand_idx])
            candidates.append(SwapCandidate(
                item=self._row_to_card(cand_idx, base_url),
                new_match_score=round(new_score * 100, 1),
                pair_score=round(float(avg_pair[int(o)]) * 100, 1),
                new_total_inr=new_total,
                within_budget=new_total <= budget_inr,
                reason=self._explain_swap(cand_idx, locked_indices),
            ))

        return [int(self.cat_df.loc[i, "id"]) for i in locked_indices], rem_budget, candidates
