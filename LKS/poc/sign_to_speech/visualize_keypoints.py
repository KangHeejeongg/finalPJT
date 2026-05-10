"""
Keypoint Pipeline Visualization Tool

Compares three keypoint pipelines across 10+ samples:
  Blue   = AIHUB cache (training data, 134-dim, shoulder-normalized -- OLD format)
  Orange = Current inference: MediaPipe -> OpenPose + normalize (134-dim -- shows mirroring bug)
  Green  = Native MediaPipe: raw [0,1], no conversion, no normalization (150-dim -- NEW)

Five views:
  1. Skeleton overlay on video frames (3-column: original | native | openpose-converted)
  2. AIHUB cache distribution (old normalized format, for reference)
  3. Distribution comparison -- KEY VIEW (different y-scales: old=normalized, new=raw[0,1])
  4. RWrist temporal trajectory comparison
  5. Per-sample std heatmap (AIHUB normalized vs Native raw)

Usage:
    python -m poc.sign_to_speech.visualize_keypoints
    python -m poc.sign_to_speech.visualize_keypoints --n_samples 20
    python -m poc.sign_to_speech.visualize_keypoints --no_video  # skip video ZIP
"""
from __future__ import annotations

import argparse
import csv
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    TRAIN_CSV,
    FACE_SELECTED_MP_IDX, FACE_START, LHAND_START, RHAND_START, get_sentence_video_zips,
    CACHE_DIR, OUTPUTS_DIR,
)
from core.data_utils.mediapipe_converter import mediapipe_to_frame as _mp_to_openpose
from core.data_utils.signer_keypoints_loader import load_signer_keypoints_json


def _normalize_134(seq: np.ndarray) -> np.ndarray:
    """Old OpenPose 134-dim normalization (comparison only, not used in new pipeline)."""
    T = len(seq)
    pose_xy    = seq[:, :50].reshape(T, 25, 2)
    r_shoulder = pose_xy[:, 2, :].copy()   # OpenPose[2] RShoulder
    l_shoulder = pose_xy[:, 5, :].copy()   # OpenPose[5] LShoulder
    center = (r_shoulder + l_shoulder) / 2
    width  = np.linalg.norm(r_shoulder - l_shoulder, axis=1, keepdims=True).clip(min=1e-6)
    out = seq.copy().reshape(T, 67, 2)
    out[:, :, 0] = (out[:, :, 0] - center[:, 0:1]) / width
    out[:, :, 1] = (out[:, :, 1] - center[:, 1:2]) / width
    return out.reshape(T, 134)


# ── MediaPipe import ──────────────────────────────────────────────────────────
try:
    import mediapipe as mp
    _Holistic = mp.solutions.holistic.Holistic
    _POSE_CONNECTIONS = list(mp.solutions.pose.POSE_CONNECTIONS)
    _HAND_CONNECTIONS = list(mp.solutions.hands.HAND_CONNECTIONS)
except AttributeError:
    import mediapipe.solutions.holistic as _h
    import mediapipe.solutions.pose as _p
    import mediapipe.solutions.hands as _hh
    _Holistic = _h.Holistic
    _POSE_CONNECTIONS = list(_p.POSE_CONNECTIONS)
    _HAND_CONNECTIONS = list(_hh.HAND_CONNECTIONS)

# ── OpenPose 25pt skeleton connections ───────────────────────────────────────
_OP_CONNECTIONS = [
    (0,1),(1,2),(2,3),(3,4),(1,5),(5,6),(6,7),
    (1,8),(8,9),(9,10),(10,11),(8,12),(12,13),(13,14),
    (0,15),(0,16),(15,17),(16,18),
]

_OP_TO_MP_POSE = {
    0: 0,
    2: 12, 3: 14, 4: 16,
    5: 11, 6: 13, 7: 15,
    9: 24, 10: 26, 11: 28,
    12: 23, 13: 25, 14: 27,
    15: 5, 16: 2, 17: 8, 18: 7,
    19: 31, 20: 17, 21: 29,
    22: 32, 23: 18, 24: 30,
}
_MAL_MP_POSE_CONNECTIONS = [
    (_OP_TO_MP_POSE[i], _OP_TO_MP_POSE[j])
    for i, j in _OP_CONNECTIONS
    if i in _OP_TO_MP_POSE and j in _OP_TO_MP_POSE
]

# ── Key joints for analysis ──────────────────────────────────────────────────
# Each entry: joint_name -> (openpose_25pt_idx, mediapipe_33pt_idx)
_KEY_JOINTS: dict[str, tuple[int, int]] = {
    "Nose":       (0,  0),
    "RShoulder":  (2,  12),
    "RElbow":     (3,  14),
    "RWrist":     (4,  16),
    "LShoulder":  (5,  11),
    "LElbow":     (6,  13),
    "LWrist":     (7,  15),
}
_JOINT_NAMES = list(_KEY_JOINTS.keys())


# ── MediaPipe result -> vectors ───────────────────────────────────────────────
def _lm_to_dict(lm) -> dict:
    return {"x": lm.x, "y": lm.y, "z": getattr(lm, "z", 0.0),
            "visibility": getattr(lm, "visibility", 0.0)}


