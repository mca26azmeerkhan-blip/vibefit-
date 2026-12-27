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
    r"\b(?:date|dinner|romantic|anniversary|wedding|reception|diwali|eid|festive|"
    r"ethnic|kurta|saree|party|cocktail|prom|farewell|birthday|formal|casual|"
    r"smart casual|sports?|brunch|everyday|hangout|movie night|night out|"
    r"barbecue|bbq|cookout|beach|goa|resort|pool|vacation|office|interview|"
    r"corporate|meeting|workwear|presentation|conference|internship|gym|"
    r"workout|training|cardio|running|run|jogging|jog|yoga|badminton|surf(?:ing)?|"
    r"swim(?:ming)?|volleyball|temple|puja|pooja|mandap|banquet|shaadi|sangeet|"
    r"five star|taj|fine dining|rooftop|hotel|restaurant|cafe|coffee|club|lounge|"
    r"airport|flight|travel|road trip|college|campus|funeral|condolence|"
    r"cremation|prayer meet|shok sabha|terahvi|haldi|mehendi|mehndi|"
    r"gurdwara|mosque|masjid|namaz|convocation|graduation|court|hearing|"
    r"hospital|holi|picnic|navratri|garba|dandiya)\b"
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
    lower = query.lower()
    # Handle single ("no black") and multi-color clauses ("without white and pink", "no black, grey or brown")
    clauses = re.findall(
        r"\b(?:no|not|without|avoid|exclude(?:d)?|leave out|don'?t want|except)\s+([^.;!?]+)",
        lower,
    )
    for clause in clauses:
        # Stop at contrastive transitions or new verb phrases so positive colors aren't banned
        head = re.split(
            r"\b(?:but|prefer(?:ably)?|instead|only|wear|want|like|pick|give|show|use|for|with)\b",
            clause,
            maxsplit=1,
        )[0]
        # Strip longer matched phrases after matching so "navy blue" doesn't also ban plain "blue"
        masked = head.strip()
        for word in sorted(keywords.keys(), key=len, reverse=True):
            pat = rf"\b{re.escape(word)}\b"
            if re.search(pat, masked):
                found.add(keywords[word])
                masked = re.sub(pat, " ", masked)
    return found


def templates(rule: dict, gender: str) -> list[list[tuple[str, set[str]]]]:
    if "templates" in rule and gender in rule["templates"]:
        return [
            [(slot, set(types)) for slot, types in tpl]
            for tpl in rule["templates"][gender]
        ]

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
