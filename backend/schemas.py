from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator
from trends import TrendFeed


Gender = Literal["Men", "Women"]
ProductGender = Literal["Men", "Women", "Unisex"]
Slot = Literal["top", "bottom", "footwear", "accessory", "onepiece", "outerwear"]
Usage = Literal["casual", "ethnic", "formal", "party", "smart_casual", "sports"]
Occasion = Literal["casual", "date_night", "ethnic", "formal", "party", "smart_casual", "sports"]
Venue = Literal[
    "general", "beach", "hotel", "rooftop", "office", "temple", "gym",
    "club", "travel", "restaurant", "cafe", "campus", "wedding_hall",
    "funeral", "funeral_christian", "haldi", "mehendi", "gurdwara_mosque",
    "convocation", "court", "hospital", "barbecue", "holi",
    "dinner", "sangeet", "navratri", "home",
]
StyleVibe = Literal["bold", "classy", "ethnic", "minimal", "sporty", "streetwear"]
AccessoryMode = Literal["auto", "include"]
BuildAround = Literal["auto", "top", "bottom", "footwear", "onepiece", "outerwear"]
GenderSource = Literal["selected", "prompt", "missing"]
PairCategory = Literal["top", "bottom", "footwear", "outerwear", "onepiece", "accessory"]


class RequestedItem(BaseModel):
    """One item explicitly named by the user, including its own hard colour."""

    slot: PairCategory
    article_types: List[str] = Field(default_factory=list, max_length=12)
    color: Optional[str] = Field(None, max_length=40)
    label: str = Field(..., min_length=1, max_length=80)
    is_owned: bool = False
    min_price_inr: Optional[int] = Field(None, ge=0, le=50000)
    max_price_inr: Optional[int] = Field(None, ge=0, le=50000)

    @field_validator("max_price_inr")
    @classmethod
    def price_range_is_valid(cls, value: Optional[int], info):
        minimum = info.data.get("min_price_inr")
        if value is not None and minimum is not None and minimum > value:
            raise ValueError("min_price_inr cannot exceed max_price_inr")
        return value


class RecommendRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500, example="I need a dress for a date night at a hotel under 4000")
    gender: Optional[Gender] = Field(None, description="Men, Women, or None (auto-detect)")
    budget_inr: Optional[int] = Field(None, ge=500, le=50000)
    preferred_color: Optional[str] = Field(None, max_length=40)
    n_outfits: int = Field(3, ge=1, le=5)
    accessory_mode: AccessoryMode = Field("auto", description="Auto adds 0–2 suitable accessories; include reserves budget for one when the collection has a suitable item.")
    build_around: BuildAround = Field("auto", description="Choose the first item in a coordinated look. Auto uses the first explicitly requested product, or picks a suitable outfit anchor.")
    requested_items: Optional[List[RequestedItem]] = Field(None, max_length=8)

    @field_validator("query")
    @classmethod
    def query_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("query must contain at least two non-space characters")
        return value


class SwapRequest(BaseModel):
    gender: Gender = Field(..., example="Men")
    occasion: Occasion = Field(..., example="date_night")
    venue: Venue = Field("general", example="hotel")
    formality_target: int = Field(4, ge=1, le=5)
    budget_inr: int = Field(4000, ge=500, le=50000)
    style_vibe: Optional[StyleVibe] = None
    allowed_usages: List[Usage] = Field(
        default_factory=lambda: ["party", "smart_casual", "formal"],
        min_length=1,
        max_length=6,
    )
    outfit_item_ids: List[int] = Field(..., min_length=2, max_length=5)
    slot_to_swap: Slot = Field(..., example="top")
    item_id_to_swap: Optional[int] = Field(None, description="Exact board item to replace; disambiguates repeated accessory slots.")
    exclude_ids: List[int] = Field(default_factory=list)
    excluded_colors: List[str] = Field(default_factory=list)
    excluded_article_types: List[str] = Field(default_factory=list)
    requested_items: List[RequestedItem] = Field(default_factory=list, max_length=8)
    top_k: int = Field(5, ge=1, le=10)

    @field_validator("outfit_item_ids")
    @classmethod
    def outfit_ids_must_be_unique(cls, value: List[int]) -> List[int]:
        if len(value) != len(set(value)):
            raise ValueError("outfit_item_ids must not contain duplicates")
        return value


