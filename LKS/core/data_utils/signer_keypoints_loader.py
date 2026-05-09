"""
Loader for signer_keypoints JSON payloads produced from MediaPipe landmarks.

Expected payload shape:
{
    "type": "signer_keypoints",
    "frames": [
        {
            "poseLandmarks": [...],
            "leftHandLandmarks": [...],
            "rightHandLandmarks": [...],
            "faceLandmarks": [...],
            ...
        },
        ...
    ]
}

Output:
    native MediaPipe sequence with selected face landmarks

The loader mirrors the training-time video_to_keypoints() post-processing:
  - skip frames with empty pose
  - interpolate missing hand blocks
  - apply temporal smoothing
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from core.config import FACE_SELECTED_MP_IDX
from core.data_utils.sequence_masking import apply_model_input_mask
from core.data_utils.video_to_keypoints import _interpolate_missing_hands, _smooth_sequence


def _landmarks_to_xy(landmarks: list[dict[str, Any]], n_points: int) -> np.ndarray:
    arr = np.zeros((n_points, 2), dtype=np.float32)
    for i, lm in enumerate((landmarks or [])[:n_points]):
        arr[i] = [float(lm.get("x", 0.0)), float(lm.get("y", 0.0))]
    return arr


def signer_frame_to_native(frame: dict[str, Any]) -> np.ndarray:
    """Convert one signer_keypoints frame to native MediaPipe sequence with face subset."""
    pose = _landmarks_to_xy(frame.get("poseLandmarks") or [], 33)
    face_all = _landmarks_to_xy(frame.get("faceLandmarks") or [], max(FACE_SELECTED_MP_IDX) + 1)
    face = face_all[FACE_SELECTED_MP_IDX]
    lhand = _landmarks_to_xy(frame.get("leftHandLandmarks") or [], 21)
    rhand = _landmarks_to_xy(frame.get("rightHandLandmarks") or [], 21)
    return np.concatenate([pose, face, lhand, rhand], axis=0).reshape(-1).astype(np.float32)


def signer_frames_to_sequence(
    frames: list[dict[str, Any]],
    *,
    skip_empty_pose: bool = True,
    interpolate_hands: bool = True,
    smooth_sigma: float = 1.0,
) -> tuple[np.ndarray | None, dict[str, Any]]:
    """
    Convert signer_keypoints frames to a native MediaPipe (T, 150) sequence.

    Returns:
        seq:   (T, 150) float32 or None if no usable frames exist
        stats: per-input summary for logging and debugging
    """
    stats = {
        "input_frames": len(frames),
        "empty_pose_frames": 0,
        "used_frames": 0,
        "left_hand_missing_frames": 0,
        "right_hand_missing_frames": 0,
        "smooth_sigma": smooth_sigma,
        "interpolate_hands": bool(interpolate_hands),
        "skip_empty_pose": bool(skip_empty_pose),
    }

    seq_frames: list[np.ndarray] = []
    for frame in frames:
        pose_landmarks = frame.get("poseLandmarks") or []
        if not pose_landmarks:
            stats["empty_pose_frames"] += 1
            if skip_empty_pose:
                continue

        if not (frame.get("leftHandLandmarks") or []):
            stats["left_hand_missing_frames"] += 1
        if not (frame.get("rightHandLandmarks") or []):
            stats["right_hand_missing_frames"] += 1

        seq_frames.append(signer_frame_to_native(frame))

    stats["used_frames"] = len(seq_frames)
    if not seq_frames:
        stats["shape"] = None
        return None, stats

    seq = np.stack(seq_frames, axis=0).astype(np.float32)
    if interpolate_hands:
        seq = _interpolate_missing_hands(seq)
    if smooth_sigma > 0:
        seq = _smooth_sequence(seq, sigma=smooth_sigma)
    seq, _ = apply_model_input_mask(seq)

    stats["shape"] = tuple(seq.shape)
    used = max(stats["used_frames"], 1)
    stats["left_hand_missing_ratio"] = stats["left_hand_missing_frames"] / used
    stats["right_hand_missing_ratio"] = stats["right_hand_missing_frames"] / used
    return seq, stats


def load_signer_keypoints_payload(
    payload: dict[str, Any],
    *,
    skip_empty_pose: bool = True,
    interpolate_hands: bool = True,
    smooth_sigma: float = 1.0,
) -> tuple[np.ndarray | None, dict[str, Any]]:
    frames = payload.get("frames")
    if not isinstance(frames, list):
        raise ValueError("signer_keypoints payload must contain a frames list")
    stats = {"payload_type": payload.get("type")}
    seq, seq_stats = signer_frames_to_sequence(
        frames,
        skip_empty_pose=skip_empty_pose,
        interpolate_hands=interpolate_hands,
        smooth_sigma=smooth_sigma,
    )
    stats.update(seq_stats)
    return seq, stats


def load_signer_keypoints_json(
    json_path: str | Path,
    *,
    skip_empty_pose: bool = True,
    interpolate_hands: bool = True,
    smooth_sigma: float = 1.0,
) -> tuple[np.ndarray | None, dict[str, Any]]:
    path = Path(json_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    seq, stats = load_signer_keypoints_payload(
        payload,
        skip_empty_pose=skip_empty_pose,
        interpolate_hands=interpolate_hands,
        smooth_sigma=smooth_sigma,
    )
    stats["path"] = str(path)
    return seq, stats
