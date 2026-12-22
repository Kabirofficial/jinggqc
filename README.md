# JinggQC v3.0 — Zero-PyTorch Edge Release

Few-shot visual defect inspection for edge deployment. Training, evaluation, distillation, and ONNX export live in `notebooks/`; the runtime service in `app/` runs purely on **FastAPI + SQLite + ONNX Runtime + OpenCV + NumPy** (no PyTorch or TorchVision at runtime).

## What's New in v3.0

- **Zero-PyTorch Runtime:** Replaces PyTorch `WideResNet-50` with a shared `artifacts/teacher_wrn50_fp32.onnx` session alongside quantized student INT8 ONNX models (`CPUExecutionProvider`).
- **Live Inspection History:** Adds `GET /logs?limit=20` (with `lighting_warning` persisted in SQLite via safe `ALTER TABLE` migration) and a live history table showing the latest 20 parts (time, category, verdict badge, score, glare icon).
- **Auto-Inspect & Hotkey:** Adds an `Off / 1s / 2s / 5s` auto-inspect interval next to Live Camera controls, plus a `Spacebar` hotkey to capture & inspect when the camera is active.
- **One-Command Packaging:** Runtime-only `requirements.txt` (zero PyTorch), Windows launcher `start.bat`, and `python:3.11-slim` `Dockerfile`.
- **Full EN / GU / HI Support:** Preserves the minimalist `#050505` / `#CEFB05` / `#FFFFFF` operator UI with English, Gujarati (`ગુજરાતી`), and Hindi (`हिन्दी`) translations.

## Final Verified v3.0 Benchmarks (`k=50`, `top_2pct_mean`)

| Category | Use Case | Image AUROC | Pixel AUROC | FAR @ 95% | Student INT8 Size | Threshold |
| --- | --- | --- | --- | --- | --- | --- |
| `tile` | Morbi ceramics | 99.71% | 94.16% | 0.00% | 0.75 MB | 0.2407 |
| `metal_nut` | Rajkot engineering | 97.95% | 94.47% | 9.09% | 0.75 MB | 0.2722 |
| `carpet` | Surat textiles | 98.72% | 98.44% | 3.57% | 0.75 MB | 0.1906 |
| **Mean / Total** | — | **98.79%** | **95.69%** | **4.22%** | **2.25 MB** | — |

- **Shared Teacher ONNX:** `artifacts/teacher_wrn50_fp32.onnx` — `94.79 MB` (`0.000021` max abs diff)
- **Zero-PyTorch CPU Latency:** `92.0 ms` median / `122.8 ms` mean

## Locked Runtime Configuration

- **Scoring rule:** `top_2pct_mean` (`np.sort(amap.ravel())[-1000:].mean()` at 224×224)
- **Thresholds config:** `artifacts/thresholds.json` with calibrated fallbacks:
  - `tile`: `0.2407`
  - `metal_nut`: `0.2722`
  - `carpet`: `0.1906`
- **Glare warning:** `overexposed_pct >= 2.0` (`gray >= 250`)
- **Database:** SQLite (`artifacts/inspections.db`, auto-migrates `category` and `lighting_warning` columns safely)

## Repository Structure

```text
jingg-qc/
├── app/
│   ├── db.py                 # SQLite logging, schema migration, stats, recent logs
│   ├── infer_edge.py         # Zero-PyTorch ONNX Runtime + OpenCV + NumPy pipeline
│   ├── main.py               # FastAPI v3.0 runtime server
│   └── static/
│       └── index.html        # EN / GU / HI UI (live cam, auto-inspect, history, stats)
├── notebooks/                # Training, evaluation, distillation & ONNX export
├── artifacts/                # Ignored in Git (teacher + student ONNX, thresholds.json, DB)
├── data/                     # Ignored in Git (MVTec AD dataset)
├── Dockerfile                # Zero-PyTorch python:3.11-slim runtime image
├── start.bat                 # Windows one-click launcher
├── requirements.txt          # Runtime-only dependencies (no torch/torchvision)
├── .gitignore
└── README.md
```

## Quick Start

### Windows (`start.bat`)
Double-click `start.bat` (or run `.\start.bat`), which activates `.venv` (if present), launches `uvicorn app.main:app --host 127.0.0.1 --port 8000`, and opens `http://127.0.0.1:8000`.

### Manual
```bash
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Docker
Ensure `artifacts/` contains `teacher_wrn50_fp32.onnx`, `thresholds.json`, and `student_mbv3_*_static_int8.onnx`:

```bash
docker build -t jinggqc:v3.0 .
docker run --rm -p 8000:8000 -v "%cd%/artifacts:/app/artifacts" jinggqc:v3.0
```
*(On Linux/macOS replace `%cd%` with `$(pwd)`.)*

## API Endpoints

- `GET /` — Serves the EN / GU / HI operator UI (`app/static/index.html`)
- `GET /models` — Lists discovered `student_mbv3_*_static_int8.onnx` categories plus active category and threshold
- `POST /models/select?category=<name>` — Hot-swaps the active student ONNX session and calibrated threshold from `artifacts/thresholds.json`
- `POST /inspect` — Runs zero-PyTorch inference + glare check, logs to SQLite (including `category` and `lighting_warning`), returns `{id, category, verdict, score, threshold, overexposed_pct, lighting_warning, heatmap_b64}`
- `POST /feedback/{log_id}` — Marks an inspection log entry as a false alarm
- `POST /calibrate?new_threshold=<float>` — Manually sets the active runtime threshold
- `POST /recalibrate` — Auto-recalibrates the active category threshold from logged false alarms (`max(current, max_fa * 1.02)`, or `max(current, mean + 3 * std)` when ≥ 5 samples exist)
- `GET /stats` (optional `?category=<name>`) — Returns `{total, pass_count, fail_count, defect_rate_pct, false_alarm_count, active_category, active_threshold}`
- `GET /logs?limit=20` (optional `?category=<name>`) — Returns the latest inspection logs newest-first
- `GET /export` — Streams inspection logs as a downloadable CSV (`jinggqc_inspections.csv`)
