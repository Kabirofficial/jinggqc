import json
import re
import threading
from pathlib import Path
import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torchvision import models, transforms
import onnxruntime as ort

MODEL_PATTERN = re.compile(r"^student_mbv3_(.+)_static_int8\.onnx$")
DEFAULT_THRESHOLD = 0.2407
CATEGORY_THRESHOLDS: dict[str, float] = {
    "tile": 0.2407,
    "metal_nut": 0.2722,
    "carpet": 0.1906,
}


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


class TeacherWRN50(nn.Module):
    def __init__(self):
        super().__init__()
        backbone = models.wide_resnet50_2(weights=models.Wide_ResNet50_2_Weights.DEFAULT)
        self.stem = nn.Sequential(backbone.conv1, backbone.bn1, backbone.relu, backbone.maxpool)
        self.layer1, self.layer2, self.layer3 = backbone.layer1, backbone.layer2, backbone.layer3
        self.eval()
        for p in self.parameters():
            p.requires_grad = False

    @torch.no_grad()
    def forward(self, x):
        h = self.layer1(self.stem(x))
        f2 = self.layer2(h)
        f3 = self.layer3(f2)
        f3_up = F.interpolate(f3, size=f2.shape[-2:], mode="bilinear", align_corners=False)
        return torch.cat([f2, f3_up], dim=1)


class JinggQCInspector:
    def __init__(
        self,
        onnx_path: str | Path | None = None,
        threshold: float = DEFAULT_THRESHOLD,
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

        self.category = category
        self.onnx_path = resolved_path
        self.threshold = float(threshold)

        self.teacher = TeacherWRN50()
        self.sess = ort.InferenceSession(str(self.onnx_path), providers=["CPUExecutionProvider"])
        self.tfm = transforms.Compose([
            transforms.ToPILImage(),
            transforms.Resize((img_size, img_size)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ])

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
        thresholds = load_thresholds(self.artifacts_dir)
        new_threshold = float(thresholds.get(category, DEFAULT_THRESHOLD))

        with self._lock:
            self.category = category
            self.onnx_path = new_path
            self.sess = new_sess
            self.threshold = new_threshold

        return {
            "category": self.category,
            "threshold": round(self.threshold, 4),
            "onnx_path": str(self.onnx_path),
        }

    @torch.no_grad()
    def inspect(self, img_bgr: np.ndarray) -> dict:
        with self._lock:
            sess = self.sess
            threshold = self.threshold
            category = self.category

        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        overexposed_pct = float((gray >= 250).mean() * 100)
        lighting_warning = overexposed_pct >= 2.0
        x = self.tfm(img_rgb).unsqueeze(0)

        t_feat = self.teacher(x)
        s_np = sess.run(None, {"input": x.numpy()})[0]
        s_feat = torch.from_numpy(s_np)

        diff = 1.0 - F.cosine_similarity(s_feat, t_feat, dim=1)
        amap = F.interpolate(
            diff.unsqueeze(1), size=(self.img_size, self.img_size),
            mode="bilinear", align_corners=False
        ).squeeze().numpy()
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
