# JinggQC v1.0

Few-shot visual defect inspection for edge deployment. Training, evaluation, distillation, and ONNX quantization live in `notebooks/`; runtime inference lives in a lightweight `app/` service powered by FastAPI, SQLite, and ONNX Runtime with an EN / GU / HI operator UI.

## Verified Results — MVTec AD (`tile`, v1.0)

| Model | Size | AUROC | FAR @ 95% | Latency | Threshold |
| --- | --- | --- | --- | --- | --- |
| Teacher (`WRN-50`, `k=50` bank) | 22.97 MB bank | 100.00% | 0.00% | 83.1 ms/img (full 10% bank) | 14.721 |
| Student PyTorch (`MobileNetV3-Small` + asymmetric 1x1 projection head) | 2.36 MB | 99.53% (`top_2pct_mean`) | 0.00% | 41.2 ms/img | — |
| Student FP32 ONNX | ~2.36 MB | 99.53% | 0.00% | 4.37 ms p50 / 6.17 ms p95 | 0.2169 |
| Student Static INT8 ONNX (QDQ) | 0.75 MB | 99.42% | 0.00% | 4.25 ms p50 / 5.81 ms p95 | 0.2260 |

**Few-shot teacher curve (3 seeds each, all 0.00% FAR @ 95%):**
- `k=10`: 99.93% ± 0.13%
- `k=25`: 99.99% ± 0.02%
- `k=50`: 100.00%
- `k=100`: 100.00%

## Locked v1.0 Runtime Configuration

- **Model artifact:** `artifacts/student_mbv3_tile_static_int8.onnx` (0.75 MB, QDQ INT8)
- **Scoring rule:** `top_2pct_mean` (`top_k=1000` pixels at 224×224)
- **Default threshold:** `0.2260`
- **Database:** SQLite (`artifacts/inspections.db`)
- **Operator UI:** Minimalist high-contrast theme (`#050505` / `#CEFB05` / `#FFFFFF`) with English (`en`), Gujarati (`gu`), and Hindi (`hi`) switching

## Repository Structure

```text
jingg-qc/
├── app/
│   ├── db.py                 # SQLite logging (inspections & false-alarm flags)
│   ├── infer_edge.py         # ONNX Runtime + WRN-50 feature inspection pipeline
│   ├── main.py               # FastAPI runtime server
│   └── static/
│       └── index.html        # EN / GU / HI operator web UI
├── notebooks/
│   ├── 01_data_and_lighting_check.ipynb
│   ├── 02_teacher_baseline.ipynb
│   ├── 03_fewshot_curves.ipynb
│   ├── 04_student_distillation.ipynb
│   └── 05_edge_export_and_quant.ipynb
├── artifacts/                # Ignored in Git (models, metrics, inspections.db)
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

2. Ensure the dataset and exported artifact exist locally:
   - Dataset under `data/mvtec_ad/`
   - Quantized student model at `artifacts/student_mbv3_tile_static_int8.onnx` (produced by `notebooks/05_edge_export_and_quant.ipynb`)

3. Start the inspection server:

   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

4. Open `http://127.0.0.1:8000` in your browser.

## API Endpoints

- `GET /` — Serves the EN / GU / HI operator UI (`app/static/index.html`)
- `POST /inspect` — Accepts an uploaded image (`file`), runs inference, logs the result to SQLite, and returns `{id, verdict, score, threshold, heatmap_b64}`
- `POST /feedback/{log_id}` — Marks an inspection log entry as a false alarm
- `POST /calibrate?new_threshold=<float>` — Updates the active runtime threshold
