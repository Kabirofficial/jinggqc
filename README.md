# JinggQC v2.0

Few-shot visual defect inspection for edge deployment. Training, evaluation, distillation, and ONNX quantization live in `notebooks/`; runtime inference lives in a lightweight `app/` service powered by FastAPI, SQLite, and ONNX Runtime with an EN / GU / HI operator UI.

## What's New in v2.0

- **Multi-Category ONNX Hot-Swapping:** Discovers `artifacts/student_mbv3_*_static_int8.onnx` models (`tile`, `metal_nut`, `carpet`) and hot-swaps the active ONNX Runtime session and calibrated threshold from `artifacts/thresholds.json` via `GET /models` and `POST /models/select`.
- **Shift Analytics & CSV Export:** Live top stats bar (Total, Pass, Fail, Defect %, False Alarms) powered by `GET /stats`, plus one-click CSV download (`GET /export` → `jinggqc_inspections.csv`).
- **Live Webcam Capture:** Browser camera inspection (`Start Camera` / `Capture & Inspect` / `Stop`) via `getUserMedia` alongside file upload.
- **Glare / Overexposure Warning:** Flags frames with `overexposed_pct >= 2.0` (`gray >= 250`) directly in the API response and operator UI.
- **Auto-Threshold Recalibration:** `POST /recalibrate` adjusts the active category's threshold from logged false alarms (`max(current, max_fa * 1.02)` for 1–4 samples, or `max(current, mean + 3 * std)` for ≥ 5 samples).
- **EN / GU / HI Localization:** Minimalist `#050505` / `#CEFB05` / `#FFFFFF` operator UI translated across English, Gujarati (`ગુજરાતી`), and Hindi (`हिन्दी`).

## Verified v2.0 3-Category Benchmark (`k=50`, `top_2pct_mean`)

| Category | Use Case | FP32 AUROC | INT8 AUROC | FAR @ 95% | INT8 Size | Threshold |
| --- | --- | --- | --- | --- | --- | --- |
| `tile` | Morbi ceramics | 99.31% | 99.71% | 0.00% | 0.75 MB | 0.2407 |
| `metal_nut` | Rajkot engineering | 98.09% | 97.95% | 9.09% | 0.75 MB | 0.2722 |
| `carpet` | Surat textiles | 98.92% | 98.72% | 3.57% | 0.75 MB | 0.1906 |
| **Mean / Total** | — | **98.77%** | **98.79%** | **4.22%** | **2.25 MB** | — |

## Locked Runtime Configuration

- **Scoring rule:** `top_2pct_mean` (`top_k=1000` pixels at 224×224)
- **Thresholds config:** `artifacts/thresholds.json` with calibrated fallbacks:
  - `tile`: `0.2407`
  - `metal_nut`: `0.2722`
  - `carpet`: `0.1906`
- **Glare warning:** `overexposed_pct >= 2.0` (`gray >= 250`)
- **Database:** SQLite (`artifacts/inspections.db`, auto-migrates `category` column safely)

## Repository Structure

```text
jingg-qc/
├── app/
│   ├── db.py                 # SQLite logging, schema migration, stats, false-alarm queries
│   ├── infer_edge.py         # Multi-model ONNX Runtime + WRN-50 feature inspection pipeline
│   ├── main.py               # FastAPI v2.0 runtime server
│   └── static/
│       └── index.html        # EN / GU / HI operator web UI (live cam, stats, model switcher)
├── notebooks/
│   ├── 01_data_and_lighting_check.ipynb
│   ├── 02_teacher_baseline.ipynb
│   ├── 03_fewshot_curves.ipynb
│   ├── 04_student_distillation.ipynb
│   ├── 05_edge_export_and_quant.ipynb
│   └── 06_benchmark_and_report.ipynb
├── artifacts/                # Ignored in Git (models, thresholds.json, metrics, inspections.db)
├── configs/
├── data/                     # Ignored in Git (MVTec AD dataset)
├── .gitignore
├── requirements.txt
└── README.md
```

## Quick Start

1. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

2. Ensure the dataset and exported artifacts exist locally:
   - Dataset under `data/mvtec_ad/`
   - Static INT8 ONNX models under `artifacts/` (`student_mbv3_tile_static_int8.onnx`, `student_mbv3_metal_nut_static_int8.onnx`, `student_mbv3_carpet_static_int8.onnx`)
   - Calibrated thresholds at `artifacts/thresholds.json`

3. Start the inspection server:

   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

4. Open `http://127.0.0.1:8000` in your browser.

## API Endpoints

- `GET /` — Serves the EN / GU / HI operator UI (`app/static/index.html`)
- `GET /models` — Lists discovered `student_mbv3_*_static_int8.onnx` categories plus active category and threshold
- `POST /models/select?category=<name>` — Hot-swaps the active ONNX Runtime session and calibrated threshold from `artifacts/thresholds.json`
- `POST /inspect` — Accepts an uploaded image (`file`), runs inference + glare check, logs to SQLite with `category`, and returns `{id, category, verdict, score, threshold, overexposed_pct, lighting_warning, heatmap_b64}`
- `POST /feedback/{log_id}` — Marks an inspection log entry as a false alarm
- `POST /calibrate?new_threshold=<float>` — Manually sets the active runtime threshold
- `POST /recalibrate` — Auto-recalibrates the active category threshold from logged false alarms (`max(current, max_fa * 1.02)`, or `max(current, mean + 3 * std)` when ≥ 5 samples exist)
- `GET /stats` (optional `?category=<name>`) — Returns `{total, pass_count, fail_count, defect_rate_pct, false_alarm_count, active_category, active_threshold}`
- `GET /export` — Streams inspection logs as a downloadable CSV (`jinggqc_inspections.csv`)
