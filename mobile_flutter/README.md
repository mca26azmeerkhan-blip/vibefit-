# VibeFit AI Flutter client

The Flutter app talks to the FastAPI backend for outfit recommendations, product images, and one-item swaps.

## Run on Chrome

Start the backend from the workspace root in one terminal:

```bash
source .venv/bin/activate
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

In another terminal, run the Flutter client:

```bash
cd mobile_flutter
flutter pub get
flutter run -d chrome
```

Chrome uses `http://localhost:8000` by default. The gear button changes the API base URL for another device or server.

## Android connection

- Android emulator: `http://10.0.2.2:8000`
- Physical phone on the same Wi-Fi: use the Mac's LAN IP, such as `http://192.168.1.10:8000`, in server settings.

The Android manifest allows internet access and cleartext HTTP for local development. Use HTTPS before exposing a production backend.
