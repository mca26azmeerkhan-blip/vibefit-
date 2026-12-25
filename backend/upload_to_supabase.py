"""Fast, resumable, zero-dependency uploader for VibeFit HD images -> Supabase Storage.

Usage (from project root):
  1. Put your key in .env (already gitignored!):
       SUPABASE_URL=https://iolqdgnscipzqnglmeed.supabase.co
       SUPABASE_BUCKET=vibefit-images
       SUPABASE_SERVICE_ROLE_KEY=your_service_role_or_secret_key
  2. Smoke test 10 images:
       python3 backend/upload_to_supabase.py --limit 10
  3. Upload all 5,813 HD JPEGs (16 parallel threads, resumable):
       python3 backend/upload_to_supabase.py

Never commit .env or paste your service role key into chat!
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IMAGES_DIR = ROOT / "images"
ENV_FILE = ROOT.parent / ".env"
CHECKPOINT_FILE = ROOT / ".supabase_uploaded.json"


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def upload_one(path: Path, base_url: str, bucket: str, key: str, retries: int = 3):
    object_url = f"{base_url}/storage/v1/object/{bucket}/{path.name}"
    data = path.read_bytes()
    headers = {
        "Authorization": f"Bearer {key}",
        "apikey": key,
        "Content-Type": "image/jpeg",
        "x-upsert": "true",
        "cache-control": "31536000",  # 1 year CDN cache saves Supabase egress!
    }
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(object_url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                if 200 <= resp.status < 300:
                    return path.name, True, ""
                return path.name, False, f"HTTP {resp.status}"
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:180]
            if e.code in (401, 403):
                return path.name, False, f"Auth error HTTP {e.code}: {msg}"
            if attempt == retries:
                return path.name, False, f"HTTP {e.code}: {msg}"
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if attempt == retries:
                return path.name, False, str(e)
        time.sleep(0.6 * attempt)
    return path.name, False, "Max retries exceeded"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="Upload only first N pending images (0 = all)")
    parser.add_argument("--workers", type=int, default=16, help="Parallel upload threads")
    parser.add_argument("--reset", action="store_true", help="Ignore checkpoint and re-upload all")
    args = parser.parse_args()
    if args.limit < 0:
        parser.error("--limit cannot be negative")
    if args.workers < 1:
        parser.error("--workers must be at least 1")

    load_dotenv(ENV_FILE)
    base_url = os.getenv("SUPABASE_URL", "https://iolqdgnscipzqnglmeed.supabase.co").rstrip("/")
    bucket = os.getenv("SUPABASE_BUCKET", "vibefit-images").strip()
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()

    if not key or "PASTE_YOUR_SECRET_KEY_HERE" in key:
        print(
            "ERROR: Replace PASTE_YOUR_SECRET_KEY_HERE in .env with your real Supabase secret/service_role key.\n"
            f"File: {ENV_FILE}\n"
            "Find it in Supabase Dashboard -> Project Settings (gear icon) -> API Keys -> Secret key (or service_role).",
            file=sys.stderr,
        )
        sys.exit(1)

    all_jpgs = sorted(IMAGES_DIR.glob("*.jpg"))
    if not all_jpgs:
        print(f"ERROR: No .jpg files found in {IMAGES_DIR}", file=sys.stderr)
        sys.exit(1)

    done = set()
    if CHECKPOINT_FILE.exists() and not args.reset:
        try:
            checkpoint = json.loads(CHECKPOINT_FILE.read_text(encoding="utf-8"))
            if not isinstance(checkpoint, list) or not all(isinstance(name, str) for name in checkpoint):
                raise ValueError("checkpoint must be a JSON list of image filenames")
            done = set(checkpoint)
        except (OSError, ValueError) as exc:
            print(f"ERROR: Cannot read upload checkpoint {CHECKPOINT_FILE}: {exc}", file=sys.stderr)
            sys.exit(1)

    pending = [p for p in all_jpgs if p.name not in done]
    if args.limit > 0:
        pending = pending[: args.limit]

    print(f"Supabase URL : {base_url}")
    print(f"Bucket       : {bucket}")
    print(f"Total JPEGs  : {len(all_jpgs)} | Already uploaded: {len(done)} | Uploading now: {len(pending)}")
    if not pending:
        print("Nothing left to upload!")
        return

    ok_count = 0
    fail_count = 0
    sample_failures = []
    start = time.time()

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(upload_one, p, base_url, bucket, key) for p in pending]
        for idx, fut in enumerate(as_completed(futs), 1):
            fname, ok, err = fut.result()
            if ok:
                ok_count += 1
                done.add(fname)
            else:
                fail_count += 1
                if len(sample_failures) < 5:
                    sample_failures.append(f"{fname}: {err}")
                if "Auth error" in err and fail_count >= 3:
                    print("ABORTING: repeated auth error. Check SUPABASE_SERVICE_ROLE_KEY and bucket name.", file=sys.stderr)
                    break
            if idx % 200 == 0 or idx == len(pending):
                elapsed = time.time() - start
                CHECKPOINT_FILE.write_text(json.dumps(sorted(done)), encoding="utf-8")
                print(f"  [{idx:4d}/{len(pending)}] ok={ok_count} fail={fail_count} ({elapsed:.1f}s)")

    CHECKPOINT_FILE.write_text(json.dumps(sorted(done)), encoding="utf-8")
    public_sample = f"{base_url}/storage/v1/object/public/{bucket}/{all_jpgs[0].name}"
    print(f"\nDONE! Uploaded={ok_count}, Failed={fail_count}, Total tracked={len(done)}/{len(all_jpgs)}")
    print(f"Sample public CDN URL (open in browser to verify bucket is Public):\n  {public_sample}")
    print(f"\nTo switch VibeFit API to Supabase CDN URLs, add to .env:\n  SUPABASE_IMAGE_BASE_URL={base_url}/storage/v1/object/public/{bucket}")
    if sample_failures:
        print("\nSample errors:")
        for s in sample_failures:
            print("  -", s)


if __name__ == "__main__":
    main()
