"""Stepwise, catalogue-backed outfit building used by the Build My Look API."""

from __future__ import annotations

import re
from typing import Any, Optional
from urllib.parse import quote_plus, urlparse

import numpy as np
import pandas as pd
from fastapi import HTTPException

import occasion_rules as occ_rules
from engine import COLOR_RGB, VibeFitEngine, explicitly_requests_special_accessory, explicit_style_vibe, excluded_article_types_from_prompt, normalize_prompt_text, requested_anchor_slot, requested_items_from_prompt, requested_types_by_slot
from schemas import (
    BuildLookIntent,
    BuildLookOption,
    BuildLookPairingCategory,
    BuildLookPairingsResponse,
    BuildLookProductResponse,
    BuildLookParseRequest,
    BuildLookParseResponse,
    CompleteBuildLookRequest,
    CompleteBuildLookResponse,
    PairCategory,
    ProductCard,
)


GENDER_CUES = {
    "Men": re.compile(r"\b(?:men|man's|man|male|guy|guys|boy|boys|gentleman|gentlemen|him|his)\b", re.I),
    "Women": re.compile(r"\b(?:women|woman|female|girl|girls|lady|ladies|her|hers)\b", re.I),
}

SEASON_CUES = {
    "summer": "Summer",
    "spring": "Spring",
    "monsoon": "Monsoon",
    "winter": "Winter",
    "autumn": "Fall",
    "fall": "Fall",
}
CONTEXT_CUES = re.compile(
    r"\b(?:beach|hotel|rooftop|office|temple|gym|club|travel|restaurant|cafe|"
    r"wedding|shaadi|haldi|mehendi|mehndi|sangeet|navratri|holi|funeral|"
    r"condolence|convocation|court|hospital|barbecue|picnic|party|date night|"
    r"dinner|birthday|anniversary|brunch|interview|college|campus|workout|"
    r"sports?|formal|casual|smart casual|night out|vacation|summer wedding)\b",
    re.I,
)

COLOR_ALIASES = {
    "navy": "Navy Blue", "off-white": "Off White", "offwhite": "Off White",
    "grey": "Grey", "gray": "Grey", "burgundy": "Burgundy", "wine": "Burgundy",
    "cream": "Cream", "beige": "Beige", "black": "Black", "white": "White",
    "blue": "Blue", "red": "Red", "green": "Green", "olive": "Olive",
    "brown": "Brown", "tan": "Tan", "pink": "Pink", "purple": "Purple",
    "yellow": "Yellow", "orange": "Orange", "maroon": "Maroon", "teal": "Teal",
    "mint": "Mint", "lavender": "Lavender", "peach": "Peach", "gold": "Gold",
    "silver": "Silver", "charcoal": "Charcoal", "khaki": "Khaki",
}


def prompt_gender(query: str) -> Optional[str]:
    """Use whole words only; garment names never imply a gender."""
    hits = [gender for gender, pattern in GENDER_CUES.items() if pattern.search(query)]
    return hits[0] if len(hits) == 1 else None


def normalize_color(value: str) -> Optional[str]:
    key = re.sub(r"\s+", " ", value.strip().lower())
    if key in COLOR_ALIASES:
        return COLOR_ALIASES[key]
    for color in COLOR_RGB:
        if key == color.lower():
            return color
    return None


def prompt_preferred_color(query: str, excluded_colors: set[str]) -> Optional[str]:
    """Find a positive colour mention, ignoring colours inside exclusion clauses."""
    text = normalize_prompt_text(query)
    negative_spans = []
    cue = re.compile(r"\b(?:no|not|without|avoid|exclude(?:d)?|leave out|don'?t want|except)\b", re.I)
    stop = re.compile(r"\b(?:but|prefer(?:ably)?|instead|only|wear|want|like|pick|give|show|use|for|with|budget|under|below|within|max)\b|[.;!?]", re.I)
    for match in cue.finditer(text):
        tail = text[match.end():]
        boundary = stop.search(tail)
        end = match.end() + (boundary.start() if boundary else len(tail))
        negative_spans.append((match.start(), end))

    color_names = set(COLOR_RGB) | set(COLOR_ALIASES)
    found = []
    for name in color_names:
        for match in re.finditer(rf"\b{re.escape(name)}\b", text, re.I):
            if any(start <= match.start() < end for start, end in negative_spans):
                continue
            normalized = normalize_color(name)
            if normalized:
                found.append((match.start(), -(match.end() - match.start()), normalized))
    return min(found)[2] if found else None


