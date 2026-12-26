# VibeFit AI — Complete Engineering Handoff (for Codex)

> **Workspace root (NOTE THE TRAILING SPACE in folder name!):**
> `/Users/admin/Desktop/azmeer project `
>
> **Owner:** Azmeer Khan (MCA First Year, Roll 49, DIV: A, Batch 2026–2028)
> **Machine:** macOS Intel (`darwin-x64`), Python 3.9.6 system, Homebrew NOT supported on Intel Mac, **Flutter 3.50.4** installed at `~/development/flutter/bin/flutter`, **Android Studio / Android SDK NOT installed yet**, Chrome Web ready.

---

## 1. Product Goal & Requirements (Already Locked In)
- **Region & Audience:** India (`INR ₹`), **Men & Women** (Western + Sports/Gym + Formal + Ethnic/Indian).
- **Core User Flow:**
  1. User picks **`Women` / `Men`**, types a natural-language request (e.g., *"I need a dress for a date at a beach"*, *"hotel date night"*, *"sport gym workout"*, *"office interview"*, *"temple puja"*), picks budget (`₹1,000–₹15,000`), optional color.
  2. Backend selects coordinated outfits **across `Myntra`, `Flipkart`, and `Amazon`** (never scrapes live sites — uses curated `5,813`-item catalogue + estimated ₹ prices + safe direct platform search URLs).
  3. Renders **3 diverse Pinterest-style merged outfit mood boards** (`Look #1`, `#2`, `#3`) with numbered Shop-the-Look pins (four standard items, five for beach looks), color-palette swatches, prop-only labels (`"Dress only"`, `"Shirt only"`), estimated ₹ total, and `Buy ↗` links.
  4. **Killer Feature — FITB 1-Item Swap:** Tapping `⇄ Swap` on any single piece locks all other pieces and returns the **top 5 AI-matched replacements** inside the remaining budget; selecting one updates the mood board live.
- **Target Client:** **Flutter** (currently running on **Chrome Web**; later shift to **Android APK** after installing Android Studio for Intel Mac).

---

## 2. Exact Current Project Structure (DO NOT Recreate These!)