def _results_to_mp_data(results) -> dict:
    return {
        "poseLandmarks":      [_lm_to_dict(lm) for lm in results.pose_landmarks.landmark]
                              if results.pose_landmarks else [],
        "leftHandLandmarks":  [_lm_to_dict(lm) for lm in results.left_hand_landmarks.landmark]
                              if results.left_hand_landmarks else [],
        "rightHandLandmarks": [_lm_to_dict(lm) for lm in results.right_hand_landmarks.landmark]
                              if results.right_hand_landmarks else [],
    }


def _frame_to_native(results) -> np.ndarray:
    """MediaPipe Holistic result -> native float32 with face subset."""
    pose_xy  = np.zeros((33, 2), dtype=np.float32)
    face_xy  = np.zeros((len(FACE_SELECTED_MP_IDX), 2), dtype=np.float32)
    lhand_xy = np.zeros((21, 2), dtype=np.float32)
    rhand_xy = np.zeros((21, 2), dtype=np.float32)
    if results.pose_landmarks:
        for i, lm in enumerate(results.pose_landmarks.landmark):
            pose_xy[i] = [lm.x, lm.y]
    if results.face_landmarks:
        for out_idx, mp_idx in enumerate(FACE_SELECTED_MP_IDX):
            lm = results.face_landmarks.landmark[mp_idx]
            face_xy[out_idx] = [lm.x, lm.y]
    if results.left_hand_landmarks:
        for i, lm in enumerate(results.left_hand_landmarks.landmark):
            lhand_xy[i] = [lm.x, lm.y]
    if results.right_hand_landmarks:
        for i, lm in enumerate(results.right_hand_landmarks.landmark):
            rhand_xy[i] = [lm.x, lm.y]
    return np.concatenate([pose_xy, face_xy, lhand_xy, rhand_xy]).flatten()


# ── Skeleton drawing ──────────────────────────────────────────────────────────
def _draw_skeleton(frame: np.ndarray, pts: np.ndarray, connections, color,
                   radius: int = 4, thickness: int = 2,
                   valid_mask: Optional[np.ndarray] = None) -> None:
    """pts: (N, 2) normalized [0,1] coordinates -> draw on frame in-place."""
    h, w = frame.shape[:2]
    px = np.round(pts * [w, h]).astype(int)
    if valid_mask is None:
        valid_mask = np.all(np.isfinite(pts), axis=1) & np.any(np.abs(pts) > 1e-8, axis=1)
    for i, j in connections:
        if i < len(px) and j < len(px) and valid_mask[i] and valid_mask[j]:
            x1, y1 = px[i]
            x2, y2 = px[j]
            if (0 <= x1 < w and 0 <= y1 < h and 0 <= x2 < w and 0 <= y2 < h):
                cv2.line(frame, (x1, y1), (x2, y2), color, thickness, cv2.LINE_AA)
    for idx, (x, y) in enumerate(px):
        if not valid_mask[idx]:
            continue
        if 0 <= x < w and 0 <= y < h:
            cv2.circle(frame, (x, y), radius, color, -1, cv2.LINE_AA)


def _overlay_native(frame: np.ndarray, vec: np.ndarray) -> np.ndarray:
    """Draw native MediaPipe keypoints with face subset on frame. No mirroring."""
    out = frame.copy()
    pose  = vec[:66].reshape(33, 2)
    face  = vec[FACE_START:LHAND_START].reshape(len(FACE_SELECTED_MP_IDX), 2)
    lhand = vec[LHAND_START:RHAND_START].reshape(21, 2)
    rhand = vec[RHAND_START:].reshape(21, 2)
    _draw_skeleton(out, pose,  _POSE_CONNECTIONS, (255, 160, 0), radius=3)
    _draw_skeleton(out, face,  [], (210, 210, 0), radius=2, thickness=1)
    _draw_skeleton(out, lhand, _HAND_CONNECTIONS, (0, 200, 50),  radius=3)
    _draw_skeleton(out, rhand, _HAND_CONNECTIONS, (50, 50, 220), radius=3)
    h, w = frame.shape[:2]
    if np.any(np.abs(pose[11]) > 1e-8) and np.any(np.abs(pose[12]) > 1e-8):
        cx = int((pose[11, 0] + pose[12, 0]) / 2 * w)
        cy = int((pose[11, 1] + pose[12, 1]) / 2 * h)
        cv2.drawMarker(out, (cx, cy), (0, 255, 255), cv2.MARKER_CROSS, 24, 2)
    return out


