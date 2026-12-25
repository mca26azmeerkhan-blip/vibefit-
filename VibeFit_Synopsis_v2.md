# PROJECT SYNOPSIS — VibeFit
**AI-Powered Cross-Platform Fashion Outfit Recommendation & Mood Board System**
*MCA Mini Project (Updated v2 — Reflects Implemented System & Trained Small AI Models)*

| Field | Details |
| :--- | :--- |
| **Submitted by** | Azmeer Khan |
| **Course** | MCA First Year |
| **Roll Number** | 49 |
| **Class & Division** | DIV: A |
| **Academic Year** | 2026–2027 |
| **Batch** | 2026–2028 |
| **Project Guide Name** | ____________________________ *(Fill before submission)* |

---

## 1. ABSTRACT
**VibeFit** is an AI-powered, cross-platform fashion outfit recommendation and interactive mood board application tailored for **Indian Men and Women**. Users describe their styling need in natural language (for example, *"I need a dress for a date at a beach under ₹4,000"* or *"outfit for a hotel date night"* or *"gym workout wear"*). Unlike single-store shopping sites that list separate products, VibeFit interprets the **occasion, venue, style vibe, gender, preferred color, and INR budget**, selects coordinated items across **Myntra, Flipkart, and Amazon**, and renders **three diverse Pinterest-style merged outfit mood boards** with color palettes, numbered pins, estimated item/total prices, and live store search links.

A standout capability is **Fill-in-the-Blank (FITB) 1-Item Swap**: if a user dislikes one item (e.g., only the shirt or footwear), all other items remain locked while a compact **PyTorch Compatibility MLP** selects the top five best-blending replacements inside the remaining budget. The system runs a modular **three-model Small AI Stack** trained on Google Colab (Tesla T4 GPU): (1) a **`scikit-learn` TF-IDF + Logistic Regression** intent & vibe parser, (2) a fine-tuned **`MobileNetV3-Small`** vision & 128-D visual embedding model (1.1M params, 96.22% slot accuracy), and (3) a **PyTorch Compatibility & FITB MLP** (7,489 params, 94.6% 4-way FITB accuracy), served via **FastAPI** to a **Flutter (Android & Web)** client.

---

## 2. INTRODUCTION
Choosing a well-coordinated outfit requires balancing multiple constraints at once: occasion, venue (e.g., beach sand vs. a five-star hotel), gender, color harmony, pattern clash avoidance, personal style, and budget. Finding all matching pieces on a single e-commerce platform is often difficult — the best shirt may appear on Flipkart while better footwear appears on Myntra and an accessory on Amazon. VibeFit unifies natural-language request understanding, computer-vision feature embeddings, occasion-aware fashion rules, and cross-platform product matching inside one interactive mobile/web mood board experience.

---

## 3. PROBLEM STATEMENT
1. **Fragmented product discovery:** Major shopping platforms display individual items rather than complete, coordinated outfits across multiple stores.
2. **Venue & occasion mismatch:** Generic recommenders often fail on real-world dress codes (e.g., recommending dark evening heels for a beach date, or graphic T-shirts for a hotel dinner).
3. **All-or-nothing recommendations:** Existing apps rarely let users lock pieces they like and swap just **one** disliked item while preserving color harmony, style coherence, and total budget.
4. **Heavyweight AI barrier:** Large vision-language models are costly and slow for student/mobile deployment. There is a strong need for a **lightweight, explainable, multi-model Small AI pipeline** capable of running smoothly on free GPUs and commodity laptops/phones.

---

## 4. AIM AND OBJECTIVES
**Aim:** To design, train, evaluate, and deploy a lightweight AI-powered cross-platform fashion outfit recommendation and interactive mood board application for Indian Men and Women.

**Objectives:**
1. Accept natural-language outfit requests along with explicit gender (`Women` / `Men`), INR budget (`₹1,000–₹15,000`), and optional color preference.
2. Extract `occasion`, `venue`, `style_vibe`, `formality_target`, `preferred_color`, and `budget_inr` using a trained NLP parser plus venue-aware refinement.
3. Extract **128-D visual embeddings** and predict outfit `slot`, `usage`, and `gender` using a fine-tuned **`MobileNetV3-Small`** model.
4. Enforce a **Venue × Occasion × Season × Color Fashion Matrix** (`beach`, `hotel`, `rooftop`, `office`, `temple`, `gym`, `club`, `travel`) to eliminate inappropriate pairings.
5. Score outfit compatibility using a trained **PyTorch MLP** combining visual cosine similarity, HSV color harmony, formality gap, pattern clash detection, and leather-matching heuristics.
6. Present **three diverse merged Pinterest-style mood boards** mixing **Myntra, Flipkart, and Amazon**, displaying item details, color palette swatches, estimated INR totals, and safe direct platform search links.
7. Enable **Fill-in-the-Blank (FITB) 1-Item Swap** to replace any single piece while locking the rest of the look and staying within budget.
8. Provide transparent model evaluation metrics (accuracy, Macro-F1, ROC-AUC, confusion matrix, 4-way FITB accuracy) and allow saving favourite mood boards.