```text
/Users/admin/Desktop/azmeer project /
├── .venv/                              # Root Python 3.9 venv (FastAPI + PyTorch + numpy==1.26.4 + sklearn)
├── SETUP_GUIDE.md                      # Local setup instructions
├── HANDOFF_CODEX.md                    # This handoff document
├── VibeFit_Project_Synopsis_Azmeer_Khan_Updated (1).pdf  # Original v1 synopsis (has old issues)
├── VibeFit_Synopsis_v2.md              # Fixed MCA synopsis v2 (Markdown)
├── VibeFit_Synopsis_v2_Printable.html  # Fixed MCA synopsis v2 (open in Chrome -> Save as PDF)
├── VibeFit_Colab_Train_All_Models.ipynb # Completed Colab T4 training notebook (used to train all 3 models)
├── VibeFit_Upgrade_HD_Images.ipynb     # HD image upgrade notebook (NOTE: user runs Python cell directly in Colab)
├── vibefit_bundle.zip                  # Original downloaded Colab bundle (11 MB)
├── vibefit_images.zip                  # Original 5,813 thumbnails (32 MB, 60x80 px)
├── vibefit_hd_images.zip               # Validated 5,813 HD JPEGs (360x480 px)
├── backend/
│   ├── main.py                         # FastAPI server: /, /health, /api/recommend, /api/swap, /api/image/{id}
│   ├── engine.py                       # VibeFitEngine + Venue×Occasion matrix + CompatibilityMLP + FITB swap
│   ├── schemas.py                      # Pydantic request/response models (includes color_hex & item_only_note)
│   ├── requirements.txt                # Pinned numpy>=1.26.0,<2.0.0 (required for macOS Py3.9 torch!)
│   ├── static/index.html               # Synced Pinterest mobile-preview UI served at http://localhost:8000/
│   ├── images/                         # 5,813 validated JPEGs (100% 1:1 with catalogue IDs, 360x480 px)
│   └── vibefit_bundle/
│       ├── data/
│       │   ├── catalogue_processed.csv # 5,813 balanced Myntra India items
│       │   └── product_embeddings.npy  # (5813, 128) float32 MobileNetV3-Small embeddings
│       ├── models/
│       │   ├── nlp_intent_parser.pkl   # scikit-learn TF-IDF + LogisticRegression (occasion/style/gender)
│       │   ├── mobilenetv3_vibefit.pt  # 1,109,551 params (~4.4 MB FP32)
│       │   ├── mobilenetv3_vibefit.onnx / .onnx.data
│       │   ├── vision_label_maps.json
│       │   ├── compatibility_mlp.pt    # 7,489 params (34 KB), 25-D pair features
│       │   └── compatibility_config.json
│       └── outputs/
│           ├── metrics_summary.json
│           ├── vision_training_curve.png
│           ├── vision_confusion_matrix.png
│           ├── compatibility_roc_curve.png
│           └── demo_*.png
└── mobile_flutter/                     # Real Flutter app (Web + Android scaffolding generated!)
    ├── pubspec.yaml                    # deps: http, url_launcher, shared_preferences
    ├── android/ & web/                 # Already generated via `flutter create --platforms=web,android --org com.vibefit .`
    └── lib/
        ├── main.dart
        ├── models/vibefit_models.dart  # ProductCard (incl. colorHex, itemOnlyNote), MoodBoardOutfit, SwapCandidate
        ├── services/api_service.dart   # Auto-selects http://localhost:8000 (Web) / http://10.0.2.2:8000 (Android)
        ├── screens/home_screen.dart    # Centered maxWidth:480, Women/Men toggle, prompt, vibes, budget, color, server URL dialog
        ├── screens/mood_board_screen.dart # Pinterest merged collage (#FAF7F2), 4 standard/5 beach pins, palette dots, prop note, Shop & Swap rows
        └── widgets/swap_sheet.dart     # Horizontal carousel bottom sheet for top-5 FITB replacements
```

---

## 3. Verified Trained Model Metrics (`backend/vibefit_bundle/outputs/metrics_summary.json`)
- **Dataset:** `paramaggarwal/fashion-product-images-small` (Myntra India, historical 2011–2016; 36,336 clean → 5,813 balanced across Men/Women/Unisex, 6 slots, 6 usages).
- **Model 1 — NLP Intent Parser (`scikit-learn`):** Occasion `1.000`, Gender `0.8667`, Style `0.7750` (synthetic prompt split; UI overrides gender explicitly via Women/Men toggle).
- **Model 2 — `MobileNetV3-Small` (1,109,551 params):** Slot Acc **`96.22%`** (`Macro-F1: 0.9405`), Gender Acc **`90.14%`**, Usage Acc **`78.90%`** (`Macro-F1: 0.6534`, lower due to `party` class having 137 items).
- **Model 3 — `CompatibilityMLP` (7,489 params):** Acc **`95.29%`**, F1 **`0.9530`**, ROC-AUC **`0.9942`**, **4-way FITB Swap Acc `94.60%`** (rule-bootstrapped pairs).

---

