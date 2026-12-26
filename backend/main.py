import io
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from PIL import Image, ImageDraw, ImageFont

from engine import COLOR_RGB, VibeFitEngine
from schemas import RecommendRequest, RecommendResponse, SwapRequest, SwapResponse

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


@app.get("/", include_in_schema=False)
def mobile_preview():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Preview UI not found")
    return FileResponse(index_file, media_type="text/html")


@app.get("/health")
def health():
    return {
        "status": "ok",
        "using_trained_models": engine.using_trained_models,
        "catalogue_items": int(len(engine.cat_df)),
        "images_available_locally": len(list(IMAGES_DIR.glob("*.jpg"))),
        "models_loaded": {
            "nlp_intent_parser": engine.nlp_bundle is not None,
            "compatibility_mlp": engine.compat_model is not None,
        },
        "metrics_summary": engine.metrics_summary,
    }


@app.post("/api/recommend", response_model=RecommendResponse)
def recommend(req: RecommendRequest, request: Request):
    base_url = str(request.base_url).rstrip("/")
    intent, outfits = engine.recommend(
        query=req.query,
        base_url=base_url,
        gender_override=req.gender,
        budget_override=req.budget_inr,
        color_override=req.preferred_color,
        n_outfits=req.n_outfits,
    )
    if not outfits:
        raise HTTPException(
            status_code=404,
            detail=(
                "I couldn't find a suitable look. Specify the occasion (for example "
                "office, wedding, date, or funeral), or try a higher budget or "
                "different colour."
            ),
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
        outfit_item_ids=req.outfit_item_ids,
        slot_to_swap=req.slot_to_swap,
        exclude_ids=req.exclude_ids,
        top_k=req.top_k,
        base_url=base_url,
        item_id_to_swap=req.item_id_to_swap,
        excluded_colors=req.excluded_colors,
    )
    return SwapResponse(
        slot_swapped=req.slot_to_swap,
        locked_item_ids=locked_ids,
        remaining_budget_inr=rem_budget,
        candidates=candidates,
    )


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