class BuildLookService:
    def __init__(self, engine: VibeFitEngine, base_url: str):
        self.engine = engine
        self.base_url = base_url.rstrip("/")
        self.rules = engine.pairing_rules

    def _ensure_current(self) -> None:
        if self.engine.cat_df.empty:
            raise HTTPException(status_code=503, detail="No catalogue products are available to build a look.")

    def _raw_current(self) -> pd.DataFrame:
        return self.engine.cat_df[self.engine.cat_df["catalogue_source"].eq("current")]

    def _available_by_slot(self, gender: Optional[str]) -> dict[str, list[str]]:
        frame = self.engine.cat_df
        if gender:
            frame = self.engine._gender_full_frame(gender)
            frame = self.engine._apply_gender_type_rules(frame, gender)
        return {
            str(slot): sorted(group["articleType"].dropna().astype(str).unique().tolist())
            for slot, group in frame.groupby("slot", dropna=True)
        }

    def _gaps(
        self,
        gender: str,
        relevant_types_by_slot: Optional[dict[str, set[str]]] = None,
    ) -> list[str]:
        """Report only absent types, checking the full gender + Unisex catalogue.

        The active/current collection is a smaller recommendation pool. It must
        not be used as the source of truth for whether a product type exists.
        """
        full_catalogue = self.engine.cat_df[
            self.engine.cat_df["gender"].isin([gender, "Unisex"])
        ]
        allowed_by_slot = self.rules.get("gender_allowed_types", {}).get(gender, {})
        scoped = relevant_types_by_slot is not None
        types_by_slot = relevant_types_by_slot or allowed_by_slot
        gaps: set[str] = set()
        slot_labels = {
            "top": "Tops", "bottom": "Bottoms", "footwear": "Footwear",
            "outerwear": "Outerwear", "onepiece": "One-piece", "accessory": "Accessories",
        }
        for slot, requested_types in types_by_slot.items():
            article_types = set(requested_types) or set(allowed_by_slot.get(slot, []))
            if not article_types:
                continue
            available = full_catalogue[
                full_catalogue["slot"].eq(slot)
                & full_catalogue["articleType"].isin(article_types)
            ]
            if not available.empty:
                continue
            if scoped:
                if len(article_types) == 1:
                    article = next(iter(article_types))
                    gaps.add(self._article_label(article).title())
                else:
                    gaps.add(slot_labels.get(slot, slot.title()))
            else:
                gaps.update(self._article_label(article).title() for article in article_types)
        return sorted(gaps)

    def parse(self, request: BuildLookParseRequest) -> BuildLookParseResponse:
        self._ensure_current()
        normalized = normalize_prompt_text(request.query)
        mentioned_gender = prompt_gender(normalized)
        if request.gender:
            gender, gender_source = request.gender, "selected"
        elif mentioned_gender:
            gender, gender_source = mentioned_gender, "prompt"
        else:
            gender, gender_source = None, "missing"

        # parse_intent owns the existing model + occasion rules. Women is only
        # a temporary parser input when the user has not resolved gender; it is
        # never exposed as an inferred gender or used for filtering.
        parsed = self.engine.parse_intent(
            normalized,
            gender_override=gender or "Women",
            budget_override=request.budget_inr,
            color_override=normalize_color(request.preferred_color) if request.preferred_color else None,
        )
        asked = requested_types_by_slot(normalized)
        requested_items = requested_items_from_prompt(normalized, gender=gender)
        for item in requested_items:
            asked.setdefault(item.slot, set()).update(item.article_types)
        anchor_slot = requested_anchor_slot(normalized)
        if anchor_slot and anchor_slot not in {"top", "bottom", "footwear", "accessory", "onepiece", "outerwear"}:
            anchor_slot = None
        excluded = set(parsed.excluded_colors)
        for color in request.excluded_colors:
            normalized_color = normalize_color(color)
            if normalized_color:
                excluded.add(normalized_color)
        preferred = (
            normalize_color(request.preferred_color)
            if request.preferred_color
            else (prompt_preferred_color(normalized, excluded) or parsed.preferred_color)
        )
        season = next((value for cue, value in SEASON_CUES.items() if re.search(rf"\b{cue}\b", normalized)), None)
        has_context = bool(CONTEXT_CUES.search(normalized))
        occasion = parsed.occasion if has_context else "casual"
        venue = parsed.venue if has_context else "general"
        formality = parsed.formality_target if has_context else 2
        allowed_usages = parsed.allowed_usages if has_context else ["casual", "smart_casual"]
        if not has_context and not explicit_style_vibe(normalized):
            parsed_style = "minimal"
        else:
            parsed_style = explicit_style_vibe(normalized) or parsed.style_vibe
        if preferred in excluded:
            preferred = None
        intent = BuildLookIntent(
            raw_query=request.query,
            gender=gender,
            gender_source=gender_source,
            anchor_slot=anchor_slot,
            anchor_article_types=sorted(asked.get(anchor_slot, set())) if anchor_slot else [],
            explicit_types_by_slot={slot: sorted(types) for slot, types in asked.items()},
            requested_items=requested_items,
            excluded_article_types=sorted(excluded_article_types_from_prompt(normalized)),
            occasion=occasion,
            venue=venue,
            style_vibe=parsed_style,
            formality_target=formality,
            allowed_usages=allowed_usages,
            preferred_color=preferred,
            excluded_colors=sorted(excluded),
            budget_inr=parsed.budget_inr,
            season=season,
        )
        relevant_types = (
            {anchor_slot: set(asked.get(anchor_slot, set()))}
            if gender and anchor_slot else None
        )
        gaps = self._gaps(gender, relevant_types) if gender and relevant_types else []
        no_item_no_context = not requested_items and not has_context
        question = (
            "What occasion are you dressing for?"
            if no_item_no_context
            else "Are you shopping for Men or Women?"
            if gender is None
            else None
        )
        return BuildLookParseResponse(
            intent=intent,
            needs_gender=gender is None,
            clarification_question=question,
            available_types_by_slot=self._available_by_slot(gender),
            catalogue_gaps=gaps,
        )

    @staticmethod
    def _require_gender(intent: BuildLookIntent) -> str:
        if intent.gender not in {"Men", "Women"}:
            raise HTTPException(status_code=400, detail="Choose Men or Women to continue. No gender was inferred from the item type.")
        return intent.gender

    def _explicit_types(self, intent: BuildLookIntent) -> dict[str, set[str]]:
        if intent.anchor_slot and intent.anchor_article_types:
            return {intent.anchor_slot: set(intent.anchor_article_types)}
        return {}

    @staticmethod
    def _prompt_types(intent: BuildLookIntent) -> dict[str, set[str]]:
        """Re-derive extra explicit items from the original prompt server-side."""
        result = {
            slot: set(types)
            for slot, types in requested_types_by_slot(normalize_prompt_text(intent.raw_query)).items()
            if types
        }
        for item in intent.requested_items or requested_items_from_prompt(intent.raw_query, gender=intent.gender):
            if item.article_types:
                result.setdefault(item.slot, set()).update(item.article_types)
        return result

    def _eligible_frame(self, intent: BuildLookIntent, *, allow_anchor_exception: bool = True) -> pd.DataFrame:
        gender = self._require_gender(intent)
        explicit = self._prompt_types(intent)
        if allow_anchor_exception:
            explicit.update(self._explicit_types(intent))
        frame = self.engine._gender_full_frame(gender, explicit)
        frame = self.engine._apply_gender_type_rules(frame, gender, explicit)
        night = bool(re.search(r"\b(?:night|evening|sunset|after dark)\b", intent.raw_query.lower()))
        frame = self.engine._filter_by_occasion_rules(frame, intent.occasion, intent.venue, night=night)
        if intent.excluded_article_types:
            frame = frame[~frame["articleType"].isin(set(intent.excluded_article_types))]
        blocked = set(self.rules.get("occasion_blocked_types", {}).get(intent.venue, []))
        if intent.venue in self.rules.get("solemn_venues", []):
            frame = frame[frame["slot"] != "accessory"]
        if blocked:
            frame = frame[~frame["articleType"].isin(blocked)]
        if intent.excluded_colors:
            frame = frame[~frame["baseColour"].isin(set(intent.excluded_colors))]
        if intent.season:
            in_season = frame[frame["season"].isin({intent.season, "All"})]
            if len(in_season):
                frame = in_season
        return frame

    def _search_link(self, row: pd.Series) -> str:
        source_link = str(row.get("buy_url", "") or "").strip()
        title = str(row.get("productDisplayName", "") or "").strip()
        if not source_link or not title:
            return ""
        host = (urlparse(source_link).hostname or "").lower()
        if not host or host == "localhost":
            return ""
        domain = host[4:] if host.startswith("www.") else host
        return f"https://www.google.com/search?q={quote_plus('site:' + domain + ' ' + title)}"

    def _card(self, idx: int, intent: Optional[BuildLookIntent] = None, *, is_requested: bool = False) -> ProductCard:
        card = self.engine._row_to_card(idx, self.base_url)
        row = self.engine.cat_df.loc[idx]
        owner = self._owned_request(idx, intent) if intent else None
        update = {
            "buy_url": self._search_link(row),
            "price_is_estimate": True,
            "link_kind": "store_search",
            "is_requested": is_requested and owner is None,
            "is_owned": owner is not None,
        }
        if owner:
            update.update({
                "name": f"Your {owner.label}",
                "price_inr": 0,
                "price_is_estimate": False,
                "buy_url": "",
                "image_url": "",
                "platform": "Your wardrobe",
                "link_kind": "product",
                "item_only_note": "Yours",
            })
        return card.model_copy(update=update)

    def _owned_request(self, idx: int, intent: Optional[BuildLookIntent]):
        if intent is None:
            return None
        row = self.engine.cat_df.loc[idx]
        return next((
            request for request in intent.requested_items
            if request.is_owned
            and request.slot == str(row["slot"])
            and (not request.article_types or str(row["articleType"]) in request.article_types)
            and (not request.color or str(row["baseColour"]) == request.color)
        ), None)

    def _is_owned(self, idx: int, intent: BuildLookIntent) -> bool:
        return self._owned_request(idx, intent) is not None

    def _is_requested(self, idx: int, intent: BuildLookIntent) -> bool:
        if self._is_owned(idx, intent):
            return False
        row = self.engine.cat_df.loc[idx]
        return any(
            request.slot == str(row["slot"])
            and (not request.article_types or str(row["articleType"]) in request.article_types)
            and (not request.color or str(row["baseColour"]) == request.color)
            for request in intent.requested_items
        )

    def _indices_from_ids(self, ids: list[int]) -> list[int]:
        if len(ids) != len(set(ids)):
            raise HTTPException(status_code=422, detail="Selected product IDs must be unique.")
        result = []
        for item_id in ids:
            idx = self.engine.id_to_idx.get(int(item_id))
            if idx is None:
                raise HTTPException(status_code=404, detail=f"Product {item_id} was not found.")
            result.append(idx)
        return result

    @staticmethod
    def _article_label(article: str) -> str:
        labels = {
            "Tshirts": "T-shirt", "Shirts": "shirt", "Tops": "top", "Kurtas": "kurta",
            "Kurtis": "kurti", "Dresses": "dress", "Sarees": "saree", "Jumpsuit": "jumpsuit",
            "Jeans": "jeans", "Trousers": "trousers", "Skirts": "skirt", "Shorts": "shorts",
            "Casual Shoes": "casual shoes", "Sports Shoes": "sports shoes", "Formal Shoes": "formal shoes",
            "Sandals": "sandals", "Heels": "heels", "Flats": "flats", "Handbags": "handbag",
            "Backpacks": "backpack", "Caps": "cap", "Earrings": "earrings", "Bangle": "bangles",
            "Bracelet": "bracelet", "Watches": "watch", "Necklace and Chains": "necklace",
            "Sunglasses": "sunglasses", "Belts": "belt", "Wallets": "wallet",
        }
        return labels.get(article, article.lower())

    def _reason(self, candidate_idx: int, selected_indices: list[int]) -> str:
        candidate = self.engine.cat_df.loc[candidate_idx]
        if not selected_indices:
            if str(candidate["baseColour"]) in {"Black", "White", "Off White", "Cream", "Beige", "Grey", "Navy Blue", "Brown", "Tan", "Khaki", "Charcoal"}:
                return f"The {str(candidate['baseColour']).lower()} tone is easy to build around."
            return "A strong catalogue match for your item and occasion."
        # Make concrete claims only when catalogue attributes establish them.
        busy_selected = [i for i in selected_indices if str(self.engine.pattern_arr[i]) in {"printed", "striped", "checked", "floral"}]
        if str(candidate["pattern"]) == "solid" and busy_selected:
            selected = self.engine.cat_df.loc[busy_selected[0]]
            return f"The solid finish balances your {self._article_label(str(selected['articleType']))}."
        neutral = str(candidate["baseColour"]) in {"Black", "White", "Off White", "Cream", "Beige", "Grey", "Navy Blue", "Brown", "Tan", "Khaki", "Charcoal"}
        if neutral:
            colorful = next((i for i in selected_indices if str(self.engine.color_arr[i]) not in {"Black", "White", "Off White", "Cream", "Beige", "Grey", "Navy Blue", "Brown", "Tan", "Khaki", "Charcoal"}), None)
            if colorful is not None:
                selected = self.engine.cat_df.loc[colorful]
                slot = str(candidate["slot"])
                article = self._article_label(str(candidate["articleType"]))
                return f"Neutral {article} balance your {str(selected['baseColour']).lower()} {self._article_label(str(selected['articleType']))}."
        close_formality = [i for i in selected_indices if abs(int(candidate["formality"]) - int(self.engine.form_arr[i])) <= 1]
        if close_formality:
            return "The dress codes are close, keeping the selected pieces coherent."
        return f"Ranks well against all {len(selected_indices)} selected items."

    def _score(self, idx: int, selected_indices: list[int], intent: BuildLookIntent, slot: str) -> float:
        if selected_indices:
            scores = [float(self.engine.score_pair_batch(selected, [idx])[0]) for selected in selected_indices]
            score = float(np.mean(scores))
        else:
            score = 0.55
        row = self.engine.cat_df.loc[idx]
        score += min(self.engine._style_vibe_item_score(idx, intent.style_vibe, slot), 0.8) * 0.08
        score -= abs(int(row["formality"]) - intent.formality_target) * 0.025
        has_item_colors = any(item.color for item in intent.requested_items)
        if intent.preferred_color and not has_item_colors and str(row["baseColour"]) == intent.preferred_color:
            score += 0.16
        if intent.venue == "beach":
            score += max(-0.10, min(0.10, self.engine._beach_item_bonus(idx, slot) * 0.10))
        if intent.venue in {"hotel", "rooftop", "office", "restaurant"} and str(row["pattern"]) in {"printed", "checked"}:
            score -= 0.04
        return float(np.clip(score, 0.01, 0.99))

    def _options(
        self,
        intent: BuildLookIntent,
        slot: str,
        selected_indices: list[int],
        *,
        article_type: Optional[str] = None,
        article_types: Optional[set[str]] = None,
        exclude_ids: Optional[set[int]] = None,
        top_k: int = 5,
        ignore_request_price_range: bool = False,
        ignore_total_budget: bool = False,
    ) -> list[BuildLookOption]:
        frame = self._eligible_frame(intent)
        allowed = set(self.rules.get("gender_allowed_types", {}).get(intent.gender, {}).get(slot, []))
        explicitly_requested = self._prompt_types(intent).get(slot, set())
        allowed |= explicitly_requested
        # Explicitly selected anchor types are allowed through the exception;
        # pairings still use only ordinary types for subsequent suggestions.
        if article_type:
            allowed &= {article_type}
        elif article_types:
            allowed &= article_types
        # An explicitly requested anchor can cross the automatic gender
        # allowlist. The exception applies only to that named slot and type.
        if slot == intent.anchor_slot:
            allowed |= set(intent.anchor_article_types) & (article_types or set(intent.anchor_article_types))
        frame = frame[(frame["slot"] == slot) & frame["articleType"].isin(allowed)]
        if exclude_ids:
            frame = frame[~frame["id"].astype(int).isin(exclude_ids)]
        selected_cost = sum(
            int(self.engine.cat_df.loc[idx, "price_inr"])
            for idx in selected_indices if not self._is_owned(idx, intent)
        )
        remaining = intent.budget_inr - selected_cost
        slot_requests = [item for item in intent.requested_items if item.slot == slot]
        has_owned_item = any(item.is_owned for item in slot_requests)
        if remaining <= 0 and not has_owned_item and not ignore_total_budget:
            return []
        if not has_owned_item and not ignore_total_budget:
            frame = frame[frame["price_inr"] <= remaining]
        if frame.empty:
            return []
        if slot_requests:
            exact_types = {article for item in slot_requests for article in item.article_types}
            if exact_types:
                frame = frame[frame["articleType"].isin(exact_types)]
            exact_colors = {item.color for item in slot_requests if item.color}
            if exact_colors:
                frame = frame[frame["baseColour"].isin(exact_colors)]
            if not ignore_request_price_range:
                min_values = [item.min_price_inr for item in slot_requests if not item.is_owned and item.min_price_inr is not None]
                max_values = [item.max_price_inr for item in slot_requests if not item.is_owned and item.max_price_inr is not None]
                if min_values:
                    frame = frame[frame["price_inr"] >= max(min_values)]
                if max_values:
                    frame = frame[frame["price_inr"] <= min(max_values)]
        requested_shirt = any(
            item.slot == "top" and set(item.article_types) & {"Shirts", "Tshirts"}
            for item in intent.requested_items
        )
        selected_shirt = any(
            str(self.engine.slot_arr[idx]) == "top"
            and str(self.engine.cat_df.loc[idx, "articleType"]) in {"Shirts", "Tshirts"}
            for idx in selected_indices
        )
        if slot == "footwear" and intent.venue not in {"home", "beach"} and (requested_shirt or selected_shirt):
            frame = frame[~frame["productDisplayName"].fillna("").str.contains(r"\b(?:clogs?|slides?)\b", case=False, regex=True)]
        explicitly_named_special = explicitly_requests_special_accessory(intent.raw_query)
        if slot == "accessory" and not explicitly_named_special:
            frame = frame[~frame["productDisplayName"].fillna("").str.contains(r"\b(?:mangalsutra|anklet)\b", case=False, regex=True)]
        if frame.empty:
            return []
        # Prefer the active collection only after every requested filter has
        # been applied. Fall back to legacy rows only when it has no match;
        # never blend older rows into a non-empty active result set.
        current = frame[frame["catalogue_source"].eq("current")]
        frame = current if not current.empty else frame[frame["catalogue_source"].eq("legacy")]
        if frame.empty:
            return []
        indexed = frame.index.tolist()
        ranked = sorted(
            indexed,
            key=lambda idx: self._score(idx, selected_indices, intent, slot),
            reverse=True,
        )[:top_k]
        return [
            BuildLookOption(
                item=self._card(idx, intent, is_requested=any(
                    request_item.slot == slot
                    and not request_item.is_owned
                    and (not request_item.article_types or str(self.engine.cat_df.loc[idx, "articleType"]) in request_item.article_types)
                    and (not request_item.color or str(self.engine.cat_df.loc[idx, "baseColour"]) == request_item.color)
                    for request_item in intent.requested_items
                )),
                match_score=round(self._score(idx, selected_indices, intent, slot) * 100, 1),
                reason=self._reason(idx, selected_indices),
            )
            for idx in ranked
        ]

    def products(self, intent: BuildLookIntent, slot: PairCategory, article_types: list[str], exclude_ids: list[int]) -> BuildLookProductResponse:
        gender = self._require_gender(intent)
        requested_types = set(article_types)
        if slot == intent.anchor_slot and not requested_types:
            requested_types = set(intent.anchor_article_types)
        slot_request = next((item for item in intent.requested_items if item.slot == slot), None)
        owned_request = bool(slot_request and slot_request.is_owned)
        options = self._options(
            intent, slot, [], article_types=requested_types or None,
            exclude_ids=set(exclude_ids), top_k=1 if owned_request else 5,
        )
        relevant_types = {slot: requested_types}
        gaps = self._gaps(gender, relevant_types)
        message = None
        nearest_price = None
        if not options:
            price_request = next((item for item in intent.requested_items if item.slot == slot and item.min_price_inr is not None and item.max_price_inr is not None), None)
            if price_request:
                nearest_options = self._options(
                    intent, slot, [], article_types=requested_types or None,
                    exclude_ids=set(exclude_ids), top_k=10000,
                    ignore_request_price_range=True, ignore_total_budget=True,
                )
                nearest = min(
                    (option.item for option in nearest_options),
                    key=lambda item: min(
                        abs(item.price_inr - price_request.min_price_inr),
                        abs(item.price_inr - price_request.max_price_inr),
                    ),
                    default=None,
                )
                if nearest:
                    nearest_price = nearest.price_inr
                    message = f"No {price_request.label} is between ₹{price_request.min_price_inr} and ₹{price_request.max_price_inr}. The nearest available price is ₹{nearest_price}."
                else:
                    message = f"No {price_request.label} is available in this catalogue."
            else:
                exact_request = next((item for item in intent.requested_items if item.slot == slot and item.color), None)
                message = (
                    f"No {exact_request.label} matches your current occasion and budget. Would you like to change the colour or adjust a filter?"
                    if exact_request else
                    f"The full catalogue has no match for {', '.join(gaps).lower()}."
                    if gaps else "No match for your occasion or budget."
                )
        exact_request = next((item for item in intent.requested_items if item.slot == slot and item.color), None)
        return BuildLookProductResponse(
            slot=slot,
            options=options,
            message=message,
            clarification_question=(
                f"Would you like to change the colour for {exact_request.label}?"
                if not options and exact_request else None
            ),
            catalogue_gaps=gaps,
            nearest_price_inr=nearest_price,
        )

    def _pairing_plan(self, anchor_idx: int, intent: BuildLookIntent) -> list[tuple[str, Optional[str]]]:
        gender = self._require_gender(intent)
        anchor = self.engine.cat_df.loc[anchor_idx]
        article = str(anchor["articleType"])
        slots = self.rules.get("article_pairings", {}).get(article)
        if slots is None:
            slots = self.rules.get("anchor_pairings", {}).get(str(anchor["slot"]), ["top", "bottom", "footwear", "accessory"])
        plan: list[tuple[str, Optional[str]]] = []
        for slot in slots:
            if slot == "accessory":
                types = self.rules.get("gender_allowed_types", {}).get(gender, {}).get("accessory", [])
                plan.extend(("accessory", article_type) for article_type in types)
            else:
                plan.append((slot, None))
        explicit_requested = []
        for slot, article_types in self._prompt_types(intent).items():
            for article_type in article_types:
                if slot == str(anchor["slot"]) and article_type == article:
                    continue
                gender_types = set(self.rules.get("gender_allowed_types", {}).get(gender, {}).get(slot, []))
                covered = any(
                    planned_slot == slot
                    and (planned_type == article_type or (planned_type is None and article_type in gender_types))
                    for planned_slot, planned_type in plan
                )
                if not covered:
                    explicit_requested.append((slot, article_type))
        plan.extend(explicit_requested)
        return plan

    def _pairings(self, intent: BuildLookIntent, anchor_id: int, selected_ids: list[int]) -> BuildLookPairingsResponse:
        gender = self._require_gender(intent)
        if anchor_id not in selected_ids:
            raise HTTPException(status_code=422, detail="anchor_id must also appear in selected_ids.")
        selected_indices = self._indices_from_ids(selected_ids)
        accessory_count = sum(str(self.engine.slot_arr[idx]) == "accessory" for idx in selected_indices)
        if accessory_count > int(self.rules.get("max_auto_accessories", 2)):
            raise HTTPException(status_code=422, detail="A look can contain at most two accessories.")
        anchor_idx = self.engine.id_to_idx[anchor_id]
        base_frame = self._eligible_frame(intent)
        full_gender_frame = self.engine._gender_full_frame(gender, self._prompt_types(intent))
        if intent.excluded_article_types:
            full_gender_frame = full_gender_frame[
                ~full_gender_frame["articleType"].isin(set(intent.excluded_article_types))
            ]
        plan = self._pairing_plan(anchor_idx, intent)
        anchor_article = str(self.engine.cat_df.loc[anchor_idx, "articleType"])
        article_type_rules = self.rules.get("article_pairing_types", {}).get(anchor_article, {})
        categories: list[BuildLookPairingCategory] = []
        gaps: list[str] = []
        seen_keys: set[str] = set()
        for slot, article_type in plan:
            if slot == "accessory" and intent.venue in self.rules.get("solemn_venues", []):
                continue
            key = f"{slot}:{article_type}" if article_type else slot
            if key in seen_keys:
                continue
            seen_keys.add(key)
            types_for_slot = self.rules.get("gender_allowed_types", {}).get(gender, {}).get(slot, [])
            pairing_types = article_type_rules.get(slot)
            type_pool = {article_type} if article_type else set(pairing_types or types_for_slot)
            existing = next((i for i in selected_indices if str(self.engine.slot_arr[i]) == slot and (article_type is None or str(self.engine.cat_df.loc[i, "articleType"]) == article_type)), None)
            options = self._options(
                intent, slot, selected_indices, article_type=article_type,
                article_types=set(pairing_types) if pairing_types and not article_type else None,
                exclude_ids=set(selected_ids), top_k=5,
            )
            full_available_any = full_gender_frame[
                full_gender_frame["slot"].eq(slot)
                & full_gender_frame["articleType"].isin(type_pool)
            ]
            title = (
                self._article_label(article_type).title()
                if article_type
                else {"top": "Tops", "bottom": "Bottoms", "footwear": "Footwear", "outerwear": "Outerwear", "onepiece": "One-piece"}.get(slot, slot.title())
            )
            missing_reason = None
            if full_available_any.empty:
                missing_reason = f"The full catalogue has no match for {title.lower()}."
                gaps.append(title)
            elif not options:
                exact_request = next((item for item in intent.requested_items if item.slot == slot and item.color), None)
                missing_reason = (
                    f"No {exact_request.label} matches your current occasion and budget. Would you like to change the colour or adjust a filter?"
                    if exact_request else "No match for your occasion or budget."
                )
            categories.append(BuildLookPairingCategory(
                key=key,
                title=title,
                slot=slot,
                article_type=article_type,
                selected_id=int(self.engine.cat_df.loc[existing, "id"]) if existing is not None else None,
                options=options,
                unavailable_reason=missing_reason,
            ))

        warnings = []
        eligible_ids = set(base_frame["id"].astype(int).tolist())
        for idx in selected_indices:
            row = self.engine.cat_df.loc[idx]
            item_id = int(row["id"])
            article = str(row["articleType"])
            named_gender_exception = (
                item_id == anchor_id
                and str(row["slot"]) == intent.anchor_slot
                and article in set(intent.anchor_article_types)
            )
            if str(row["baseColour"]) in set(intent.excluded_colors):
                warnings.append(f"Your {self._article_label(article)} is {str(row['baseColour']).lower()}, which you excluded. You can keep it or change it.")
            if article not in self.rules.get("gender_allowed_types", {}).get(gender, {}).get(str(row["slot"]), []) and not named_gender_exception:
                warnings.append(f"Your {self._article_label(article)} is outside the automatic {gender.lower()} item rules. You can keep it or change it.")
            elif item_id not in eligible_ids and not (named_gender_exception and str(row["baseColour"]) not in set(intent.excluded_colors)):
                warnings.append(f"Your {self._article_label(article)} no longer fits the occasion or active filters. You can keep it or change it.")
        selected_cost = sum(
            int(self.engine.cat_df.loc[idx, "price_inr"])
            for idx in selected_indices if not self._is_owned(idx, intent)
        )
        if selected_cost > intent.budget_inr:
            warnings.append("Your selected items are over budget. You can keep them or change an item.")
        threshold = float(self.rules.get("compatibility_warning_threshold", 0.42))
        for left_pos, left in enumerate(selected_indices):
            for right in selected_indices[left_pos + 1:]:
                score = float(self.engine.score_pair_batch(left, [right])[0])
                if score < threshold:
                    left_name = self._article_label(str(self.engine.cat_df.loc[left, "articleType"]))
                    right_name = self._article_label(str(self.engine.cat_df.loc[right, "articleType"]))
                    warnings.append(f"Your {left_name} and {right_name} have a low compatibility score ({round(score * 100)}). You can keep them or change one item.")
        total = selected_cost
        return BuildLookPairingsResponse(
            anchor_id=anchor_id,
            selected_items=[self._card(idx, intent, is_requested=self._is_requested(idx, intent)) for idx in selected_indices],
            categories=categories,
            total_inr=total,
            remaining_budget_inr=max(0, intent.budget_inr - total),
            warnings=list(dict.fromkeys(warnings)),
            catalogue_gaps=sorted(set(gaps)),
        )

    def pairings(self, intent: BuildLookIntent, anchor_id: int, selected_ids: list[int]) -> BuildLookPairingsResponse:
        return self._pairings(intent, anchor_id, selected_ids)

    def complete(self, request: CompleteBuildLookRequest) -> CompleteBuildLookResponse:
        intent = request.intent
        gender = self._require_gender(intent)
        pairs = self._pairings(intent, request.anchor_id, request.selected_ids)
        selected_ids = list(request.selected_ids)
        selected_indices = self._indices_from_ids(selected_ids)
        already_filled_slots = {str(self.engine.slot_arr[idx]) for idx in selected_indices}
        accessory_count = sum(str(self.engine.slot_arr[idx]) == "accessory" for idx in selected_indices)
        added_ids: list[int] = []
        missing: list[str] = []
        category_keys = [category.key for category in pairs.categories]
        for category_key in category_keys:
            # Recompute after every addition so remaining budget and model
            # scores reflect the complete set selected so far.
            pairs = self._pairings(intent, request.anchor_id, selected_ids)
            category = next((value for value in pairs.categories if value.key == category_key), None)
            if category is None:
                continue
            if category.key in request.skip_categories:
                continue
            if category.slot == "accessory":
                if accessory_count >= int(self.rules.get("max_auto_accessories", 2)):
                    continue
                if request.accessory_mode not in {"auto", "include"}:
                    continue
                if any(str(self.engine.cat_df.loc[idx, "articleType"]) == category.article_type for idx in selected_indices):
                    continue
                if not category.options:
                    missing.append(category.title)
                    continue
            elif category.slot in already_filled_slots:
                continue
            minimum_pair_score = float(self.rules.get("compatibility_warning_threshold", 0.42))
            if category.slot == "accessory" and request.accessory_mode == "auto":
                minimum_pair_score = max(minimum_pair_score, float(self.rules.get("auto_accessory_score_threshold", 0.60)))
            candidate = next((option for option in category.options if option.item.id not in selected_ids and option.match_score / 100 >= minimum_pair_score), None)
            if candidate is None:
                if category.slot != "accessory":
                    missing.append(category.title)
                continue
            selected_ids.append(candidate.item.id)
            selected_indices = self._indices_from_ids(selected_ids)
            added_ids.append(candidate.item.id)
            if category.slot == "accessory":
                accessory_count += 1
            else:
                already_filled_slots.add(category.slot)

        final_indices = self._indices_from_ids(selected_ids)
        total = sum(
            int(self.engine.cat_df.loc[idx, "price_inr"])
            for idx in final_indices if not self._is_owned(idx, intent)
        )
        warnings = list(pairs.warnings)
        if total > intent.budget_inr:
            warnings.append("The items you selected already exceed the budget. Your picks were kept; remove or change an item to get back within budget.")
        message = "Your picks are kept. Suitable empty categories were filled." if added_ids else "Your picks are kept. No additional items fit all active rules and budget."
        return CompleteBuildLookResponse(
            selected_items=[self._card(idx, intent, is_requested=self._is_requested(idx, intent)) for idx in final_indices],
            added_items=[
                self._card(self.engine.id_to_idx[item_id], intent, is_requested=self._is_requested(self.engine.id_to_idx[item_id], intent))
                for item_id in added_ids
            ],
            missing_categories=sorted(set(missing)),
            total_inr=total,
            remaining_budget_inr=max(0, intent.budget_inr - total),
            warnings=warnings,
            message=message,
        )