class ProductCard(BaseModel):
    id: int
    name: str
    slot: Slot
    article_type: str
    gender: ProductGender
    base_color: str
    color_hex: str = "#6B6B76"
    pattern: str
    usage: Usage
    formality: int = Field(ge=1, le=5)
    season: str
    platform: str
    price_inr: int = Field(ge=0)
    buy_url: str
    image_url: str
    item_only_note: Optional[str] = None
    is_new: bool = False
    is_older_catalogue: bool = False
    style_tags: List[str] = Field(default_factory=list)
    source_checked_at: Optional[str] = None
    price_is_estimate: bool = False
    link_kind: Literal["product", "store_search"] = "product"
    is_requested: bool = False
    is_owned: bool = False


class BuildLookIntent(BaseModel):
    raw_query: str
    gender: Optional[Gender] = None
    gender_source: GenderSource = "missing"
    anchor_slot: Optional[PairCategory] = None
    anchor_article_types: List[str] = Field(default_factory=list)
    explicit_types_by_slot: dict[str, List[str]] = Field(default_factory=dict)
    requested_items: List[RequestedItem] = Field(default_factory=list, max_length=8)
    excluded_article_types: List[str] = Field(default_factory=list, max_length=20)
    occasion: Occasion = "casual"
    venue: Venue = "general"
    style_vibe: StyleVibe = "minimal"
    formality_target: int = Field(3, ge=1, le=5)
    allowed_usages: List[Usage] = Field(default_factory=lambda: ["casual", "smart_casual"])
    preferred_color: Optional[str] = None
    excluded_colors: List[str] = Field(default_factory=list)
    budget_inr: int = Field(5000, ge=500, le=50000)
    season: Optional[str] = None


class BuildLookParseRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    gender: Optional[Gender] = None
    budget_inr: Optional[int] = Field(None, ge=500, le=50000)
    preferred_color: Optional[str] = Field(None, max_length=40)
    excluded_colors: List[str] = Field(default_factory=list, max_length=12)


class BuildLookParseResponse(BaseModel):
    intent: BuildLookIntent
    needs_gender: bool
    clarification_question: Optional[str] = None
    available_types_by_slot: dict[str, List[str]] = Field(default_factory=dict)
    catalogue_gaps: List[str] = Field(default_factory=list)


class BuildLookProductRequest(BaseModel):
    intent: BuildLookIntent
    slot: PairCategory
    article_types: List[str] = Field(default_factory=list)
    exclude_ids: List[int] = Field(default_factory=list)


class BuildLookOption(BaseModel):
    item: ProductCard
    match_score: float = Field(ge=0, le=100)
    reason: str


class BuildLookProductResponse(BaseModel):
    slot: PairCategory
    options: List[BuildLookOption] = Field(default_factory=list, max_length=5)
    message: Optional[str] = None
    clarification_question: Optional[str] = None
    catalogue_gaps: List[str] = Field(default_factory=list)
    nearest_price_inr: Optional[int] = None


class BuildLookPairingsRequest(BaseModel):
    intent: BuildLookIntent
    anchor_id: int
    selected_ids: List[int] = Field(..., min_length=1, max_length=12)


class BuildLookPairingCategory(BaseModel):
    key: str
    title: str
    slot: PairCategory
    article_type: Optional[str] = None
    selected_id: Optional[int] = None
    options: List[BuildLookOption] = Field(default_factory=list, max_length=5)
    unavailable_reason: Optional[str] = None


