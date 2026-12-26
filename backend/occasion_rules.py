"""Whole-word occasion matching, colour exclusions and outfit templates."""

import json
import re
from pathlib import Path
from typing import Optional

RULES = {
    key: value
    for key, value in json.loads(
        (Path(__file__).parent / "occasion_rules.json").read_text(encoding="utf-8")
    ).items()
    if not key.startswith("_")
}

KNOWN = re.compile(
    r"\b(?:date|dinner|romantic|anniversary|wedding|diwali|eid|festive|ethnic|"
    r"kurta|saree|party|birthday|formal|casual|sports?|brunch|everyday|"
    r"night out|barbecue|bbq|cookout|beach|office|interview|corporate|meeting|"
    r"gym|workout|running|run|jogging|jog|yoga|badminton|temple|puja|pooja|"
    r"mandap|banquet|shaadi|sangeet|rooftop|hotel|restaurant|cafe|coffee|"
    r"club|lounge|airport|flight|travel|college|campus|funeral|condolence|"
    r"cremation|prayer meet|shok sabha|terahvi|haldi|mehendi|mehndi|"
    r"gurdwara|mosque|masjid|namaz|convocation|graduation|court|hearing|"
    r"hospital|holi)\b"
)


def has_word(text: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word)}\b", text.lower()) is not None


def detect(query: str) -> Optional[str]:
    hits = [
        (len(word), key)
        for key, rule in RULES.items()
        for word in rule["words"]
        if has_word(query, word)
    ]
    return max(hits)[1] if hits else None


def excluded_colors(query: str, keywords: dict[str, str]) -> set[str]:
    found = set()
    for word, color in keywords.items():
        if re.search(
            rf"\b(?:no|not|without|avoid|don'?t want|except)\s+"
            rf"(?:any\s+|a\s+)?{re.escape(word)}\b",
            query.lower(),
        ):
            found.add(color)
    return found


def templates(rule: dict, gender: str) -> list[list[tuple[str, set[str]]]]:
    footwear_types = set(
        rule.get(
            "footwear_types",
            ["Flats", "Sandals"]
            if gender == "Women"
            else ["Formal Shoes" if rule.get("western") else "Sandals"],
        )
    )
    shoes = ("footwear", footwear_types)

    if rule.get("casual"):
        top_types = {"Shirts", "Tshirts", "Tops"} if gender == "Women" else {"Shirts", "Tshirts"}
        bottom_types = {"Jeans", "Trousers", "Shorts", "Skirts"} if gender == "Women" else {"Jeans", "Trousers", "Shorts"}
        bottom_types.update(rule.get("extra_bottom_types", []))
        return [[("top", top_types), ("bottom", bottom_types), shoes]]

    if rule.get("western"):
        top_types = {"Shirts", "Tops"} if gender == "Women" else {"Shirts"}
        return [[("top", top_types), ("bottom", {"Trousers"}), shoes]]

    bottom_types = (
        {"Churidar", "Salwar", "Patiala", "Leggings"}
        if gender == "Women"
        else {"Churidar", "Trousers"}
    )
    kurta = [("top", {"Kurtas", "Kurtis"}), ("bottom", bottom_types), shoes]
    if gender == "Women":
        return [[("onepiece", {"Sarees", "Kurta Sets"}), shoes], kurta]
    return [kurta]
