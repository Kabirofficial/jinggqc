import base64
import csv
import io
import json
import tempfile
from pathlib import Path
import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.infer_edge import JinggQCInspector
from app.db import (
    check_db_health,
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
ALLOWED_VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_VIDEO_BYTES = 200 * 1024 * 1024
UPLOAD_CHUNK_BYTES = 1024 * 1024
FRONTEND_DIST = Path("frontend/dist")
API_PREFIXES = (
    "health",
    "models",
    "inspect",
    "feedback",
    "calibrate",
    "recalibrate",
    "stats",
    "logs",
    "export",
    "static",
    "assets",
    "docs",
    "redoc",
    "openapi.json",
)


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


def _encode_jpeg_b64(img_bgr: np.ndarray, size: int = 224, quality: int = 75) -> str:
    if img_bgr.shape[0] != size or img_bgr.shape[1] != size:
        img_bgr = cv2.resize(img_bgr, (size, size), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        return ""
    return base64.b64encode(buf).decode("utf-8")


app = FastAPI(title="JinggQC Edge API", version="4.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if Path("app/static").exists():
    app.mount("/static", StaticFiles(directory="app/static"), name="static")
if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

init_db()
startup_thresholds = load_category_thresholds()
inspector = JinggQCInspector(
    onnx_path="artifacts/student_mbv3_tile_static_int8.onnx",
    teacher_onnx_path="artifacts/teacher_wrn50_fp32.onnx",
    threshold=startup_thresholds.get("tile", DEFAULT_THRESHOLDS["tile"]),
)


def _index_file() -> Path:
    built = FRONTEND_DIST / "index.html"
    if built.exists():
        return built
    return Path("app/static/index.html")


@app.get("/")
def index():
    return FileResponse(_index_file())


@app.get("/health")
def health():
    db_ok = check_db_health()
    teacher_loaded = inspector.teacher_sess is not None
    status = "ok" if (db_ok and teacher_loaded) else "degraded"
    return {
        "status": status,
        "version": "4.0",
        "category": inspector.category,
        "threshold": round(inspector.threshold, 4),
        "teacher_loaded": teacher_loaded,
        "teacher_onnx": str(inspector.teacher_onnx_path),
        "db_ok": db_ok,
        "models_count": len(inspector.list_models()),
    }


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
async def inspect(file: UploadFile = File(...), source: str = Form("upload")):
    data = await file.read()
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Image exceeds max size of {MAX_IMAGE_BYTES // (1024 * 1024)} MB",
        )
    if not data:
        raise HTTPException(status_code=400, detail="Empty image upload")

    img_bgr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img_bgr is None:
        raise HTTPException(status_code=400, detail="Invalid or corrupted image file")

    norm_source = source if source in {"upload", "webcam", "video"} else "upload"
    res = inspector.inspect(img_bgr)
    log_id = log_inspection(
        res["verdict"],
        res["score"],
        res["threshold"],
        category=res["category"],
        lighting_warning=res["lighting_warning"],
        source=norm_source,
    )

    _, buf = cv2.imencode(".jpg", res["overlay_bgr"])
    heatmap_b64 = base64.b64encode(buf).decode("utf-8")
    return {
        "id": log_id,
        "category": res["category"],
        "source": norm_source,
        "verdict": res["verdict"],
        "score": res["score"],
        "threshold": res["threshold"],
        "overexposed_pct": res["overexposed_pct"],
        "lighting_warning": res["lighting_warning"],
        "heatmap_b64": heatmap_b64,
    }


@app.post("/inspect/video")
async def inspect_video(
    file: UploadFile = File(...),
    sample_every_sec: float = Form(1.0),
    max_frames: int = Form(30),
    save_flagged_only: bool = Form(False),
):
    filename = file.filename or "upload.mp4"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported video format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_VIDEO_EXTS))}",
        )

    sample_every = max(0.25, min(float(sample_every_sec), 10.0))
    frame_cap = max(1, min(int(max_frames), 120))

    tmp_path: Path | None = None
    cap: cv2.VideoCapture | None = None
    try:
        total_bytes = 0
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp_path = Path(tmp.name)
            while True:
                chunk = await file.read(UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_VIDEO_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Video exceeds max size of {MAX_VIDEO_BYTES // (1024 * 1024)} MB",
                    )
                tmp.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Empty video upload")

        cap = cv2.VideoCapture(str(tmp_path))
        if not cap.isOpened():
            raise HTTPException(status_code=400, detail="Invalid or corrupted video file")

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if not np.isfinite(fps) or fps <= 0.0 or fps > 240.0:
            fps = 25.0
        total_raw_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        step = max(1, int(round(fps * sample_every)))

        frames_out = []
        pass_count = 0
        fail_count = 0
        glare_count = 0
        scores: list[float] = []
        active_category = inspector.category
        active_threshold = round(inspector.threshold, 4)

        frame_idx = 0
        last_ts = 0.0
        while len(frames_out) < frame_cap:
            grabbed = cap.grab()
            if not grabbed:
                break
            if frame_idx % step == 0:
                ok, frame_bgr = cap.retrieve()
                if ok and frame_bgr is not None:
                    ts_sec = round(frame_idx / fps, 2)
                    last_ts = ts_sec
                    res = inspector.inspect(frame_bgr)
                    active_category = res["category"]
                    active_threshold = res["threshold"]

                    if res["verdict"] == "PASS":
                        pass_count += 1
                    else:
                        fail_count += 1
                    if res["lighting_warning"]:
                        glare_count += 1
                    scores.append(float(res["score"]))

                    should_log = (
                        not save_flagged_only
                        or res["verdict"] == "FAIL"
                        or res["lighting_warning"]
                    )
                    log_id = None
                    if should_log:
                        log_id = log_inspection(
                            res["verdict"],
                            res["score"],
                            res["threshold"],
                            category=res["category"],
                            lighting_warning=res["lighting_warning"],
                            source="video",
                            video_ts_sec=ts_sec,
                        )

                    frames_out.append(
                        {
                            "frame_index": frame_idx,
                            "timestamp_sec": ts_sec,
                            "verdict": res["verdict"],
                            "score": res["score"],
                            "overexposed_pct": res["overexposed_pct"],
                            "lighting_warning": res["lighting_warning"],
                            "log_id": log_id,
                            "thumbnail": _encode_jpeg_b64(frame_bgr, size=224, quality=75),
                            "heatmap_overlay": _encode_jpeg_b64(
                                res["overlay_bgr"], size=224, quality=75
                            ),
                        }
                    )
            frame_idx += 1

        if not frames_out:
            raise HTTPException(
                status_code=400, detail="Could not decode any frames from the uploaded video"
            )

        duration_sec = (
            round(total_raw_frames / fps, 2) if total_raw_frames > 0 else last_ts
        )
        avg_score = round(float(np.mean(scores)), 4) if scores else 0.0

        return {
            "total_frames_sampled": len(frames_out),
            "pass_count": pass_count,
            "fail_count": fail_count,
            "glare_count": glare_count,
            "avg_score": avg_score,
            "duration_sec": duration_sec,
            "sample_every_sec": sample_every,
            "max_frames": frame_cap,
            "save_flagged_only": bool(save_flagged_only),
            "category": active_category,
            "threshold": active_threshold,
            "frames": frames_out,
        }
    finally:
        if cap is not None:
            cap.release()
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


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
def stats(category: str | None = None, source: str | None = None):
    data = get_stats(category=category, source=source)
    data["active_category"] = inspector.category
    data["active_threshold"] = round(inspector.threshold, 4)
    return data


@app.get("/logs")
def logs(limit: int = 20, category: str | None = None, source: str | None = None):
    return {"logs": get_recent_logs(limit=limit, category=category, source=source)}


@app.get("/export")
def export_csv():
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "ts",
            "category",
            "source",
            "video_ts_sec",
            "verdict",
            "score",
            "threshold",
            "false_alarm",
            "lighting_warning",
        ]
    )
    writer.writerows(get_all_logs())
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="jinggqc_inspections.csv"'},
    )


@app.get("/{full_path:path}")
def spa_fallback(full_path: str):
    if full_path.startswith(API_PREFIXES):
        raise HTTPException(status_code=404, detail="Not found")
    if FRONTEND_DIST.exists():
        candidate = (FRONTEND_DIST / full_path).resolve()
        dist_root = FRONTEND_DIST.resolve()
        if str(candidate).startswith(str(dist_root)) and candidate.is_file():
            return FileResponse(candidate)
    return FileResponse(_index_file())
