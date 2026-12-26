"""Validated, manually curated trend cards and store search link builders."""

import json
from datetime import date
from pathlib import Path
from typing import Dict, List, Literal
from urllib.parse import quote_plus

from pydantic import BaseModel, Field, HttpUrl, model_validator

TrendGender = Literal["Men", "Women", "All"]
TrendOccasion = Literal[
    "beach", "casual", "college", "date_night", "ethnic", "office", "party", "sports", "wedding"
]
StoreName = Literal["Amazon", "Flipkart", "Myntra"]


class TrendCard(BaseModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9-]+$")
    name: str = Field(min_length=2, max_length=100)
    gender: TrendGender
    search_words: List[str] = Field(min_length=1, max_length=5)
    occasion: TrendOccasion
    date_added: date
    source_name: str = Field(min_length=2, max_length=160)
    source_url: HttpUrl
    store_links: Dict[StoreName, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def search_words_are_nonempty(self):
        cleaned = [word.strip() for word in self.search_words]
        if any(not word for word in cleaned):
            raise ValueError("search_words must not contain blank entries")
        self.search_words = cleaned
        return self


class TrendFeed(BaseModel):
    last_updated: date
    trends: List[TrendCard] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_feed_dates_and_ids(self):
        ids = [trend.id for trend in self.trends]
        if len(ids) != len(set(ids)):
            raise ValueError("trend IDs must be unique")
        if any(trend.date_added > self.last_updated for trend in self.trends):
            raise ValueError("date_added cannot be after last_updated")
        return self


def build_store_search_links(search_words: List[str]) -> Dict[StoreName, str]:
    """Return retailer-owned search pages; no listing data is fetched here."""
    query = " ".join(word.strip() for word in search_words if word.strip())
    if not query:
        raise ValueError("at least one search word is required")
    encoded = quote_plus(query)
    return {
        "Amazon": f"https://www.amazon.in/s?k={encoded}",
        "Flipkart": f"https://www.flipkart.com/search?q={encoded}",
        "Myntra": f"https://www.myntra.com/myntra-fashion-store?rawQuery={encoded}",
    }


def load_trend_feed(path: Path) -> TrendFeed:
    """Read and validate the local editorial feed without contacting stores."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    feed = TrendFeed.model_validate(raw)
    for trend in feed.trends:
        trend.store_links = build_store_search_links(trend.search_words)
    return feed
