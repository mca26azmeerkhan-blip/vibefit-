import io
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from PIL import Image, ImageDraw, ImageFont

from build_look import BuildLookService, prompt_gender
import occasion_rules as occ_rules
from engine import COLOR_RGB, VENUE_HINTS, VibeFitEngine, requested_items_from_prompt, requested_types_by_slot
from schemas import (
    BuildLookPairingsRequest,
    BuildLookPairingsResponse,
    BuildLookParseRequest,
    BuildLookParseResponse,
    BuildLookProductRequest,
    BuildLookProductResponse,
    CompleteBuildLookRequest,
    CompleteBuildLookResponse,
    OutfitFeedbackRequest,
    OutfitFeedbackResponse,
    RecommendRequest,
    RecommendResponse,
    SwapRequest,
    SwapResponse,
    TrendsResponse,
)
from trends import load_trend_feed

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT.parent / ".env"
if ENV_FILE.exists():
    for _line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        _s = _line.strip()
        if _s and not _s.startswith("#") and "=" in _s:
            _k, _v = _s.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

BUNDLE_DIR = ROOT / "vibefit_bundle"
IMAGES_DIR = ROOT / "images"
STATIC_DIR = ROOT / "static"
TRENDS_FILE = ROOT / "trends.json"
IMAGES_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="VibeFit AI Fashion API",
    description="Cross-platform Indian outfit mood board generator + Fill-in-the-Blank (FITB) 1-item swap engine.",
    version="1.0.0",
)

# Allow Flutter web/Android/local testing
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    # The app uses JSON APIs and no cookie/session credentials. Keeping
    # credentials disabled makes wildcard CORS valid for Flutter Web.
    allow_methods=["*"],
    allow_headers=["*"],
)

engine = VibeFitEngine(BUNDLE_DIR, IMAGES_DIR)
FEEDBACK_DB = Path(
    os.environ.get(
        "VIBEFIT_FEEDBACK_DB",
        str(ROOT / "data" / "outfit_feedback.sqlite3"),
    )
)
FEEDBACK_DB.parent.mkdir(parents=True, exist_ok=True)
with sqlite3.connect(FEEDBACK_DB) as _feedback_conn:
    _feedback_conn.execute(
        """CREATE TABLE IF NOT EXISTS look_feedback (
            feedback_id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            satisfied INTEGER NOT NULL,
            gender TEXT NOT NULL,
            occasion TEXT NOT NULL,
            venue TEXT NOT NULL,
            style_vibe TEXT NOT NULL,
            preferred_color TEXT,
            excluded_colors TEXT NOT NULL DEFAULT '[]',
            budget_inr INTEGER NOT NULL,
            style_score REAL NOT NULL,
            outfit_item_ids TEXT NOT NULL
        )"""
    )
    _feedback_columns = {
        row[1] for row in _feedback_conn.execute("PRAGMA table_info(look_feedback)")
    }
    if "preferred_color" not in _feedback_columns:
        _feedback_conn.execute("ALTER TABLE look_feedback ADD COLUMN preferred_color TEXT")
    if "excluded_colors" not in _feedback_columns:
        _feedback_conn.execute(
            "ALTER TABLE look_feedback ADD COLUMN excluded_colors TEXT NOT NULL DEFAULT '[]'"
        )


@app.get("/", include_in_schema=False)
def mobile_preview():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Preview UI not found")
    return FileResponse(index_file, media_type="text/html")


@app.get("/health")
def health():
    current_count = int(len(engine.current_item_ids))
    return {
        "status": "ok",
        "using_trained_models": engine.using_trained_models,
        "catalogue_items": int(len(engine.cat_df)),
        "current_collection_items": current_count,
        "current_collection_ready": current_count > 0 and engine.current_catalogue_error is None,
        "current_collection_error": bool(engine.current_catalogue_error),
        "images_available_locally": len(list(IMAGES_DIR.glob("*.jpg"))),
        "models_loaded": {
            "nlp_intent_parser": engine.nlp_bundle is not None,
            "compatibility_mlp": engine.compat_model is not None,
        },
        "metrics_summary": engine.metrics_summary,
    }