---

## 5. EXISTING SYSTEM vs. PROPOSED SYSTEM

| Aspect | Existing E-Commerce / Basic Apps | Proposed VibeFit AI System |
| :--- | :--- | :--- |
| **Discovery Unit** | Single separate products | 3 complete coordinated outfit mood boards |
| **Store Coverage** | Single platform silo | Cross-platform (**Myntra + Flipkart + Amazon**) |
| **Occasion Awareness** | Basic keyword filter | NLP Intent + **Venue × Occasion × Season Matrix** |
| **AI Recommendation** | Popularity / `if-else` rules | **MobileNetV3-Small** embeddings + **PyTorch Compatibility MLP** |
| **Single-Item Editing** | Manual re-search from scratch | **FITB 1-Item Swap** (locks rest of outfit) |
| **Mood Board UX** | Flat product grid | Merged Pinterest collage + numbered pins + color palette |
| **Deployment** | Desktop web only | **Flutter (Android & Web)** + **FastAPI** backend |

---

## 6. SYSTEM ARCHITECTURE

```mermaid
flowchart LR
    U["User (Flutter Android / Web)"] -->|"Prompt + Gender + INR Budget"| API["FastAPI Backend"]
    API --> M1["Model 1: NLP Intent Parser (TF-IDF + LogisticRegression)"]
    M1 --> VP["Venue × Occasion × Season × Color Guardrails"]
    VP --> DB[("SQLite / Processed Catalogue (5,813 Myntra India Items + 128-D Embeddings)")]
    M2["Model 2: MobileNetV3-Small (Offline T4 GPU Training)"] -->|"128-D Visual Embeddings"| DB
    DB --> M3["Model 3: PyTorch Compatibility & FITB Swap MLP"]
    M3 -->|"3 Cross-Platform Mood Boards + Top-5 Swap Items"| U
    U -.->|"Buy ↗ (Direct Search Link)"| ST["Myntra / Flipkart / Amazon"]
```

---

## 7. PROPOSED METHODOLOGY & IMPLEMENTED SMALL AI STACK

**Workflow:** `Problem Identification → Dataset Curation → Small AI Training (Colab T4) → Stylist Rule Fusion → FastAPI Deployment → Flutter Client → Evaluation & Iteration`

### Dataset & Ethical Cross-Platform Sourcing
- **Image & Attribute Dataset:** `paramaggarwal/fashion-product-images-small` (public Kaggle dataset originally sourced from historical Myntra India listings, 2011–2016; 36,336 clean items filtered to a balanced **5,813-item Men/Women/Unisex subset** across 6 outfit slots and 6 usage classes).
- **No Unsanctioned Scraping:** Live scraping of Amazon, Flipkart, or Myntra violates Terms of Service and breaks under anti-bot challenges. VibeFit uses a curated multi-platform catalogue assigned realistic estimated INR prices and **safe direct platform search URLs** (production upgrade path: official affiliate APIs such as Amazon PA-API 5.0 / Flipkart Affiliate).

### Three-Model Small AI Pipeline (Trained on Google Colab Tesla T4 GPU)
1. **Model 1 — Intent & Vibe Parser (`scikit-learn`):** Auto-generated **4,200** Indian user prompts (covering occasions, venues, styles, colors, and INR budgets like `"under 2k"` / `"₹4000"`). Trained multi-task `TF-IDF (1–2 n-grams)` + `LogisticRegression` classifiers + regex budget/color extraction.
2. **Model 2 — Vision & Visual DNA (`PyTorch MobileNetV3-Small`):** Transfer-learned with 3 multi-task heads (`slot`, `usage`, `gender`) and a normalized **128-D embedding layer**. Total size: **1,109,551 parameters (~4.4 MB FP32)**, exported in both `.pt` and `.onnx`.
3. **Model 3 — Compatibility & FITB Swap Network (`PyTorch MLP`):** Takes a **25-D pairwise feature vector** (embedding cosine similarity, HSV color harmony, hue/value/saturation delta, formality gap, pattern clash flag, season match, hard vibe clash, and one-hot slot-pair encoding). Trained on **24,000 balanced pairs** (12,000 positive + 12,000 hard negatives) with temperature scaling (`T=1.8`) and leather-matching stylist tie-breaking. Total size: **7,489 parameters (34 KB)**.