def _overlay_mal_native(frame: np.ndarray, vec: np.ndarray) -> np.ndarray:
    """
    Draw malmoongchi cache more conservatively.

    The pose block comes from OpenPose body25 partially mapped into MediaPipe 33,
    so drawing the full MediaPipe skeleton creates fake diagonal lines through
    zero-filled joints. For malmoongchi we only draw the OpenPose-equivalent
    subset connections that were actually mapped.
    """
    out = frame.copy()
    pose  = vec[:66].reshape(33, 2)
    face  = vec[FACE_START:LHAND_START].reshape(len(FACE_SELECTED_MP_IDX), 2)
    lhand = vec[LHAND_START:RHAND_START].reshape(21, 2)
    rhand = vec[RHAND_START:].reshape(21, 2)

    pose_valid = np.zeros(33, dtype=bool)
    for mp_idx in _OP_TO_MP_POSE.values():
        pose_valid[mp_idx] = np.any(np.abs(pose[mp_idx]) > 1e-8)
    _draw_skeleton(out, pose, _MAL_MP_POSE_CONNECTIONS, (255, 160, 0), radius=3, valid_mask=pose_valid)
    _draw_skeleton(out, face, [], (210, 210, 0), radius=2, thickness=1)
    _draw_skeleton(out, lhand, _HAND_CONNECTIONS, (0, 200, 50), radius=3)
    _draw_skeleton(out, rhand, _HAND_CONNECTIONS, (50, 50, 220), radius=3)

    if pose_valid[11] and pose_valid[12]:
        h, w = frame.shape[:2]
        cx = int((pose[11, 0] + pose[12, 0]) / 2 * w)
        cy = int((pose[11, 1] + pose[12, 1]) / 2 * h)
        cv2.drawMarker(out, (cx, cy), (0, 255, 255), cv2.MARKER_CROSS, 24, 2)
    return out


def _overlay_openpose(frame: np.ndarray, vec: np.ndarray) -> np.ndarray:
    """Draw 134-dim OpenPose-converted keypoints (mirrored x) on frame."""
    out = frame.copy()
    pts   = vec.reshape(67, 2)
    pose  = pts[:25]
    lhand = pts[25:46]
    rhand = pts[46:67]
    _draw_skeleton(out, pose,  _OP_CONNECTIONS,  (0, 128, 255), radius=3)
    _draw_skeleton(out, lhand, _HAND_CONNECTIONS, (0, 200, 50), radius=3)
    _draw_skeleton(out, rhand, _HAND_CONNECTIONS, (50, 50, 220), radius=3)
    h, w = frame.shape[:2]
    cx = int((pose[2, 0] + pose[5, 0]) / 2 * w)
    cy = int((pose[2, 1] + pose[5, 1]) / 2 * h)
    cv2.drawMarker(out, (cx, cy), (0, 255, 255), cv2.MARKER_CROSS, 24, 2)
    return out


def _add_label(img: np.ndarray, text: str) -> None:
    cv2.putText(img, text, (8, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 0),   4, cv2.LINE_AA)
    cv2.putText(img, text, (8, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255,255,255), 1, cv2.LINE_AA)


def _blank_canvas(width: int = 960, height: int = 720) -> np.ndarray:
    return np.full((height, width, 3), 250, dtype=np.uint8)


# ── Video ZIP access ──────────────────────────────────────────────────────────
@contextmanager
def _video_from_zip(zip_path: Path, video_name: str):
    """Yields an opened cv2.VideoCapture extracted from ZIP, or None if not found."""
    with zipfile.ZipFile(zip_path) as zf:
        entries = [e for e in zf.namelist()
                   if video_name in Path(e).stem and e.lower().endswith(".mp4")]
        if not entries:
            yield None
            return
        data = zf.read(entries[0])

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        tmp.write(data)
        tmp_path = Path(tmp.name)

    cap = cv2.VideoCapture(str(tmp_path))
    try:
        yield cap
    finally:
        cap.release()
        tmp_path.unlink(missing_ok=True)


def _find_video_zip(video_name: str, zips: list[Path]) -> Optional[Path]:
    for z in zips:
        try:
            with zipfile.ZipFile(z) as zf:
                if any(video_name in Path(e).stem and e.lower().endswith(".mp4")
                       for e in zf.namelist()):
                    return z
        except Exception:
            continue
    return None


def _available_video_zips() -> list[Path]:
    return get_sentence_video_zips()


# ── MediaPipe extraction from VideoCapture ───────────────────────────────────
def _extract_from_cap(cap: cv2.VideoCapture) -> tuple[list, list, list]:
    """
    Returns:
        native_vecs:  list of (150,) float32
        openpose_vecs: list of (134,) float32
        raw_frames:   list of (bgr_ndarray, results)
    """
    native_vecs, openpose_vecs, raw_frames = [], [], []
    with _Holistic(static_image_mode=False, model_complexity=1,
                   min_detection_confidence=0.5, min_tracking_confidence=0.5) as holistic:
        while True:
            ret, bgr = cap.read()
            if not ret:
                break
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            results = holistic.process(rgb)
            if results.pose_landmarks is None:
                continue
            native_vecs.append(_frame_to_native(results))
            openpose_vecs.append(_mp_to_openpose(_results_to_mp_data(results)))
            raw_frames.append((bgr, results))
    return native_vecs, openpose_vecs, raw_frames