@app.get("/api/catalogue/types")
def catalogue_types():
    """Return the exact product type labels accepted by the current importer."""
    by_slot = {}
    for slot, group in engine.cat_df.groupby("slot", dropna=True):
        by_slot[str(slot)] = sorted(
            str(value) for value in group["articleType"].dropna().unique()
        )
    return {"types_by_slot": by_slot}


@app.get("/api/trends", response_model=TrendsResponse)
def get_trends():
    """Return the validated local editorial feed and store search URLs."""
    try:
        feed = load_trend_feed(TRENDS_FILE)
        return TrendsResponse.model_validate(feed.model_dump())
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=500, detail="Trend feed is invalid or unavailable.") from exc


def _build_look_service(request: Request) -> BuildLookService:
    return BuildLookService(engine, str(request.base_url).rstrip("/"))


@app.post("/api/build-look/parse", response_model=BuildLookParseResponse)
def parse_build_look(req: BuildLookParseRequest, request: Request):
    """Parse a single-item request; asks only for gender when it is unknown."""
    return _build_look_service(request).parse(req)


@app.post("/api/build-look/products", response_model=BuildLookProductResponse)
def build_look_products(req: BuildLookProductRequest, request: Request):
    """Return up to five current products for the requested item category."""
    return _build_look_service(request).products(
        req.intent, req.slot, req.article_types, req.exclude_ids
    )


@app.post("/api/build-look/pairings", response_model=BuildLookPairingsResponse)
def build_look_pairings(req: BuildLookPairingsRequest, request: Request):
    """Refresh all empty category suggestions against every selected item."""
    return _build_look_service(request).pairings(
        req.intent, req.anchor_id, req.selected_ids
    )


@app.post("/api/build-look/complete", response_model=CompleteBuildLookResponse)
def complete_build_look(req: CompleteBuildLookRequest, request: Request):
    """Fill suitable empty categories while retaining every user selection."""
    return _build_look_service(request).complete(req)


