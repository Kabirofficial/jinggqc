from pathlib import Path
import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torchvision import models, transforms
import onnxruntime as ort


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
        onnx_path: str | Path,
        threshold: float = 0.2260,
        img_size: int = 224,
        top_k: int = 1000,
    ):
        self.threshold = threshold
        self.img_size = img_size
        self.top_k = top_k

        self.teacher = TeacherWRN50()
        self.sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self.tfm = transforms.Compose([
            transforms.ToPILImage(),
            transforms.Resize((img_size, img_size)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ])

    @torch.no_grad()
    def inspect(self, img_bgr: np.ndarray) -> dict:
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        overexposed_pct = float((gray >= 250).mean() * 100)
        lighting_warning = overexposed_pct >= 2.0
        x = self.tfm(img_rgb).unsqueeze(0)

        t_feat = self.teacher(x)
        s_np = self.sess.run(None, {"input": x.numpy()})[0]
        s_feat = torch.from_numpy(s_np)

        diff = 1.0 - F.cosine_similarity(s_feat, t_feat, dim=1)
        amap = F.interpolate(
            diff.unsqueeze(1), size=(self.img_size, self.img_size),
            mode="bilinear", align_corners=False
        ).squeeze().numpy()
        amap = cv2.GaussianBlur(amap, (9, 9), 0)

        score = float(np.sort(amap.ravel())[-self.top_k:].mean())
        verdict = "FAIL" if score >= self.threshold else "PASS"

        # Heatmap overlay (normalized relative to threshold for consistent visuals)
        norm = np.clip(amap / (self.threshold * 1.5 + 1e-8), 0, 1)
        heat = cv2.applyColorMap((norm * 255).astype(np.uint8), cv2.COLORMAP_JET)
        base = cv2.resize(img_bgr, (self.img_size, self.img_size))
        overlay = cv2.addWeighted(base, 0.55, heat, 0.45, 0)

        return {
            "verdict": verdict,
            "score": round(score, 4),
            "threshold": round(self.threshold, 4),
            "overexposed_pct": round(overexposed_pct, 2),
            "lighting_warning": lighting_warning,
            "overlay_bgr": overlay,
        }
