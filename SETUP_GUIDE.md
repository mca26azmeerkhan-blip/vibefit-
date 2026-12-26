# VibeFit AI — Setup & Run Guide

## 1. Restore the trained backend bundle

From the project root (the folder name ends with a space):

```bash
cd "$HOME/Desktop/azmeer project "
unzip -o vibefit_bundle.zip -d backend/vibefit_bundle
```

The repository already has the root `.venv`; use it instead of creating a second environment under `backend/`.

For the complete prompt templates, model-training explanation, current occasion/venue rules, and proposed rule backlog, see [MODEL_AND_OCCASION_RULES.md](MODEL_AND_OCCASION_RULES.md).

## 2. Occasion-specific styling

The backend loads `backend/occasion_rules.json` at startup. Its defaults cover
funerals (including Christian funerals), Haldi, Holi, Mehendi, Gurdwara/mosque
visits, convocations, court appearances, and hospital visits. Barbecue/cookout
requests use a separate casual outfit template. These are flexible styling
defaults, not fixed cultural requirements. Edit the JSON to tune the palettes
and restart FastAPI to load changes. Requests without a recognizable occasion
return a message asking for one instead of guessing. You can request a specific
number of looks in the prompt (1–5), for example, “I need 2 outfits for Holi”;
the default is 3.

Run the focused integration tests from the project root:

```bash
cd backend && ../.venv/bin/python -m unittest -v test_occasion_rules
```

## 2b. Image source mode (Local vs Supabase CDN)

- `IMAGE_SOURCE=auto` (default): serves local `backend/images/{id}.jpg` when present, otherwise uses `SUPABASE_IMAGE_BASE_URL`.
- `IMAGE_SOURCE=supabase`: forces Supabase public CDN URLs for every product (ideal for deployed APIs / Android APKs).
- `IMAGE_SOURCE=local`: forces local FastAPI `/api/image/{id}` URLs (ideal for offline demos).

## 3. Product photos (GitHub assets + optional Supabase CDN)

All **5,813 HD catalogue images** (`360 × 480` JPEGs) are tracked in `backend/images/` and included when you clone the repository. The archive `vibefit_hd_images.zip` is not committed; it exceeds GitHub's 100 MB per-file limit.

- **Optional Supabase CDN:** Create `.env` in the project root (already gitignored) with:
  ```env
  SUPABASE_URL=https://iolqdgnscipzqnglmeed.supabase.co
  SUPABASE_BUCKET=vibefit-images
  SUPABASE_SERVICE_ROLE_KEY=PASTE_YOUR_SECRET_KEY_HERE
  SUPABASE_IMAGE_BASE_URL=https://iolqdgnscipzqnglmeed.supabase.co/storage/v1/object/public/vibefit-images
  ```
- Make the `vibefit-images` bucket public so browsers can load the CDN URLs.
- **Upload / resume images to Supabase:** `python3 backend/upload_to_supabase.py`. The uploader reads the key from `.env` and records progress in an ignored checkpoint file.
- **Local vs Supabase image serving:** Set `IMAGE_SOURCE=supabase` to force Supabase public CDN URLs, `IMAGE_SOURCE=local` to force FastAPI `/api/image/{id}`, or `IMAGE_SOURCE=auto` (default) to use local files when present and fall back to Supabase.

To regenerate the images later, run all cells in [VibeFit_Upgrade_HD_Images.ipynb](VibeFit_Upgrade_HD_Images.ipynb) in Google Colab and upload `backend/vibefit_bundle/data/catalogue_processed.csv` when asked. The notebook checks the catalogue IDs, uses the full Kaggle dataset when the CDN index is unavailable, and only downloads an archive after all images pass validation.

If you regenerate the archive, move it into the project root and extract it over the existing images:

```bash
cd "$HOME/Desktop/azmeer project "
unzip -o vibefit_hd_images.zip -d backend/images
```

The image upgrade changes the photos displayed by the app. It does not retrain the vision model or regenerate its embeddings.

## 4. Start the FastAPI backend

```bash
cd "$HOME/Desktop/azmeer project "
source .venv/bin/activate
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Open `http://localhost:8000/health` for backend status or `http://localhost:8000/docs` for the API documentation.

## 5. Run the Flutter web app

Flutter and the web/Android project scaffolding are already present. Do not run `flutter create` again over the existing app.

```bash
cd "$HOME/Desktop/azmeer project /mobile_flutter"
flutter pub get
flutter run -d chrome
```

The web app connects to `http://localhost:8000` by default.

## 6. Android setup when the SDK is installed

Android Studio and the Android SDK are not installed yet. On this Intel Mac, install a compatible Android Studio release from the official Android developer site, then accept the SDK licenses:

```bash
flutter doctor --android-licenses
flutter doctor
```

The emulator API URL is `http://10.0.2.2:8000`. For a physical phone on the same Wi-Fi, enter the Mac's LAN address in the app's server settings and allow local HTTP traffic in the Android manifest for development.