## 4. What Is ALREADY Built, Fixed & Verified (Do NOT Redo!)
1. **NumPy/PyTorch crash fixed:** `.venv` has `numpy==1.26.4`, `requirements.txt` pins `numpy<2`, and `engine.py` uses `torch.tensor(feats.tolist())` + `.tolist()` so PyTorch's NumPy C-API bridge never crashes.
2. **Backend live & verified:** `http://localhost:8000/health` returns `"using_trained_models": true`, `"catalogue_items": 5813`, `"models_loaded": {"nlp_intent_parser": true, "compatibility_mlp": true}`. (Restarting shows `5,813` local images.)
3. **Bug fixes already applied in `backend/engine.py` (all passed `py_compile` & dataset checks):**
   - Explicit `gender_override` from Women/Men toggle prevents `"dress"` predicting `"Men"`.
   - Compatibility logits use softer temperature scaling (`T=5.0`) plus continuous embedding/stylist tie-breaking. The UI calls this a **Style score /100**; it is a ranking signal, not a calibrated probability of user preference.
   - **Full `VENUE_PROFILES` matrix** (`beach`, `hotel`, `rooftop`, `office`, `temple`, `gym`, `club`, `travel`):
     - Fixed `formality_target = v_form` override so `"date at a beach"` gets `formality=2`, light/pastel dresses (`Blue, Pink, White, Cream, Peach`), and `Flip Flops / Sandals / Flats` — NOT black evening lace or heels!
     - Blocked `Tshirts`, `printed`/`checked` tops, `Jeans`, `Sports Shoes`, and ethnic items from Western `hotel` date nights.
     - Blocked `Tshirts`/`Tops`/`Shirts`/`Dresses` from `temple` (`155 Kurtas`, `25 Kurtis`).
     - Removed mislabeled Kaggle `Unisex` female items (e.g., 1 `Heels` record) when `gender == "Men"` → Men Office Footwear = `174/174` pure `Formal Shoes`.
   - **Strong belt–shoe leather match rule:** `-0.35` clash / `+0.18` match for `Belts` & `Wallets` vs `footwear` (fixes Brown loafers + Black belt).
   - **Evening color diversity:** Forces 3 distinct hero colors across Look #1/#2/#3 and prioritizes rich evening tones (`Black, Navy Blue, Maroon, Burgundy, Teal, Olive, Purple`) for `hotel`/`rooftop`/`club`.
   - **Strict budget discipline:** Skips optional accessory if remaining budget `< ₹299` instead of blowing past budget.
   - **Clean prop labeling:** `"Shirt only"`, `"Dress only"`, `"Kurta only"`, etc. (`item_only_note`) + honest collage prop disclaimer banner.
   - **Beach styling pass:** Generic beach prompts resolve to casual; looks prioritize shorts and lightweight tops, beach footwear, and include both a cap and sunglasses. Beach ranking favors coastal neutrals/ocean tones with a restrained warm accent, reserves enough budget for footwear plus sun gear, and filters jeans, belts, wallets, beanies, denim/long-pants mislabeled as shorts, and children's catalogue rows. Women's beach prompts default to separates unless a dress/one-piece is explicitly requested. The API, collage and item-specific swap flow support five numbered products.
   - **Score language:** Flutter and web preview display `Style fit /100`; this ranks catalogue compatibility and styling, not a match percentage or satisfaction probability.
4. **Pinterest Merged Mood Board Collage** built in BOTH `mobile_flutter/lib/screens/mood_board_screen.dart` AND `backend/static/index.html` with `maxWidth: 480`, warm cream `#FAF7F2` collage card, four standard pins or five beach pins, color palette dots, and compact `Shop & Swap` list.
5. **MCA Synopsis v2** complete in `VibeFit_Synopsis_v2.md` & `VibeFit_Synopsis_v2_Printable.html` (only **Project Guide Name** left blank on cover page).

---

## 5. Exact How to Run Right Now
- **Terminal 1 (Backend — already running if not closed):**
  ```bash
  cd "$HOME/Desktop/azmeer project /backend"
  source "../.venv/bin/activate"
  uvicorn main:app --host 0.0.0.0 --port 8000 --reload
  ```
  - Health: `http://localhost:8000/health`
  - API Docs: `http://localhost:8000/docs`
  - Web Preview: `http://localhost:8000/`
- **Terminal 2 (Flutter Web in Chrome):**
  ```bash
  cd "$HOME/Desktop/azmeer project /mobile_flutter"
  flutter run -d chrome
  ```
  - Press **`Shift + R`** for Hot Restart after Dart changes.

---

## 6. Pending Work — Pick Up RIGHT HERE in Codex! (Priority Order)
1. **Optional On-Model Prop Cleanup (Future Polish):**
   - Replace the 360 × 480 catalogue photos with licensed higher-resolution product shots or flat-lay/ghost-mannequin images where available. Upscaling the current files cannot restore garment detail and can invent it.
