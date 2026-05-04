"""
Video file -> (T, 150) native MediaPipe keypoint sequence.

No OpenPose conversion. MediaPipe coordinates used directly.
Feature layout:
  [0:66]    pose 33pt * (x, y)    -- MediaPipe normalized [0,1], no mirroring
  [66:108]  hand_left  21pt * (x, y)
  [108:150] hand_right 21pt * (x, y)

Usage:
    from core.data_utils.video_to_keypoints import video_to_keypoints
    seq = video_to_keypoints("path/to/video.mp4")   # (T, 150) or None
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np

from core.config import FACE_SELECTED_MP_IDX, LHAND_START, RHAND_START, HAND_DIM


# ── MediaPipe import (version-safe) ──────────────────────────────────────────
def _get_holistic():
    try:
        import mediapipe as mp
        return mp.solutions.holistic.Holistic
    except AttributeError:
        try:
            import mediapipe.solutions.holistic as _h
            return _h.Holistic
        except ImportError:
            raise ImportError(
                "mediapipe Holistic not available.\n"
                "  pip install 'mediapipe==0.10.9'"
            )


# ── Frame extraction helpers ──────────────────────────────────────────────────
def _extract_pose_33(pose_landmarks) -> np.ndarray:
    """MediaPipe pose landmarks -> (33, 2) float32. Zeros if None."""
    arr = np.zeros((33, 2), dtype=np.float32)
    if pose_landmarks is not None:
        for i, lm in enumerate(pose_landmarks.landmark):
            arr[i] = [lm.x, lm.y]
    return arr


def _extract_hand_21(hand_landmarks) -> np.ndarray:
    """MediaPipe hand landmarks -> (21, 2) float32. Zeros if None."""
    arr = np.zeros((21, 2), dtype=np.float32)
    if hand_landmarks is not None:
        for i, lm in enumerate(hand_landmarks.landmark):
            arr[i] = [lm.x, lm.y]
    return arr


def _extract_face_selected(face_landmarks) -> np.ndarray:
    """Selected MediaPipe face landmarks -> (F, 2) float32. Zeros if None."""
    arr = np.zeros((len(FACE_SELECTED_MP_IDX), 2), dtype=np.float32)
    if face_landmarks is not None:
        for out_idx, mp_idx in enumerate(FACE_SELECTED_MP_IDX):
            if mp_idx < len(face_landmarks.landmark):
                lm = face_landmarks.landmark[mp_idx]
                arr[out_idx] = [lm.x, lm.y]
    return arr


def _frame_to_native(results) -> np.ndarray:
    """MediaPipe Holistic result -> native float32 sequence with face subset."""
    pose  = _extract_pose_33(results.pose_landmarks)
    face  = _extract_face_selected(results.face_landmarks)
    lhand = _extract_hand_21(results.left_hand_landmarks)
    rhand = _extract_hand_21(results.right_hand_landmarks)
    return np.concatenate([pose, face, lhand, rhand]).flatten().astype(np.float32)


# ── Post-processing ───────────────────────────────────────────────────────────
def _interpolate_missing_hands(seq: np.ndarray) -> np.ndarray:
    """
    Native sequence in-place: linearly interpolate zero-filled hand blocks.
    A hand is considered missing when its entire 42-value block is zero.
    Leading/trailing missing frames are forward/backward filled.
    """
    for start, end in [(LHAND_START, RHAND_START), (RHAND_START, RHAND_START + HAND_DIM)]:
        block = seq[:, start:end]
        missing = (block == 0).all(axis=1)
        if not missing.any() or missing.all():
            continue
        valid_idx = np.where(~missing)[0]
        for t in np.where(missing)[0]:
            prev_v = valid_idx[valid_idx < t]
            next_v = valid_idx[valid_idx > t]
            if len(prev_v) and len(next_v):
                p, n = int(prev_v[-1]), int(next_v[0])
                alpha = (t - p) / (n - p)
                seq[t, start:end] = (1 - alpha) * seq[p, start:end] + alpha * seq[n, start:end]
            elif len(prev_v):
                seq[t, start:end] = seq[int(prev_v[-1]), start:end]
            else:
                seq[t, start:end] = seq[int(next_v[0]), start:end]
    return seq


def _smooth_sequence(seq: np.ndarray, sigma: float = 1.0) -> np.ndarray:
    """Apply Gaussian temporal smoothing along axis=0."""
    if sigma <= 0 or len(seq) < 3:
        return seq
    try:
        from scipy.ndimage import gaussian_filter1d
        return gaussian_filter1d(seq, sigma=sigma, axis=0).astype(np.float32)
    except ImportError:
        # Manual 5-tap Gaussian kernel fallback (sigma~1)
        kernel = np.array([0.0625, 0.25, 0.375, 0.25, 0.0625], dtype=np.float32)
        pad = len(kernel) // 2
        padded = np.pad(seq, ((pad, pad), (0, 0)), mode="edge")
        out = np.zeros_like(seq)
        for k, w in enumerate(kernel):
            out += w * padded[k:k + len(seq)]
        return out


# ── Public API ────────────────────────────────────────────────────────────────
def video_to_keypoints(
    video_path: str | Path,
    *,
    model_complexity: int = 1,
    min_detection_confidence: float = 0.5,
    min_tracking_confidence: float = 0.5,
    skip_empty: bool = True,
    smooth_sigma: float = 1.0,
    interpolate_hands: bool = True,
    frame_stride: int = 1,
) -> Optional[np.ndarray]:
    """
    Video file -> shoulder-normalized (T, 150) float32.

    Args:
        video_path:                  Video file path (.mp4, etc.)
        model_complexity:            MediaPipe model complexity (0/1/2, default 1)
        min_detection_confidence:    Initial detection threshold
        min_tracking_confidence:     Tracking threshold
        skip_empty:                  Skip frames with no pose detected (default True)
        smooth_sigma:                Gaussian temporal smoothing sigma (0 = disabled)
        interpolate_hands:           Interpolate zero-filled hand blocks (default True)
        frame_stride:                Process every Nth frame (default 1 = all frames)

    Returns:
        (T, 150) float32  -- normalize_sequence applied
        None              -- if no valid frames found
    """
    try:
        import cv2
    except ImportError as e:
        raise ImportError(f"pip install opencv-python  ({e})")

    Holistic = _get_holistic()

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise FileNotFoundError(f"Cannot open video: {video_path}")

    frames: list[np.ndarray] = []

    frame_idx = 0
    with Holistic(
        static_image_mode=False,
        model_complexity=model_complexity,
        min_detection_confidence=min_detection_confidence,
        min_tracking_confidence=min_tracking_confidence,
    ) as holistic:
        while True:
            ret, bgr = cap.read()
            if not ret:
                break
            frame_idx += 1
            if frame_stride > 1 and (frame_idx - 1) % frame_stride != 0:
                continue
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            results = holistic.process(rgb)
            if skip_empty and results.pose_landmarks is None:
                continue
            frames.append(_frame_to_native(results))

    cap.release()

    if not frames:
        return None

    seq = np.stack(frames, axis=0)  # (T, 150)

    if interpolate_hands:
        seq = _interpolate_missing_hands(seq)

    if smooth_sigma > 0:
        seq = _smooth_sequence(seq, sigma=smooth_sigma)

    return seq
