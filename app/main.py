import base64
import cv2
import numpy as np
from fastapi import FastAPI, File, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.infer_edge import JinggQCInspector
from app.db import init_db, log_inspection, mark_false_alarm

app = FastAPI(title="JinggQC Edge API")
app.mount("/static", StaticFiles(directory="app/static"), name="static")

init_db()
inspector = JinggQCInspector(
    onnx_path="artifacts/student_mbv3_tile_static_int8.onnx",
    threshold=0.2260,
)


@app.get("/")
def index():
    return FileResponse("app/static/index.html")


@app.post("/inspect")
async def inspect(file: UploadFile = File(...)):
    data = await file.read()
    img_bgr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    res = inspector.inspect(img_bgr)
    log_id = log_inspection(res["verdict"], res["score"], res["threshold"])

    _, buf = cv2.imencode(".jpg", res["overlay_bgr"])
    heatmap_b64 = base64.b64encode(buf).decode("utf-8")
    return {
        "id": log_id,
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