@app.post("/api/recommend", response_model=RecommendResponse)
def recommend(req: RecommendRequest, request: Request):
    if engine.current_catalogue_error:
        raise HTTPException(
            status_code=503,
            detail="The current product collection has a broken catalogue/embedding snapshot. Re-import the collection before generating looks.",
        )
    if not engine.current_item_ids:
        raise HTTPException(
            status_code=503,
            detail="The current product collection is empty. Add real product rows and their images under backend/new_products, then run the importer.",
        )
    base_url = str(request.base_url).rstrip("/")
    effective_gender = req.gender or prompt_gender(req.query)
    has_named_item = bool(requested_types_by_slot(req.query) or requested_items_from_prompt(req.query))
    has_occasion = (
        occ_rules.detect(req.query) is not None
        or bool(occ_rules.KNOWN.search(req.query))
        or any(occ_rules.has_word(req.query, word) for word in VENUE_HINTS)
    )
    if not has_named_item and not has_occasion:
        intent = engine.parse_intent(
            query=req.query,
            gender_override=effective_gender or "Women",
            budget_override=req.budget_inr,
            color_override=req.preferred_color,
            accessory_mode=req.accessory_mode,
            build_around=req.build_around,
            requested_items_override=req.requested_items,
        ).model_copy(update={"gender": effective_gender})
        return RecommendResponse(
            intent=intent,
            outfits=[],
            using_trained_models=engine.using_trained_models,
            clarification_question="What occasion are you dressing for?",
        )
    if effective_gender is None:
        # Parse non-gender fields for the reply, but don't run product filters
        # against a guessed gender when the user has not selected one.
        intent = engine.parse_intent(
            query=req.query,
            gender_override="Women",
            budget_override=req.budget_inr,
            color_override=req.preferred_color,
            accessory_mode=req.accessory_mode,
            build_around=req.build_around,
            requested_items_override=req.requested_items,
        ).model_copy(update={"gender": None})
        return RecommendResponse(
            intent=intent,
            outfits=[],
            using_trained_models=engine.using_trained_models,
            clarification_question="Are you shopping for Men or Women?",
        )
    intent, outfits = engine.recommend(
        query=req.query,
        base_url=base_url,
        gender_override=effective_gender,
        budget_override=req.budget_inr,
        color_override=req.preferred_color,
        n_outfits=req.n_outfits,
        accessory_mode=req.accessory_mode,
        build_around=req.build_around,
        requested_items_override=req.requested_items,
    )
    if not outfits:
        price_request = next((
            item for item in intent.requested_items
            if item.min_price_inr is not None or item.max_price_inr is not None
        ), None)
        if price_request:
            explicit_types = requested_types_by_slot(req.query)
            frame = engine._gender_full_frame(intent.gender, explicit_types)
            frame = engine._apply_gender_type_rules(frame, intent.gender, explicit_types)
            frame = engine._filter_by_occasion_rules(frame, intent.occasion, intent.venue)
            if intent.excluded_article_types:
                frame = frame[~frame["articleType"].isin(set(intent.excluded_article_types))]
            frame = frame[
                frame["slot"].eq(price_request.slot)
                & frame["articleType"].isin(price_request.article_types)
            ]
            if price_request.color:
                frame = frame[frame["baseColour"].eq(price_request.color)]
            low = price_request.min_price_inr or 0
            high = price_request.max_price_inr if price_request.max_price_inr is not None else 50000
            in_band = frame[frame["price_inr"].between(low, high)]
            if frame.empty or in_band.empty:
                distance = (frame["price_inr"].clip(lower=low, upper=high) - frame["price_inr"]).abs()
                if frame.empty:
                    nearest_price = None
                else:
                    nearest_price = int(frame.loc[distance.idxmin(), "price_inr"])
            else:
                nearest_price = None
            if nearest_price is not None:
                range_text = f"₹{low:,}–₹{high:,}"
                return RecommendResponse(
                    intent=intent,
                    outfits=[],
                    using_trained_models=engine.using_trained_models,
                    clarification_question=(
                        f"No {price_request.label} fits {range_text}. "
                        f"The nearest available price is ₹{nearest_price:,}."
                    ),
                )
        exact = next((item for item in intent.requested_items if item.color), None)
        if exact:
            return RecommendResponse(
                intent=intent,
                outfits=[],
                using_trained_models=engine.using_trained_models,
                clarification_question=(
                    f"No {exact.label} matches these filters. Would you like to change its colour, occasion, or budget?"
                ),
            )
        requested = requested_types_by_slot(req.query)
        if req.gender == "Men" and ("onepiece" in requested or req.build_around == "onepiece"):
            detail = "The current collection has no matching one-piece item for Men. Switch to Women or ask for a men's top, trousers, and shoes."
        elif "outerwear" in requested or req.build_around == "outerwear":
            detail = "The current collection has no matching outerwear items. Add real jacket, coat, or blazer products to the current feed, then rebuild the catalogue."
        elif req.budget_inr is not None and req.budget_inr <= 2000:
            detail = f"The current collection has no complete look for these filters within ₹{req.budget_inr}. Raise the budget or add lower-priced current items for the missing outfit slots."
        else:
            detail = "No complete current look fits these filters and budget. Try another garment or build-around choice, raise the budget, or add matching current products."
        raise HTTPException(
            status_code=404,
            detail=detail,
        )
    return RecommendResponse(
        intent=intent,
        outfits=outfits,
        using_trained_models=engine.using_trained_models,
    )


