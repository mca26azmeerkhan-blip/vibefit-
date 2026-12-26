"""Image embedding helpers matching the trained VibeFit MobileNetV3 model."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

import numpy as np
import torch
import torch.nn as nn
from PIL import Image, ImageOps
from torchvision import models, transforms


class VibeFitMobileNet(nn.Module):
    """Architecture used by VibeFit_Colab_Train_All_Models.ipynb."""

    def __init__(self, n_slots: int, n_usages: int, n_genders: int, emb_dim: int = 128):
        super().__init__()
        backbone = models.mobilenet_v3_small(weights=None)
        self.features = backbone.features
        self.avgpool = backbone.avgpool
        self.embed_proj = nn.Sequential(
            nn.Linear(576, 256),
            nn.Hardswish(),
            nn.Dropout(0.2),
            nn.Linear(256, emb_dim),
        )
        self.slot_head = nn.Linear(emb_dim, n_slots)
        self.usage_head = nn.Linear(emb_dim, n_usages)
        self.gender_head = nn.Linear(emb_dim, n_genders)

    def forward(self, images: torch.Tensor):
        hidden = self.avgpool(self.features(images)).flatten(1)
        embedding = self.embed_proj(hidden)
        embedding = torch.nn.functional.normalize(embedding, p=2, dim=1)
        return (
            embedding,
            self.slot_head(embedding),
            self.usage_head(embedding),
            self.gender_head(embedding),
        )


def load_vision_encoder(bundle_dir: Path, device: str = "cpu"):
    labels_path = bundle_dir / "models" / "vision_label_maps.json"
    weights_path = bundle_dir / "models" / "mobilenetv3_vibefit.pt"
    labels = json.loads(labels_path.read_text(encoding="utf-8"))
    model = VibeFitMobileNet(
        len(labels["slot_classes"]),
        len(labels["usage_classes"]),
        len(labels["gender_classes"]),
        int(labels["emb_dim"]),
    )
    state = torch.load(weights_path, map_location=device, weights_only=True)
    model.load_state_dict(state)
    model.eval().to(device)

    size = int(labels["img_size"])
    transform = transforms.Compose(
        [
            transforms.Resize((size, size)),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ]
    )
    return model, transform, labels


def encode_images(model, transform, paths: Iterable[Path], device: str = "cpu") -> np.ndarray:
    vectors = []
    batch = []

    def encode_batch(items):
        tensor = torch.stack(items).to(device)
        return model(tensor)[0].cpu().numpy().astype(np.float32, copy=False)

    with torch.inference_mode():
        for path in paths:
            with Image.open(path) as opened:
                image = ImageOps.exif_transpose(opened).convert("RGBA")
                background = Image.new("RGBA", image.size, "white")
                image = Image.alpha_composite(background, image).convert("RGB")
                batch.append(transform(image))
            if len(batch) == 32:
                vectors.append(encode_batch(batch))
                batch = []
        if batch:
            vectors.append(encode_batch(batch))
    if not vectors:
        return np.empty((0, 128), dtype=np.float32)
    return np.concatenate(vectors, axis=0).astype(np.float32, copy=False)