class BuildLookPairingsResponse(BaseModel):
    anchor_id: int
    selected_items: List[ProductCard]
    categories: List[BuildLookPairingCategory]
    total_inr: int = Field(ge=0)
    remaining_budget_inr: int = Field(ge=0)
    warnings: List[str] = Field(default_factory=list)
    catalogue_gaps: List[str] = Field(default_factory=list)


class CompleteBuildLookRequest(BaseModel):
    intent: BuildLookIntent
    anchor_id: int
    selected_ids: List[int] = Field(..., min_length=1, max_length=12)
    accessory_mode: AccessoryMode = "auto"
    skip_categories: List[str] = Field(default_factory=list, max_length=20)


class CompleteBuildLookResponse(BaseModel):
    selected_items: List[ProductCard]
    added_items: List[ProductCard]
    missing_categories: List[str] = Field(default_factory=list)
    total_inr: int = Field(ge=0)
    remaining_budget_inr: int = Field(ge=0)
    warnings: List[str] = Field(default_factory=list)
    message: str


class MoodBoardOutfit(BaseModel):
    outfit_no: int = Field(ge=1)
    title: str
    match_score: float = Field(ge=0, le=100)
    total_inr: int = Field(ge=0)
    within_budget: bool
    platforms_used: List[str]
    items: List[ProductCard] = Field(min_length=2, max_length=5)
    styling_tip: str = ""


class ParsedIntent(BaseModel):
    raw_query: str
    gender: Optional[Gender] = None
    occasion: Occasion
    venue: Venue
    style_vibe: StyleVibe
    formality_target: int = Field(ge=1, le=5)
    allowed_usages: List[Usage]
    preferred_color: Optional[str] = None
    requested_items: List[RequestedItem] = Field(default_factory=list, max_length=8)
    excluded_article_types: List[str] = Field(default_factory=list, max_length=20)
    excluded_colors: List[str] = Field(default_factory=list)
    budget_inr: int = Field(ge=500, le=50000)
    accessory_mode: AccessoryMode = "auto"
    build_around: BuildAround = "auto"


class RecommendResponse(BaseModel):
    intent: ParsedIntent
    outfits: List[MoodBoardOutfit] = Field(default_factory=list, max_length=5)
    using_trained_models: bool
    clarification_question: Optional[str] = None
    price_note: str = "Catalogue prices are estimates. Store buttons open searches; check the store for availability and its current price."


class SwapCandidate(BaseModel):
    item: ProductCard
    new_match_score: float = Field(ge=0, le=100)
    pair_score: float = Field(ge=0, le=100)
    new_total_inr: int = Field(ge=0)
    within_budget: bool
    reason: str


class SwapResponse(BaseModel):
    slot_swapped: Slot
    locked_item_ids: List[int]
    remaining_budget_inr: int = Field(ge=0)
    candidates: List[SwapCandidate]
    clarification_question: Optional[str] = None


class OutfitFeedbackRequest(BaseModel):
    """Optional anonymous look feedback; raw prompts and account data are omitted."""
    satisfied: bool
    gender: Gender
    occasion: Occasion
    venue: Venue
    style_vibe: StyleVibe
    preferred_color: Optional[str] = Field(None, max_length=40)
    excluded_colors: List[str] = Field(default_factory=list, max_length=12)
    budget_inr: int = Field(ge=500, le=50000)
    style_score: float = Field(ge=0, le=100)
    outfit_item_ids: List[int] = Field(..., min_length=2, max_length=5)

    @field_validator("outfit_item_ids")
    @classmethod
    def feedback_ids_must_be_unique(cls, value: List[int]) -> List[int]:
        if len(value) != len(set(value)):
            raise ValueError("outfit_item_ids must not contain duplicates")
        return value


class OutfitFeedbackResponse(BaseModel):
    status: Literal["saved"] = "saved"
    feedback_id: str


class TrendsResponse(TrendFeed):
    pass