# ── Sample loading ────────────────────────────────────────────────────────────
def _load_samples(n: int) -> list[dict]:
    """Load n evenly-spaced .npy samples from CACHE_DIR."""
    npy_files = sorted(CACHE_DIR.glob("*.npy"))
    if not npy_files:
        print(f"[WARN] No .npy files in CACHE_DIR: {CACHE_DIR}")
        return []
    step = max(1, len(npy_files) // n)
    selected = npy_files[::step][:n]
    samples = []
    for f in selected:
        try:
            arr = np.load(f)
            samples.append({"name": f.stem, "npy_path": f, "npy": arr})
        except Exception as e:
            print(f"  [WARN] Failed to load {f.name}: {e}")
    return samples


def _load_signer_sample(json_path: Path) -> Optional[dict]:
    try:
        seq, stats = load_signer_keypoints_json(json_path)
    except Exception as e:
        print(f"[WARN] Failed to load signer JSON: {e}")
        return None
    if seq is None:
        print(f"[WARN] signer JSON had no usable frames: {stats}")
        return None
    return {"name": json_path.stem, "json_path": json_path, "npy": seq, "stats": stats}


# ─────────────────────────────────────────────────────────────────────────────
# View 1: Skeleton overlay comparison (3 columns)
# ─────────────────────────────────────────────────────────────────────────────
def view1_skeleton_overlay(
    samples: list[dict],
    video_zips: list[Path],
    out_dir: Path,
    max_samples: int = 10,
) -> None:
    """
    For each sample video: 3-column image per keyframe
      [Original] | [Native MP 150-dim] | [OpenPose-converted 134-dim, mirrored]
    Saved as: 01_skeleton_{i}_{name}_f{frame}.png
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    done = 0

    for s in samples:
        if done >= max_samples:
            break
        video_zip = _find_video_zip(s["name"], video_zips)
        if video_zip is None:
            print(f"  [view1] no video for {s['name']}, skip")
            continue
        try:
            with _video_from_zip(video_zip, s["name"]) as cap:
                if cap is None:
                    print(f"  [view1] video not found in ZIP: {s['name']}")
                    continue
                nat_f, op_f, raw_f = _extract_from_cap(cap)
        except Exception as e:
            print(f"  [view1] skip {s['name']}: {e}")
            continue

        T = len(raw_f)
        if T == 0:
            continue

        frame_indices = sorted(set([0, T // 4, T // 2, 3 * T // 4, T - 1]))
        resize_h = 360

        for fi in frame_indices:
            bgr, _ = raw_f[fi]
            h_orig, w_orig = bgr.shape[:2]
            rw = int(w_orig * resize_h / h_orig)

            col_orig = cv2.resize(bgr.copy(),          (rw, resize_h))
            col_nat  = cv2.resize(_overlay_native(bgr, nat_f[fi]),   (rw, resize_h))
            col_op   = cv2.resize(_overlay_openpose(bgr, op_f[fi]),  (rw, resize_h))

            _add_label(col_orig, "Original")
            _add_label(col_nat,  "Native MP (150-dim)")
            _add_label(col_op,   "MP->OpenPose (mirrored?)")

            # caption bar
            caption_h = 28
            combined_w = rw * 3
            combined = np.zeros((resize_h + caption_h, combined_w, 3), dtype=np.uint8)
            combined[:resize_h, :rw] = col_orig
            combined[:resize_h, rw:rw*2] = col_nat
            combined[:resize_h, rw*2:] = col_op
            caption = f"{s['name']} | frame {fi+1}/{T}"
            cv2.putText(combined[resize_h:], caption, (6, 18),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1)

            out_path = out_dir / f"01_skeleton_{done:02d}_{s['name'][:18]}_f{fi:04d}.png"
            cv2.imwrite(str(out_path), combined)

        print(f"  [view1] {done+1:02d}: {s['name']} ({T} frames, {len(frame_indices)} keyframes)")
        done += 1

    print(f"[view1] done: {done} samples")


# ─────────────────────────────────────────────────────────────────────────────
# View 2: AIHUB cache distribution (normalized, per key joint)
# ─────────────────────────────────────────────────────────────────────────────
def view2_cache_distribution(samples: list[dict], out_dir: Path) -> None:
    """
    Histogram of each key joint's x/y values from AIHUB cache (.npy, 134-dim).
    Shows what the model was actually trained on.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    n = len(_JOINT_NAMES)
    fig, axes = plt.subplots(2, n, figsize=(3 * n, 6))
    fig.suptitle("AIHUB Cache Distribution (normalized, 134-dim, training data)", fontsize=12)

    for ji, jname in enumerate(_JOINT_NAMES):
        op_idx = _KEY_JOINTS[jname][0]
        xs, ys = [], []
        for s in samples:
            npy = s["npy"]
            if npy.ndim == 2 and npy.shape[1] == 134:
                xs.extend(npy[:, op_idx * 2].tolist())
                ys.extend(npy[:, op_idx * 2 + 1].tolist())

        axes[0, ji].hist(xs, bins=50, color="steelblue", alpha=0.8, edgecolor="none")
        axes[0, ji].set_title(f"{jname} x", fontsize=9)
        axes[0, ji].axvline(0, color="red", lw=1, ls="--")
        axes[0, ji].tick_params(labelsize=7)

        axes[1, ji].hist(ys, bins=50, color="darkorange", alpha=0.8, edgecolor="none")
        axes[1, ji].set_title(f"{jname} y", fontsize=9)
        axes[1, ji].tick_params(labelsize=7)

    plt.tight_layout()
    out_path = out_dir / "02_cache_distribution.png"
    plt.savefig(out_path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    print(f"[view2] saved: {out_path.name}")


# ─────────────────────────────────────────────────────────────────────────────
# View 3: Distribution comparison — the KEY view
# ─────────────────────────────────────────────────────────────────────────────
def view3_distribution_comparison(
    samples: list[dict],
    video_zips: list[Path],
    out_dir: Path,
    max_videos: int = 8,
) -> None:
    """
    Overlaid histograms for key joints across three pipelines:
      Blue   = AIHUB cache (what model trained on)
      Orange = Current inference (MediaPipe -> OpenPose, mirrored)
      Green  = Native MediaPipe (new, no conversion)

    RShoulder x should be ~-0.5 for AIHUB and Native, ~+0.5 for current inference
    -> this clearly shows the mirroring bug.
    """
    out_dir.mkdir(parents=True, exist_ok=True)

    # AIHUB cache (134-dim, already normalized)
    cache_data: dict[str, list[float]] = {jn: [] for jn in _JOINT_NAMES}
    for s in samples:
        npy = s["npy"]
        if npy.ndim == 2 and npy.shape[1] == 134:
            for jn in _JOINT_NAMES:
                op_idx = _KEY_JOINTS[jn][0]
                cache_data[jn].extend(npy[:, op_idx * 2].tolist())

    # Run MediaPipe on N videos
    cur_data:  dict[str, list[float]] = {jn: [] for jn in _JOINT_NAMES}
    nat_data:  dict[str, list[float]] = {jn: [] for jn in _JOINT_NAMES}
    done_vid = 0
    for s in samples:
        if done_vid >= max_videos:
            break
        video_zip = _find_video_zip(s["name"], video_zips)
        if video_zip is None:
            continue
        try:
            with _video_from_zip(video_zip, s["name"]) as cap:
                if cap is None:
                    continue
                nat_f, op_f, _ = _extract_from_cap(cap)
        except Exception as e:
            print(f"  [view3] skip {s['name']}: {e}")
            continue
        if not nat_f:
            continue

        nat_seq  = np.stack(nat_f)                    # (T, 150) raw [0,1]
        cur_norm = _normalize_134(np.stack(op_f))    # (T, 134) old normalized

        for jn in _JOINT_NAMES:
            op_idx, mp_idx = _KEY_JOINTS[jn]
            cur_data[jn].extend(cur_norm[:, op_idx * 2].tolist())
            nat_data[jn].extend(nat_seq[:, mp_idx * 2].tolist())

        print(f"  [view3] extracted video {done_vid+1}: {s['name']}")
        done_vid += 1

    # Plot
    n = len(_JOINT_NAMES)
    fig, axes = plt.subplots(1, n, figsize=(3 * n, 4))
    fig.suptitle(
        "Key Joint x-coordinate Distribution\n"
        "Blue=AIHUB cache (old, shoulder-normalized)  |  Orange=Current inference (MP->OP, normalized)  |  Green=Native MP (raw [0,1])\n"
        "Note: Blue/Orange scale ~[-2,2], Green scale [0,1]. RShoulder: Blue/Green should both be LEFT of center.",
        fontsize=9,
    )

    for ji, jname in enumerate(_JOINT_NAMES):
        ax = axes[ji]
        bins = np.linspace(-2.5, 2.5, 60)  # covers both normalized and raw ranges
        if cache_data[jname]:
            ax.hist(cache_data[jname], bins=bins, color="steelblue",
                    alpha=0.55, density=True, label="AIHUB cache")
        if cur_data[jname]:
            ax.hist(cur_data[jname], bins=bins, color="darkorange",
                    alpha=0.55, density=True, label="Current inference")
        if nat_data[jname]:
            ax.hist(nat_data[jname], bins=bins, color="forestgreen",
                    alpha=0.55, density=True, label="Native MP")
        ax.axvline(0, color="black", lw=0.8, ls="--", alpha=0.5)
        ax.set_title(jname, fontsize=9)
        ax.tick_params(labelsize=7)
        if ji == 0:
            ax.legend(fontsize=7)

    plt.tight_layout()
    out_path = out_dir / "03_distribution_comparison.png"
    plt.savefig(out_path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    print(f"[view3] saved: {out_path.name}  (videos used: {done_vid})")


# ─────────────────────────────────────────────────────────────────────────────
# View 4: Temporal trajectory (RWrist)
# ─────────────────────────────────────────────────────────────────────────────
def view4_temporal_trajectory(
    samples: list[dict],
    video_zips: list[Path],
    out_dir: Path,
    max_samples: int = 5,
) -> None:
    """
    RWrist x trajectory over time for three pipelines.
    Shows smoothness and alignment differences.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    done = 0

    for s in samples:
        if done >= max_samples:
            break
        video_zip = _find_video_zip(s["name"], video_zips)
        if video_zip is None:
            continue
        try:
            with _video_from_zip(video_zip, s["name"]) as cap:
                if cap is None:
                    continue
                nat_f, op_f, _ = _extract_from_cap(cap)
        except Exception as e:
            print(f"  [view4] skip {s['name']}: {e}")
            continue
        if len(nat_f) < 5:
            continue

        nat_seq  = np.stack(nat_f)                   # (T_v, 150) raw [0,1]
        cur_norm = _normalize_134(np.stack(op_f))    # (T_v, 134) old normalized
        cache    = s["npy"]                           # (T_c, 134) old normalized

        op_idx, mp_idx = _KEY_JOINTS["RWrist"]       # (4, 16)

        T_v = len(nat_seq)
        T_c = len(cache)

        # align cache time axis to video (may differ in length)
        t_v = np.linspace(0, 1, T_v)
        t_c = np.linspace(0, 1, T_c)

        fig, (ax_x, ax_y) = plt.subplots(2, 1, figsize=(13, 5), sharex=True)
        fig.suptitle(f"RWrist Trajectory — {s['name']}", fontsize=11)

        for ax, coord, ylabel in [(ax_x, 0, "x"), (ax_y, 1, "y")]:
            ax.plot(t_c, cache[:, op_idx*2+coord], "b-", lw=1.2, alpha=0.7, label="AIHUB cache (normalized)")
            ax.plot(t_v, cur_norm[:, op_idx*2+coord], color="darkorange", lw=1.2,
                    alpha=0.7, ls="--", label="Current inference (normalized, mirrored?)")
            ax.plot(t_v, nat_seq[:, mp_idx*2+coord], "g-", lw=1.2, alpha=0.7, label="Native MP (raw [0,1])")
            ax.axhline(0, color="gray", lw=0.5)
            ax.set_ylabel(ylabel, fontsize=9)
            ax.legend(fontsize=8)

        ax_y.set_xlabel("Normalized time (0=start, 1=end)", fontsize=9)
        plt.tight_layout()
        out_path = out_dir / f"04_trajectory_{done:02d}_{s['name'][:18]}.png"
        plt.savefig(out_path, dpi=120, bbox_inches="tight")
        plt.close(fig)
        print(f"  [view4] saved: {out_path.name}")
        done += 1

    print(f"[view4] done: {done} samples")


# ─────────────────────────────────────────────────────────────────────────────
# View 5: Per-sample std heatmap
# ─────────────────────────────────────────────────────────────────────────────
def view5_std_heatmap(
    samples: list[dict],
    video_zips: list[Path],
    out_dir: Path,
    max_samples: int = 12,
) -> None:
    """
    (n_samples x n_joints) std heatmap for x-coordinate.
    AIHUB cache (left) vs Native MediaPipe (right).
    Similar color = consistent distribution between pipelines.
    """
    out_dir.mkdir(parents=True, exist_ok=True)

    cache_stds:  list[list[float]] = []
    native_stds: list[list[float]] = []
    labels: list[str] = []
    done = 0

    for s in samples:
        if done >= max_samples:
            break

        cache = s["npy"]
        if cache.ndim != 2 or cache.shape[1] != 134:
            continue

        row_cache = [cache[:, _KEY_JOINTS[jn][0] * 2].std() for jn in _JOINT_NAMES]

        video_zip = _find_video_zip(s["name"], video_zips)
        nat_seq = None
        if video_zip is not None:
            try:
                with _video_from_zip(video_zip, s["name"]) as cap:
                    if cap is None:
                        raise RuntimeError("not found")
                    nat_f, _, _ = _extract_from_cap(cap)
                nat_seq = np.stack(nat_f) if nat_f else None  # raw [0,1], no normalization
            except Exception:
                nat_seq = None

        row_native = ([nat_seq[:, _KEY_JOINTS[jn][1] * 2].std() for jn in _JOINT_NAMES]
                      if nat_seq is not None else [float("nan")] * len(_JOINT_NAMES))

        cache_stds.append(row_cache)
        native_stds.append(row_native)
        labels.append(s["name"][:16])
        done += 1

    if not cache_stds:
        print("[view5] no data")
        return

    cache_arr  = np.array(cache_stds, dtype=float)
    native_arr = np.array(native_stds, dtype=float)
    vmax = float(np.nanmax([cache_arr, native_arr]))

    n_rows = len(labels)
    n_cols = len(_JOINT_NAMES)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(max(10, n_cols * 1.6 * 2), max(4, n_rows * 0.45 + 2)))
    fig.suptitle(
        "Per-sample std of key joint x-coordinate (normalized)\n"
        "Similar patterns = consistent distributions across pipelines",
        fontsize=11,
    )

    def _draw_heatmap(ax, data, title):
        im = ax.imshow(data, aspect="auto", cmap="YlOrRd", vmin=0, vmax=vmax)
        ax.set_title(title, fontsize=10)
        ax.set_xticks(range(n_cols))
        ax.set_xticklabels(_JOINT_NAMES, rotation=40, ha="right", fontsize=8)
        ax.set_yticks(range(n_rows))
        ax.set_yticklabels(labels, fontsize=7)
        plt.colorbar(im, ax=ax, label="std", shrink=0.8)
        for r in range(n_rows):
            for c in range(n_cols):
                v = data[r, c]
                if not np.isnan(v):
                    ax.text(c, r, f"{v:.2f}", ha="center", va="center", fontsize=6,
                            color="white" if v > vmax * 0.6 else "black")

    _draw_heatmap(ax1, cache_arr,  "AIHUB Cache (train, 134-dim)")
    _draw_heatmap(ax2, native_arr, "Native MediaPipe (150-dim)")

    plt.tight_layout()
    out_path = out_dir / "05_std_heatmap.png"
    plt.savefig(out_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    print(f"[view5] saved: {out_path.name}")


def view_signer_skeleton_frames(signer: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    seq = signer["npy"]
    T = len(seq)
    frame_indices = sorted(set([0, T // 4, T // 2, 3 * T // 4, T - 1]))
    for i, fi in enumerate(frame_indices):
        canvas = _blank_canvas()
        col = _overlay_native(canvas, seq[fi])
        _add_label(col, f"signer_keypoints (150-dim) | frame {fi+1}/{T}")
        out_path = out_dir / f"06_signer_skeleton_{i:02d}_f{fi:04d}.png"
        cv2.imwrite(str(out_path), col)
    print(f"[signer/view1] saved {len(frame_indices)} skeleton frames")


def view_signer_distribution_comparison(samples: list[dict], signer: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_data: dict[str, list[float]] = {jn: [] for jn in _JOINT_NAMES}
    for s in samples:
        npy = s["npy"]
        if npy.ndim == 2 and npy.shape[1] == 134:
            for jn in _JOINT_NAMES:
                op_idx = _KEY_JOINTS[jn][0]
                cache_data[jn].extend(npy[:, op_idx * 2].tolist())

    signer_seq = signer["npy"]
    signer_data: dict[str, list[float]] = {jn: [] for jn in _JOINT_NAMES}
    for jn in _JOINT_NAMES:
        mp_idx = _KEY_JOINTS[jn][1]
        signer_data[jn].extend(signer_seq[:, mp_idx * 2].tolist())

    n = len(_JOINT_NAMES)
    fig, axes = plt.subplots(1, n, figsize=(3 * n, 4))
    fig.suptitle(
        "Key Joint x-coordinate Distribution\n"
        "Blue=AIHUB cache (old, shoulder-normalized)  |  Green=signer_keypoints (native MP raw [0,1])",
        fontsize=10,
    )
    bins = np.linspace(-2.5, 2.5, 60)
    for ji, jname in enumerate(_JOINT_NAMES):
        ax = axes[ji]
        if cache_data[jname]:
            ax.hist(cache_data[jname], bins=bins, color="steelblue",
                    alpha=0.55, density=True, label="AIHUB cache")
        if signer_data[jname]:
            ax.hist(signer_data[jname], bins=bins, color="forestgreen",
                    alpha=0.55, density=True, label="signer_keypoints")
        ax.axvline(0, color="black", lw=0.8, ls="--", alpha=0.5)
        ax.set_title(jname, fontsize=9)
        ax.tick_params(labelsize=7)
        if ji == 0:
            ax.legend(fontsize=7)
    plt.tight_layout()
    out_path = out_dir / "07_signer_distribution_comparison.png"
    plt.savefig(out_path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    print(f"[signer/view3] saved: {out_path.name}")


def view_signer_trajectory(signer: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    seq = signer["npy"]
    T = len(seq)
    t = np.linspace(0, 1, T)
    mp_idx = _KEY_JOINTS["RWrist"][1]
    fig, (ax_x, ax_y) = plt.subplots(2, 1, figsize=(13, 5), sharex=True)
    fig.suptitle(f"signer_keypoints RWrist Trajectory | {signer['name']}", fontsize=11)
    ax_x.plot(t, seq[:, mp_idx * 2], "g-", lw=1.2, alpha=0.8, label="RWrist x")
    ax_y.plot(t, seq[:, mp_idx * 2 + 1], "g-", lw=1.2, alpha=0.8, label="RWrist y")
    ax_x.legend(fontsize=8)
    ax_y.legend(fontsize=8)
    ax_x.set_ylabel("x", fontsize=9)
    ax_y.set_ylabel("y", fontsize=9)
    ax_y.set_xlabel("Normalized time (0=start, 1=end)", fontsize=9)
    plt.tight_layout()
    out_path = out_dir / "08_signer_trajectory.png"
    plt.savefig(out_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    print(f"[signer/view4] saved: {out_path.name}")


def print_signer_summary(signer: dict) -> None:
    stats = signer["stats"]
    seq = signer["npy"]
    _, mp_idx = _KEY_JOINTS["RShoulder"]
    vals = seq[:, mp_idx * 2]
    print("\n" + "=" * 70)
    print("signer_keypoints summary")
    print(f"  input_frames={stats['input_frames']} used_frames={stats['used_frames']} empty_pose={stats['empty_pose_frames']}")
    print(f"  left_hand_missing={stats['left_hand_missing_ratio']:.2%} right_hand_missing={stats['right_hand_missing_ratio']:.2%}")
    print(f"  shape={stats['shape']} dtype={seq.dtype}")
    print(f"  RShoulder x mean={np.mean(vals):+.4f} std={np.std(vals):.4f}")
    print("=" * 70 + "\n")


# ─────────────────────────────────────────────────────────────────────────────
# Bonus: Summary stats printed to console
# ─────────────────────────────────────────────────────────────────────────────
def print_summary(samples: list[dict], video_zips: list[Path], max_videos: int = 3) -> None:
    """
    Print RShoulder x mean for all three pipelines.
    Key diagnostic: AIHUB and Native should be ~same, current inference should be flipped.
    """
    print("\n" + "="*70)
    print("RShoulder x-coordinate MEAN")
    print("  AIHUB (normalized): ~-0.5 if camera-space  |  Current (normalized): ~+0.5 if mirrored")
    print("  Native MP (raw [0,1]): ~0.3-0.45 if camera-space (person's right = camera left)")
    print("="*70)

    op_idx, mp_idx = _KEY_JOINTS["RShoulder"]

    cache_vals = []
    for s in samples:
        npy = s["npy"]
        if npy.ndim == 2 and npy.shape[1] == 134:
            cache_vals.extend(npy[:, op_idx * 2].tolist())
    if cache_vals:
        print(f"  AIHUB cache:       mean={np.mean(cache_vals):+.4f}  std={np.std(cache_vals):.4f}")

    cur_vals, nat_vals = [], []
    done = 0
    for s in samples:
        if done >= max_videos:
            break
        video_zip = _find_video_zip(s["name"], video_zips)
        if video_zip is None:
            continue
        try:
            with _video_from_zip(video_zip, s["name"]) as cap:
                if cap is None:
                    continue
                nat_f, op_f, _ = _extract_from_cap(cap)
        except Exception:
            continue
        if not nat_f:
            continue
        nat_seq  = np.stack(nat_f)                  # raw [0,1]
        cur_norm = _normalize_134(np.stack(op_f))
        nat_vals.extend(nat_seq[:, mp_idx * 2].tolist())
        cur_vals.extend(cur_norm[:, op_idx * 2].tolist())
        done += 1

    if cur_vals:
        print(f"  Current inference (normalized): mean={np.mean(cur_vals):+.4f}  std={np.std(cur_vals):.4f}")
    if nat_vals:
        print(f"  Native MP (raw [0,1]):          mean={np.mean(nat_vals):+.4f}  std={np.std(nat_vals):.4f}")
    print("="*65 + "\n")


# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────
def main() -> None:
    parser = argparse.ArgumentParser(description="Keypoint pipeline visualization")
    parser.add_argument("--n_samples",    type=int, default=12,
                        help="Number of .npy cache samples to load (default: 12)")
    parser.add_argument("--max_skeleton", type=int, default=10,
                        help="Max samples for skeleton overlay view (default: 10)")
    parser.add_argument("--max_traj",     type=int, default=5,
                        help="Max samples for trajectory view (default: 5)")
    parser.add_argument("--max_dist_videos", type=int, default=8,
                        help="Max videos for distribution comparison (default: 8)")
    parser.add_argument("--no_video", action="store_true",
                        help="Skip views that require video ZIP (quick mode)")
    parser.add_argument("--signer_json", type=Path, default=None,
                        help="signer_keypoints JSON path for native MP input inspection")
    args = parser.parse_args()

    out_dir = OUTPUTS_DIR / "viz"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Output directory: {out_dir}")

    # Load samples
    print(f"\nLoading {args.n_samples} cache samples from {CACHE_DIR}...")
    samples = _load_samples(args.n_samples)
    if not samples:
        print("[ERROR] No samples found. Check CACHE_DIR:", CACHE_DIR)
        return
    print(f"Loaded {len(samples)} samples  "
          f"(shape: {samples[0]['npy'].shape}, dtype: {samples[0]['npy'].dtype})")

    signer = None
    if args.signer_json:
        signer = _load_signer_sample(args.signer_json)
        if signer is not None:
            print_signer_summary(signer)

    # Video ZIPs
    if args.no_video:
        video_zips = []
        print("--no_video: skipping video-dependent views")
    else:
        video_zips = _available_video_zips()
        if video_zips:
            print(f"Video ZIPs: {[z.name for z in video_zips]}")
        else:
            print("[WARN] No video ZIPs found. Views 1/3/4/5(native) will be limited.")

    # Summary stats (quick diagnostic)
    if video_zips:
        print_summary(samples, video_zips, max_videos=3)

    # View 1: Skeleton overlay
    if video_zips:
        print("\n[View 1] Skeleton overlay comparison...")
        view1_skeleton_overlay(samples, video_zips, out_dir, max_samples=args.max_skeleton)

    # View 2: AIHUB cache distribution
    print("\n[View 2] AIHUB cache distribution...")
    view2_cache_distribution(samples, out_dir)

    # View 3: Distribution comparison (key view)
    print("\n[View 3] Distribution comparison (key view)...")
    view3_distribution_comparison(samples, video_zips, out_dir, max_videos=args.max_dist_videos)

    # View 4: Temporal trajectory
    if video_zips:
        print("\n[View 4] Temporal trajectory (RWrist)...")
        view4_temporal_trajectory(samples, video_zips, out_dir, max_samples=args.max_traj)

    # View 5: Std heatmap
    print("\n[View 5] Std heatmap...")
    view5_std_heatmap(samples, video_zips, out_dir, max_samples=args.n_samples)

    if signer is not None:
        print("\n[Signer View 1] Skeleton frames...")
        view_signer_skeleton_frames(signer, out_dir)
        print("\n[Signer View 3] Distribution comparison...")
        view_signer_distribution_comparison(samples, signer, out_dir)
        print("\n[Signer View 4] Trajectory...")
        view_signer_trajectory(signer, out_dir)

    # Summary
    print(f"\nAll views saved to: {out_dir}")
    for f in sorted(out_dir.glob("*.png")):
        size_kb = f.stat().st_size // 1024
        print(f"  {f.name}  ({size_kb} KB)")


if __name__ == "__main__":
    main()