### Venue × Occasion × Dress-Code Matrix
To prevent real-world fashion failures (such as dark evening dresses on a beach or graphic T-shirts at a hotel date), VibeFit applies explicit venue profiles across `beach`, `hotel`, `rooftop`, `office`, `temple`, `gym`, `club`, and `travel`, plus cleanup of mislabeled Kaggle `Unisex` entries (e.g., removing a mislabeled `Heels` record from Men's office footwear).

---

## 8. EXPERIMENTAL RESULTS & MODEL EVALUATION

| Model | Metric | Result | Notes |
| :--- | :--- | :---: | :--- |
| **Model 1: NLP Parser** | Occasion Accuracy / Macro-F1 | **1.0000 / 1.0000** | Held-out split (bootstrapped synthetic prompts) |
| **Model 1: NLP Parser** | Gender Accuracy / Macro-F1 | **0.8667 / 0.8666** | Mitigated in UI via explicit Women/Men toggle |
| **Model 1: NLP Parser** | Style Accuracy / Macro-F1 | **0.7750 / 0.7756** | Overlapping synonyms (*classy/minimal/bold*) |
| **Model 2: MobileNetV3-Small** | Slot Accuracy / Macro-F1 | **96.22% / 0.9405** | Bottom 98.8%, Footwear 98.4%, Accessory 97.4%, Outerwear 83.3% |
| **Model 2: MobileNetV3-Small** | Gender Accuracy | **90.14%** | 5 epochs on T4 GPU (~1.5 min total) |
| **Model 2: MobileNetV3-Small** | Usage Accuracy / Macro-F1 | **78.90% / 0.6534** | Lower Macro-F1 due to `party` class scarcity (137 items) |
| **Model 3: Compatibility MLP** | Accuracy / F1 / ROC-AUC | **95.29% / 0.9530 / 0.9942** | Evaluated on held-out rule-bootstrapped pairs |
| **Model 3: Compatibility MLP** | **4-Way FITB Swap Accuracy** | **94.60%** | 1 matching piece vs. 3 hard mismatched distractors |

> **Research Integrity & Known Limitations:** High NLP occasion (`1.000`) and compatibility AUC (`0.994`) reflect bootstrapped/synthetic training distributions rather than real-world human stylist variance. Phase 2 evaluation will add a **50-prompt + 50-outfit human user rating study**. The original `-small` images used for training are `60×80` px; the app's display photos have since been upgraded to validated `360×480` px images. On-model photos may still show unincluded styling props (e.g., a model holding a purse); the UI labels the product-only scope.

---

## 9. SYSTEM REQUIREMENTS

### Training Environment (Cloud — Free Tier)
- **Google Colab** with **Tesla T4 GPU**, Python 3.x, PyTorch 2.x, `kagglehub`, `scikit-learn`, `onnx`, `Pillow`, `matplotlib`.

### Development & Serving Environment
- **Operating Systems:** macOS (Intel x64 / Apple Silicon), Windows, or Linux.
- **Hardware:** Core i5 or equivalent; 8 GB RAM minimum; 10 GB free disk space (SDK + images).
- **Backend:** Python 3.9+, **FastAPI**, Uvicorn, PyTorch (CPU inference), `scikit-learn`, `numpy<2`, `pandas`, `Pillow`, `joblib`.
- **Frontend / Mobile:** **Flutter 3.50+ (Dart)** targeting **Web (Chrome)** and **Android** (via Android Studio SDK & Emulator or physical Android device).

---

## 10. MODULES & DATABASE SCHEMA

### Application Modules
1. **User Input & Preference Module:** Women/Men toggle, natural-language prompt, quick vibe chips, INR budget slider, optional color chips, configurable backend server URL.
2. **Intent & Vibe Processing Module:** Model 1 (`TF-IDF + LogisticRegression`) + Indian budget regex + Venue × Occasion resolver.
3. **Visual Feature Extraction Module (Offline):** `MobileNetV3-Small` generating 128-D normalized embeddings for catalogue indexing and future user-photo matching.
4. **Outfit Recommendation & Guardrails Module:** Cross-platform slot selection (`Myntra` / `Flipkart` / `Amazon`), budget cap enforcement, leather-tone harmony, and diversity selection (3 distinct looks).
5. **FITB 1-Item Swap Module:** Locks all non-target slots, computes remaining budget, ranks top-5 replacements via `CompatibilityMLP`, and updates the mood board live.
6. **Pinterest Mood Board Display & Favourites Module:** Merged cream editorial collage with numbered pins (`1–4`), color-palette swatches, item-only prop disclaimer, direct Buy links, and local favourite board storage.
7. **Database / Data Layer (Target Normalized Schema):** `Users`, `User_Preferences`, `Products` (with `platform`, `price_inr`, `buy_url`, `embedding_blob`), `Mood_Boards`, `Mood_Board_Items`, `Wardrobe_Items` *(for user-owned matching in Phase 2)*, and `Feedback` *(user swap/rating logs for continuous learning)*.

---

## 11. SECURITY, PRIVACY & NON-FUNCTIONAL DESIGN
- **Safe External Linking:** External store links use URL-encoded search queries opened in the user's browser; no third-party credentials or scraping tokens are stored.
- **Input Validation:** Request schemas validated strictly via **Pydantic** (`FastAPI`) enforcing budget bounds (`₹500–₹50,000`), outfit count caps, and valid slot identifiers.
- **Authentication Readiness:** Password storage (Phase 2 accounts) will use salted secure hashes (`bcrypt` / `argon2`).
- **Performance:** Lightweight models (< 5 MB combined FP32) enable fast CPU inference (< 200 ms per recommendation or swap request) with zero paid GPU hosting required.

---

## 12. PROJECT TIMELINE & MILESTONES

| Phase | Milestone | Status |
| :--- | :--- | :---: |
| Week 1 | Requirement analysis, dataset selection, synopsis audit | Completed |
| Week 2 | Colab T4 training of all 3 Small AI models + evaluation charts | Completed |
| Week 3 | FastAPI backend, `VENUE_PROFILES` guardrails, real 5,813 image serving | Completed |
| Week 4 | Flutter Pinterest mood board UI (Web verified) & HD image upgrade | Completed |
| Week 5 | Android Studio APK build, real-device testing & human evaluation study | Planned |
| Week 6 | Final report compilation, viva demo & presentation | Planned |

---

## 13. FUTURE SCOPE
- Official affiliate API integration (Amazon PA-API 5.0 / Flipkart Affiliate) for real-time prices, stock, and deep links.
- User wardrobe photo upload using the already-exported **`mobilenetv3_vibefit.onnx`** model for on-device matching.
- Background/model cutout segmentation (`rembg` / `U2Net`) to convert on-model photos into isolated flat-lay mood board stickers.
- Real human-styled compatibility fine-tuning (e.g., **Polyvore Outfits**) and personalized user-feedback ranking.

---

## 14. REFERENCES
1. Howard, A., Sandler, M., Chu, G., et al. (2019). *Searching for MobileNetV3*. IEEE/CVF International Conference on Computer Vision (ICCV), pp. 1314–1324.
2. Vasileva, M. I., Plummer, B. A., Dusad, K., et al. (2018). *Learning Type-Aware Embeddings for Fashion Compatibility* (Polyvore FITB). European Conference on Computer Vision (ECCV), pp. 390–405.
3. Liu, Z., Luo, P., Qiu, S., Wang, X., & Tang, X. (2016). *DeepFashion: Powering Robust Clothes Recognition and Retrieval with Rich Annotations*. IEEE CVPR, pp. 1096–1104.
4. Aggarwal, P. (2019). *Fashion Product Images Dataset (Myntra India)*. Kaggle. https://www.kaggle.com/datasets/paramaggarwal/fashion-product-images-small
5. Paszke, A., et al. (2019). *PyTorch: An Imperative Style, High-Performance Deep Learning Library*. NeurIPS.
6. Pedregosa, F., et al. (2011). *Scikit-learn: Machine Learning in Python*. JMLR, 12, 2825–2830.
7. Ramírez, S. *FastAPI Documentation*. https://fastapi.tiangolo.com/
8. Google. *Flutter Documentation*. https://docs.flutter.dev/
