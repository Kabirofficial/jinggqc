import base64
import csv
import io
import json
from pathlib import Path
import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.infer_edge import JinggQCInspector
from app.db import (
    get_all_logs,
    get_false_alarm_scores,
    get_recent_logs,
    get_stats,
    init_db,
    log_inspection,
    mark_false_alarm,
)

THRESHOLDS_PATH = Path("artifacts/thresholds.json")
DEFAULT_THRESHOLDS = {
    "tile": 0.2407,
    "metal_nut": 0.2722,
    "carpet": 0.1906,
}


def load_category_thresholds() -> dict[str, float]:
    thresholds = dict(DEFAULT_THRESHOLDS)
    if THRESHOLDS_PATH.exists():
        try:
            raw = json.loads(THRESHOLDS_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for key, val in raw.items():
                    if isinstance(val, (int, float)):
                        thresholds[str(key)] = float(val)
        except (OSError, json.JSONDecodeError):
            pass
    return thresholds


app = FastAPI(title="JinggQC Edge API", version="3.0")
app.mount("/static", StaticFiles(directory="app/static"), name="static")

init_db()
startup_thresholds = load_category_thresholds()
inspector = JinggQCInspector(
    onnx_path="artifacts/student_mbv3_tile_static_int8.onnx",
    teacher_onnx_path="artifacts/teacher_wrn50_fp32.onnx",
    threshold=startup_thresholds.get("tile", DEFAULT_THRESHOLDS["tile"]),
)


@app.get("/")
def index():
    return FileResponse("app/static/index.html")


@app.get("/models")
def list_models():
    return {
        "categories": inspector.list_models(),
        "active_category": inspector.category,
        "active_threshold": round(inspector.threshold, 4),
    }


@app.post("/models/select")
def select_model(category: str):
    try:
        info = inspector.load_model(category)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    thresholds = load_category_thresholds()
    inspector.threshold = float(thresholds.get(category, info["threshold"]))
    return {
        "active_category": info["category"],
        "active_threshold": round(inspector.threshold, 4),
        "categories": inspector.list_models(),
    }


@app.post("/inspect")
async def inspect(file: UploadFile = File(...)):
    data = await file.read()
    img_bgr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img_bgr is None:
        raise HTTPException(status_code=400, detail="Invalid image file")

    res = inspector.inspect(img_bgr)
    log_id = log_inspection(
        res["verdict"],
        res["score"],
        res["threshold"],
        category=res["category"],
        lighting_warning=res["lighting_warning"],
    )

    _, buf = cv2.imencode(".jpg", res["overlay_bgr"])
    heatmap_b64 = base64.b64encode(buf).decode("utf-8")
    return {
        "id": log_id,
        "category": res["category"],
        "verdict": res["verdict"],
        "score": res["score"],
        "threshold": res["threshold"],
        "overexposed_pct": res["overexposed_pct"],
        "lighting_warning": res["lighting_warning"],
        "heatmap_b64": heatmap_b64,
    }


@app.post("/feedback/{log_id}")
def feedback(log_id: int):
    mark_false_alarm(log_id)
    return {"status": "logged", "id": log_id}


@app.post("/calibrate")
def calibrate(new_threshold: float):
    inspector.threshold = new_threshold
    return {"threshold": round(inspector.threshold, 4)}


@app.post("/recalibrate")
def recalibrate():
    scores = get_false_alarm_scores(inspector.category)
    current_threshold = float(inspector.threshold)
    if not scores:
        return {
            "category": inspector.category,
            "threshold": round(current_threshold, 4),
            "samples_used": 0,
            "updated": False,
            "method": "none",
        }

    arr = np.asarray(scores, dtype=float)
    if len(arr) >= 5:
        candidate = float(arr.mean() + 3.0 * arr.std())
        method = "mean_plus_3std"
    else:
        candidate = float(arr.max() * 1.02)
        method = "max_fa_x_1.02"

    new_threshold = round(max(current_threshold, candidate), 4)
    inspector.threshold = new_threshold
    return {
        "category": inspector.category,
        "threshold": new_threshold,
        "samples_used": int(len(arr)),
        "updated": True,
        "method": method,
    }


@app.get("/stats")
def stats(category: str | None = None):
    data = get_stats(category=category)
    data["active_category"] = inspector.category
    data["active_threshold"] = round(inspector.threshold, 4)
    return data


@app.get("/logs")
def logs(limit: int = 20, category: str | None = None):
    return {"logs": get_recent_logs(limit=limit, category=category)}


@app.get("/export")
def export_csv():
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["id", "ts", "category", "verdict", "score", "threshold", "false_alarm", "lighting_warning"]
    )
    writer.writerows(get_all_logs())
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="jinggqc_inspections.csv"'},
    )