@app.post("/api/swap", response_model=SwapResponse)
def swap(req: SwapRequest, request: Request):
    base_url = str(request.base_url).rstrip("/")
    locked_ids, rem_budget, candidates = engine.swap_item(
        gender=req.gender,
        occasion=req.occasion,
        venue=req.venue,
        allowed_usages=req.allowed_usages,
        formality_target=req.formality_target,
        budget_inr=req.budget_inr,
        style_vibe=req.style_vibe,
        outfit_item_ids=req.outfit_item_ids,
        slot_to_swap=req.slot_to_swap,
        exclude_ids=req.exclude_ids,
        top_k=req.top_k,
        base_url=base_url,
        item_id_to_swap=req.item_id_to_swap,
        excluded_colors=req.excluded_colors,
        requested_items=req.requested_items,
        excluded_article_types=req.excluded_article_types,
    )
    return SwapResponse(
        slot_swapped=req.slot_to_swap,
        locked_item_ids=locked_ids,
        remaining_budget_inr=rem_budget,
        candidates=candidates,
        clarification_question=(
            f"No {exact.label} fits the remaining budget and occasion. Would you like to change its colour or raise the budget?"
            if not candidates
            and (exact := next((item for item in req.requested_items if item.slot == req.slot_to_swap and item.color), None))
            else None
        ),
    )


@app.post("/api/feedback", response_model=OutfitFeedbackResponse)
def outfit_feedback(req: OutfitFeedbackRequest):
    """Store an optional anonymous yes/no look rating for future calibration."""
    feedback_id = str(uuid4())
    with sqlite3.connect(FEEDBACK_DB, timeout=10) as conn:
        conn.execute(
            """INSERT INTO look_feedback (
                feedback_id, created_at, satisfied, gender, occasion, venue,
                style_vibe, preferred_color, excluded_colors, budget_inr,
                style_score, outfit_item_ids
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                feedback_id,
                datetime.now(timezone.utc).isoformat(),
                int(req.satisfied),
                req.gender,
                req.occasion,
                req.venue,
                req.style_vibe,
                req.preferred_color,
                json.dumps(req.excluded_colors),
                req.budget_inr,
                req.style_score,
                json.dumps(req.outfit_item_ids),
            ),
        )
    return OutfitFeedbackResponse(feedback_id=feedback_id)


@app.get("/api/image/{item_id}")
def get_item_image(item_id: int):
    """Serves real product JPEG if downloaded into backend/images/, otherwise a crisp JPEG swatch card."""
    jpg_path = IMAGES_DIR / f"{item_id}.jpg"
    if jpg_path.exists():
        return FileResponse(jpg_path, media_type="image/jpeg")

    idx = engine.id_to_idx.get(item_id)
    if idx is None:
        raise HTTPException(status_code=404, detail="Item not found")
    row = engine.cat_df.loc[idx]
    color_name = str(row["baseColour"])
    r, g, b = COLOR_RGB.get(color_name, (110, 110, 125))
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    fg = (27, 27, 31) if luma > 160 else (255, 255, 255)
    sub_fg = (74, 74, 85) if luma > 160 else (230, 230, 240)

    img = Image.new("RGB", (320, 400), (r, g, b))
    draw = ImageDraw.Draw(img)
    # Subtle soft frame + badge circle
    overlay_col = (max(0, r - 24), max(0, g - 24), max(0, b - 24))
    draw.rounded_rectangle([14, 14, 306, 386], radius=24, outline=fg, width=2)
    draw.ellipse([96, 112, 224, 240], fill=overlay_col, outline=sub_fg, width=2)

    font = ImageFont.load_default()
    slot_label = str(row["articleType"]).upper()
    plat_label = f"{row['platform']}  •  VibeFit"
    draw.text((160, 170), slot_label, fill=fg, anchor="mm", font=font)
    draw.text((160, 200), color_name, fill=sub_fg, anchor="mm", font=font)
    draw.text((160, 355), plat_label, fill=sub_fg, anchor="mm", font=font)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return Response(content=buf.getvalue(), media_type="image/jpeg")
