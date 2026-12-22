# JinggQC v4.0 — Zero-PyTorch Edge Inspection & Video Test Mode

Few-shot visual defect inspection for edge deployment. Training, evaluation, distillation, and ONNX export live in `notebooks/`; the runtime service in `app/` runs purely on **FastAPI + SQLite + ONNX Runtime + OpenCV + NumPy** (no PyTorch, TensorFlow, or Celery), paired with a minimalist **React + Vite + Tailwind CSS** operator UI (`#050505` / `#CEFB05`).

## What's New in v4.0

- **Video Upload Frame-Capture Test Mode (`POST /inspect/video`):** Upload `.mp4`, `.avi`, `.mov`, `.mkv`, or `.webm` clips, configure `sample_every_sec` (`0.25–10.0`), `max_frames` (`1–120`), and optional `save_flagged_only`, and review KPI summaries, filter chips (`All` / `FAIL` / `GLARE`), clickable frame gallery with heatmap toggle, and per-frame False Alarm logging.
- **React + Vite + Tailwind Operator UI (`frontend/`):** Modular `.jsx` SPA with three tabs (`Inspect`, `Video Test`, `History & Stats`), drag-and-drop image/video uploads, side-by-side original + heatmap overlay, score bar vs threshold, backend health indicator, and full **EN / GU (`ગુજરાતી`) / HI (`हिन्दी`)** localization.
- **Backend Hardening:** Added `GET /health`, Vite dev CORS (`localhost:5173` / `127.0.0.1:5173`), HTTP 400/413 validation errors, `source` (`upload` / `webcam` / `video`) & `video_ts_sec` SQLite migration, `category` + `source` filters on `GET /logs` & `GET /stats`, and `glare_warnings` + `by_verdict` analytics.
- **Multi-Stage Docker & Dev Launchers:** `start.bat` auto-builds `frontend/dist` if missing and launches the app; `start_dev.bat` runs FastAPI (`:8000`) + Vite (`:5173`) side by side; `Dockerfile` builds `frontend/dist` in `node:20-slim` and ships a zero-PyTorch `python:3.11-slim` runtime.

## Final Verified Benchmarks (`k=50`, `top_2pct_mean`)

| Category | Use Case | Image AUROC | Pixel AUROC | FAR @ 95% | Student INT8 Size | Threshold |
| --- | --- | --- | --- | --- | --- | --- |
| `tile` | Morbi ceramics | 99.71% | 94.16% | 0.00% | 0.75 MB | 0.2407 |
| `metal_nut` | Rajkot engineering | 97.95% | 94.47% | 9.09% | 0.75 MB | 0.2722 |
| `carpet` | Surat textiles | 98.72% | 98.44% | 3.57% | 0.75 MB | 0.1906 |
| **Mean / Total** | — | **98.79%** | **95.69%** | **4.22%** | **2.25 MB** | — |

- **Shared Teacher ONNX:** `artifacts/teacher_wrn50_fp32.onnx` — `94.79 MB` (`0.000021` max abs diff)
- **Zero-PyTorch CPU Latency:** `92.0 ms` median / `122.8 ms` mean

## Locked Runtime Configuration

- **Scoring rule:** `top_2pct_mean` cosine discrepancy with `9x9` Gaussian blur (`top_k=1000` at 224×224)
- **Thresholds config:** `artifacts/thresholds.json` with calibrated fallbacks:
  - `tile`: `0.2407`
  - `metal_nut`: `0.2722`
  - `carpet`: `0.1906`
- **Glare warning:** `overexposed_pct >= 2.0` (`gray >= 250`)
- **Database:** SQLite (`artifacts/inspections.db`, auto-migrates `category`, `lighting_warning`, `source`, `video_ts_sec`)

## Repository Structure

```text
jingg-qc/
├── app/
│   ├── db.py                 # SQLite logging, safe migrations, stats, filtered logs
│   ├── infer_edge.py         # Zero-PyTorch ONNX Runtime + OpenCV + NumPy pipeline
│   ├── main.py               # FastAPI v4.0 API + video test mode + SPA serving
│   └── static/index.html     # Legacy fallback UI
├── frontend/                 # React + Vite (.jsx) + Tailwind CSS v4.0 UI
│   ├── src/
│   │   ├── components/       # Navbar, ImageWebcamPanel, VideoTestPanel, HistoryStatsPanel
│   │   ├── api.js
│   │   ├── i18n.js           # EN / GU / HI translations
│   │   └── App.jsx
│   ├── vite.config.js
│   └── package.json
├── notebooks/                # Training, evaluation, distillation & ONNX export
├── artifacts/                # Ignored in Git (teacher + student ONNX, thresholds.json, DB)
├── data/                     # Ignored in Git (MVTec AD dataset)
├── Dockerfile                # Multi-stage node:20-slim + python:3.11-slim build
├── start.bat                 # Windows production launcher (auto-builds frontend/dist)
├── start_dev.bat             # Windows dev launcher (FastAPI :8000 + Vite :5173)
├── requirements.txt          # Runtime-only Python dependencies (zero PyTorch)
├── .gitignore
└── README.md
```

## Quick Start

### Windows (`start.bat` — Production)
Double-click `start.bat` (or run `.\start.bat`). It activates `.venv` if present, builds `frontend/dist` if missing, starts `uvicorn app.main:app --host 127.0.0.1 --port 8000`, and opens `http://127.0.0.1:8000`.

### Windows (`start_dev.bat` — UI Development)
Run `.\start_dev.bat` to open FastAPI (`:8000`) and Vite HMR (`:5173`) in separate windows with automatic API proxying.

### Manual Build & Run
```bash
pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Docker (Multi-Stage)
Ensure `artifacts/` contains `teacher_wrn50_fp32.onnx`, `thresholds.json`, and `student_mbv3_*_static_int8.onnx`:

```bash
docker build -t jinggqc:v4.0 .
docker run --rm -p 8000:8000 -v "%cd%/artifacts:/app/artifacts" jinggqc:v4.0
```
*(On Linux/macOS replace `%cd%` with `$(pwd)`.)*

## API Endpoints

- `GET /health` — Active category, threshold, teacher ONNX status, DB status, and model count
- `GET /models` — Lists discovered `student_mbv3_*_static_int8.onnx` categories plus active category and threshold
- `POST /models/select?category=<name>` — Hot-swaps the active student ONNX session and threshold from `artifacts/thresholds.json`
- `POST /inspect` — Multipart image upload (`file`, optional `source=upload|webcam|video`), returns verdict, score, threshold, glare flags, `log_id`, and base64 heatmap
- `POST /inspect/video` — Multipart video upload (`.mp4`, `.avi`, `.mov`, `.mkv`, `.webm`) with `sample_every_sec`, `max_frames`, and `save_flagged_only`; returns KPI summary and frame gallery with base64 thumbnails & heatmaps
- `POST /feedback/{log_id}` — Marks an inspection log entry as a false alarm
- `POST /calibrate?new_threshold=<float>` — Manually sets the active runtime threshold
- `POST /recalibrate` — Auto-recalibrates the active category threshold from logged false alarms
- `GET /stats` (optional `?category=&source=`) — Returns totals, `pass_count`, `fail_count`, `defect_rate_pct`, `false_alarm_count`, `glare_warnings`, `by_verdict`, active category & threshold
- `GET /logs` (optional `?limit=20&category=&source=`) — Returns newest-first inspection logs
- `GET /export` — Streams inspection logs as `jinggqc_inspections.csv` (including `source`, `video_ts_sec`, `lighting_warning`)
