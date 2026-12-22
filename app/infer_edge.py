import json
import re
import threading
from pathlib import Path
import cv2
import numpy as np
import onnxruntime as ort

MODEL_PATTERN = re.compile(r"^student_mbv3_(.+)_static_int8\.onnx$")
DEFAULT_THRESHOLD = 0.2407
DEFAULT_TEACHER_ONNX = Path("artifacts/teacher_wrn50_fp32.onnx")
CATEGORY_THRESHOLDS: dict[str, float] = {
    "tile": 0.2407,
    "metal_nut": 0.2722,
    "carpet": 0.1906,
}

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def discover_models(artifacts_dir: str | Path = "artifacts") -> dict[str, Path]:
    base = Path(artifacts_dir)
    if not base.exists():
        return {}
    found: dict[str, Path] = {}
    for p in sorted(base.glob("student_mbv3_*_static_int8.onnx")):
        m = MODEL_PATTERN.match(p.name)
        if m:
            found[m.group(1)] = p
    return found


def load_thresholds(artifacts_dir: str | Path = "artifacts") -> dict[str, float]:
    thresholds = dict(CATEGORY_THRESHOLDS)
    thr_path = Path(artifacts_dir) / "thresholds.json"
    if thr_path.exists():
        try:
            raw = json.loads(thr_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for key, val in raw.items():
                    if isinstance(val, (int, float)):
                        thresholds[str(key)] = float(val)
        except (OSError, json.JSONDecodeError):
            pass
    return thresholds


class JinggQCInspector:
    def __init__(
        self,
        onnx_path: str | Path | None = None,
        teacher_onnx_path: str | Path = DEFAULT_TEACHER_ONNX,
        threshold: float | None = None,
        img_size: int = 224,
        top_k: int = 1000,
        artifacts_dir: str | Path = "artifacts",
        category: str | None = None,
    ):
        self._lock = threading.Lock()
        self.img_size = img_size
        self.top_k = top_k
        self.artifacts_dir = Path(artifacts_dir)
        self.models = discover_models(self.artifacts_dir)

        if category is None:
            if onnx_path is not None:
                m = MODEL_PATTERN.match(Path(onnx_path).name)
                category = m.group(1) if m else "tile"
            elif "tile" in self.models:
                category = "tile"
            elif self.models:
                category = next(iter(self.models))
            else:
                category = "tile"

        resolved_path = Path(onnx_path) if onnx_path is not None else self.models.get(category)
        if resolved_path is None:
            raise FileNotFoundError(f"No static INT8 ONNX model found for category '{category}'")

        teacher_path = Path(teacher_onnx_path)
        if not teacher_path.exists():
            raise FileNotFoundError(f"Teacher ONNX model not found: '{teacher_path}'")

        thresholds = load_thresholds(self.artifacts_dir)
        self.category = category
        self.onnx_path = resolved_path
        self.teacher_onnx_path = teacher_path
        self.threshold = float(
            thresholds.get(category, DEFAULT_THRESHOLD) if threshold is None else threshold
        )

        self.teacher_sess = ort.InferenceSession(
            str(self.teacher_onnx_path), providers=["CPUExecutionProvider"]
        )
        self.teacher_input_name = self.teacher_sess.get_inputs()[0].name

        self.sess = ort.InferenceSession(
            str(self.onnx_path), providers=["CPUExecutionProvider"]
        )
        self.student_input_name = self.sess.get_inputs()[0].name

    def _preprocess(self, img_bgr: np.ndarray) -> np.ndarray:
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        resized = cv2.resize(
            img_rgb, (self.img_size, self.img_size), interpolation=cv2.INTER_LINEAR
        )
        x = resized.astype(np.float32) / 255.0
        x = (x - IMAGENET_MEAN) / IMAGENET_STD
        return np.ascontiguousarray(np.transpose(x, (2, 0, 1))[np.newaxis, ...], dtype=np.float32)

    def list_models(self) -> list[str]:
        self.models = discover_models(self.artifacts_dir)
        names = sorted(self.models.keys())
        if "tile" in names:
            names.remove("tile")
            names.insert(0, "tile")
        return names

    def load_model(self, category: str) -> dict:
        self.models = discover_models(self.artifacts_dir)
        if category not in self.models:
            raise ValueError(f"Unknown model category: {category}")

        new_path = self.models[category]
        new_sess = ort.InferenceSession(str(new_path), providers=["CPUExecutionProvider"])
        new_input_name = new_sess.get_inputs()[0].name
        thresholds = load_thresholds(self.artifacts_dir)
        new_threshold = float(thresholds.get(category, DEFAULT_THRESHOLD))

        with self._lock:
            self.category = category
            self.onnx_path = new_path
            self.sess = new_sess
            self.student_input_name = new_input_name
            self.threshold = new_threshold

        return {
            "category": self.category,
            "threshold": round(self.threshold, 4),
            "onnx_path": str(self.onnx_path),
        }

    def inspect(self, img_bgr: np.ndarray) -> dict:
        with self._lock:
            sess = self.sess
            student_input_name = self.student_input_name
            threshold = self.threshold
            category = self.category

        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        overexposed_pct = float((gray >= 250).mean() * 100)
        lighting_warning = overexposed_pct >= 2.0

        x = self._preprocess(img_bgr)

        t_feat = self.teacher_sess.run(None, {self.teacher_input_name: x})[0]
        s_feat = sess.run(None, {student_input_name: x})[0]

        num = np.sum(s_feat * t_feat, axis=1)
        den = np.linalg.norm(s_feat, axis=1) * np.linalg.norm(t_feat, axis=1)
        cos_sim = num / np.maximum(den, 1e-8)
        diff = (1.0 - cos_sim)[0].astype(np.float32)

        amap = cv2.resize(
            diff, (self.img_size, self.img_size), interpolation=cv2.INTER_LINEAR
        )
        amap = cv2.GaussianBlur(amap, (9, 9), 0)

        score = float(np.sort(amap.ravel())[-self.top_k:].mean())
        verdict = "FAIL" if score >= threshold else "PASS"

        # Heatmap overlay (normalized relative to threshold for consistent visuals)
        norm = np.clip(amap / (threshold * 1.5 + 1e-8), 0, 1)
        heat = cv2.applyColorMap((norm * 255).astype(np.uint8), cv2.COLORMAP_JET)
        base = cv2.resize(img_bgr, (self.img_size, self.img_size))
        overlay = cv2.addWeighted(base, 0.55, heat, 0.45, 0)

        return {
            "category": category,
            "verdict": verdict,
            "score": round(score, 4),
            "threshold": round(threshold, 4),
            "overexposed_pct": round(overexposed_pct, 2),
            "lighting_warning": lighting_warning,
            "overlay_bgr": overlay,
        }
