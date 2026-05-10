from __future__ import annotations

import random
from functools import lru_cache

import numpy as np

from core.config import CACHE_DIR, LHAND_START, RHAND_START


def _fit_sequence_inside_frame(out: np.ndarray) -> np.ndarray:
    x_min = float(out[:, :, 0].min())
    x_max = float(out[:, :, 0].max())
    y_min = float(out[:, :, 1].min())
    y_max = float(out[:, :, 1].max())

    width = x_max - x_min
    height = y_max - y_min
    if width > 1.0 or height > 1.0:
        scale = min(1.0 / max(width, 1e-6), 1.0 / max(height, 1e-6))
        center = np.array([(x_min + x_max) * 0.5, (y_min + y_max) * 0.5], dtype=np.float32)
        out = (out - center[None, None, :]) * scale + center[None, None, :]
        x_min = float(out[:, :, 0].min())
        x_max = float(out[:, :, 0].max())
        y_min = float(out[:, :, 1].min())
        y_max = float(out[:, :, 1].max())

    dx = 0.0
    dy = 0.0
    if x_min < 0.0:
        dx = -x_min
    elif x_max > 1.0:
        dx = 1.0 - x_max

    if y_min < 0.0:
        dy = -y_min
    elif y_max > 1.0:
        dy = 1.0 - y_max

    out[:, :, 0] += dx
    out[:, :, 1] += dy
    return out


def sequence_distribution_stats(seq: np.ndarray) -> dict[str, float]:
    pose = seq[:, :66].reshape(len(seq), 33, 2)
    lhand = seq[:, LHAND_START:RHAND_START].reshape(len(seq), 21, 2)
    rhand = seq[:, RHAND_START:].reshape(len(seq), 21, 2)
    shoulder_mid = (pose[:, 11, :] + pose[:, 12, :]) / 2.0
    shoulder_w = np.linalg.norm(pose[:, 11, :] - pose[:, 12, :], axis=1)
    hand_energy = (
        np.linalg.norm(np.diff(np.concatenate([lhand, rhand], axis=1), axis=0), axis=2).mean()
        if len(seq) > 1
        else 0.0
    )
    return {
        "T": float(len(seq)),
        "center_x_mean": float(shoulder_mid[:, 0].mean()),
        "center_y_mean": float(shoulder_mid[:, 1].mean()),
        "shoulder_w_mean": float(shoulder_w.mean()),
        "x_std": float(seq[:, 0::2].std()),
        "y_std": float(seq[:, 1::2].std()),
        "hand_energy": float(hand_energy),
    }


@lru_cache(maxsize=4)
def sample_cache_distribution_stats(sample_size: int = 300, seed: int = 42) -> dict[str, float]:
    files = []
    for p in sorted(CACHE_DIR.glob("NIA_SL_SEN*.npy")):
        try:
            arr = np.load(p, mmap_mode="r")
        except Exception:
            continue
        if arr.ndim == 2 and arr.shape[1] == 192:
            files.append(p)
    if not files:
        raise RuntimeError("192-dim 학습 cache를 찾지 못했습니다.")

    rng = random.Random(seed)
    picked = rng.sample(files, k=min(sample_size, len(files)))

    rows = [sequence_distribution_stats(np.load(p)) for p in picked]
    out: dict[str, float] = {}
    for key in rows[0].keys():
        vals = np.array([r[key] for r in rows], dtype=np.float32)
        out[key] = float(vals.mean())
    return out


def align_sequence_to_distribution(seq: np.ndarray, target: dict[str, float]) -> np.ndarray:
    out = seq.copy().reshape(len(seq), -1, 2)
    pose = out[:, :33, :]
    shoulder_mid = (pose[:, 11, :] + pose[:, 12, :]) / 2.0
    seq_center = shoulder_mid.mean(axis=0)
    seq_shoulder_w = np.linalg.norm(pose[:, 11, :] - pose[:, 12, :], axis=1).mean()
    target_center = np.array([target["center_x_mean"], target["center_y_mean"]], dtype=np.float32)
    target_shoulder_w = np.float32(target["shoulder_w_mean"])

    scale = 1.0
    if seq_shoulder_w > 1e-6:
        scale = float(target_shoulder_w / seq_shoulder_w)

    out = (out - seq_center[None, None, :]) * scale + target_center[None, None, :]
    out = np.clip(out, 0.0, 1.0)
    return out.reshape(len(seq), -1).astype(np.float32)


def actual_like_framing_augment(
    seq: np.ndarray,
    *,
    scale_range: tuple[float, float] = (1.10, 1.35),
    shift_x_range: tuple[float, float] = (-0.06, 0.06),
    shift_y_range: tuple[float, float] = (0.02, 0.08),
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    rng = rng or np.random.default_rng()
    out = seq.copy().reshape(len(seq), -1, 2)
    pose = out[:, :33, :]
    shoulder_mid = (pose[:, 11, :] + pose[:, 12, :]) / 2.0
    seq_center = shoulder_mid.mean(axis=0)

    scale = float(rng.uniform(*scale_range))
    dx = float(rng.uniform(*shift_x_range))
    dy = float(rng.uniform(*shift_y_range))
    target_center = np.array([seq_center[0] + dx, seq_center[1] + dy], dtype=np.float32)

    out = (out - seq_center[None, None, :]) * scale + target_center[None, None, :]
    out = _fit_sequence_inside_frame(out)
    out = np.clip(out, 0.0, 1.0)
    return out.reshape(len(seq), -1).astype(np.float32)