2. **Retrain / Upgrade Small AI Models (Optional Quality Pass):**
   - Oversample `party` (137 items) and `smart_casual` (330 items) & train `MobileNetV3-Small` for 8–10 epochs to boost `usage_macro_f1` above `0.653`.
   - Fix `temple` mislabeled `Camisoles` (1 item) if it appears in testing.
   - Add a **50-prompt + 50-outfit human evaluation table** for the MCA final report.
3. **Android Build & Device Testing (When User Installs Android Studio):**
   - Download **Android Studio (Mac Intel chip `*-mac.dmg`)** from `https://developer.android.com/studio`.
   - The manifest now includes the internet permission and local HTTP setting. Run `flutter doctor --android-licenses`, then build/test the APK on an emulator or real phone using the Mac Wi-Fi IP in the app's `⚙️` settings dialog.
4. **Final Synopsis PDF & Presentation:**
   - User fills in **Project Guide Name** in `VibeFit_Synopsis_v2_Printable.html`, opens in Chrome → `Print / Save as PDF`.
   - Update metrics/screenshots in the synopsis if HD images or retrained models are added.
5. **Cleanliness Note:** Remember `.venv` lives at the **root** (`azmeer project /.venv`), NOT `backend/.venv`. Also do not remove the trailing space in the parent folder path unless moving the whole workspace carefully.

## 7. Audit Fixes
- Recommendation and swap candidate totals are now constrained to the requested total budget. If fewer than two products fit, the API returns no board instead of an over-budget partial look.
- Pydantic request/response schemas now constrain genders, slots, usages, and board sizes, and reject duplicate swap item IDs.
- The HD image archive was checked against the catalogue and extracted; every local image is a valid `360×480` JPEG.
- Beach requests were checked against the live 5,813-row catalogue for Men and Women: three looks each, with shorts, beach footwear, both a cap and sunglasses, no child or beanie items, and all totals within ₹4,000.
- Venue parsing now corrects a stray `sports` classifier result to the venue default unless the prompt names a sport/activity. The `brunch` hint is ordered ahead of generic `cafe`/`coffee`; smoke checks cover all seven occasion labels and representative venue prompts.
- The compatibility score is not a human preference probability. A small stylist feedback set is still needed before making claims about real-world outfit acceptance; future scoring should be measured against stylist/user pairwise choices.

## 8. Prompt, Training, and Occasion Reference
- [MODEL_AND_OCCASION_RULES.md](MODEL_AND_OCCASION_RULES.md) documents the synthetic prompt set, all three model pipelines, seven occasion classes, venue aliases, 12 venue profiles, generic fallbacks, and the next styling/data priorities.
- `parse_intent()` resolves multiple venue/occasion cues. The profile and `occasion_rules.json` definitions stay separate: named ceremonies such as Holi/Haldi use occasion templates, while venues such as beach, restaurant, campus, and wedding hall use the venue matrix.

## 9. Style relevance and feedback update
- Explicit streetwear/Y2K/Gen Z style wording now affects article-type selection and title-based ranking. Streetwear swaps carry the style label forward and stay within streetwear footwear types. A direct garment request such as “dress for Holi” constrains the occasion template to dresses and suitable footwear.
- A title hygiene rule excludes the anomalous Unisex `Tantra Printed T-shirts` family and child-targeted titles; adult gender-labelled Tantra items remain eligible.
- The app can collect an optional anonymous yes/no look vote. Feedback includes occasion/style/color/budget, style fit, and product IDs only; it does not store the raw prompt or identity. Use enough feedback and holdout evaluation before presenting a satisfaction probability.
- The 5,813-item catalogue is historical (product years 2009–2018, mostly 2011–2012). Current trend coverage, live price, stock, and size availability require a newer licensed product feed.
- `backend/trends.json` powers the text-only Trending now section in web and Flutter. It stores curated style themes, source references, audience, search words, occasion, and dates; the backend builds store search links without fetching products, prices, stock, or images.
