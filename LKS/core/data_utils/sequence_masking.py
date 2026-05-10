from __future__ import annotations

import numpy as np

from core.config import LHAND_START, RHAND_START

_POSE_DIM = 66
_LEFT_ELBOW = 13
_LEFT_WRIST = 15
_RIGHT_ELBOW = 14
_RIGHT_WRIST = 16
_LEFT_HIP = 23
_RIGHT_HIP = 24
_LOWER_BODY_POSE_IDXS = tuple(range(23, 33))


def _hand_ranges(hand: str) -> tuple[int, int]:
    if hand == "left":
        return LHAND_START, RHAND_START
    if hand == "right":
        return RHAND_START, RHAND_START + 42
    raise ValueError(f"unsupported hand: {hand}")


def _joint_is_valid(pose: np.ndarray, joint_idx: int) -> np.ndarray:
    return np.any(np.abs(pose[:, joint_idx, :]) > 1e-8, axis=1)


def _hand_present(seq: np.ndarray, hand: str) -> np.ndarray:
    start, end = _hand_ranges(hand)
    block = seq[:, start:end]
    return np.any(np.abs(block) > 1e-8, axis=1)


def _hand_motion(seq: np.ndarray, hand: str, smooth_window: int = 5) -> np.ndarray:
    start, end = _hand_ranges(hand)
    hand_xy = seq[:, start:end].reshape(len(seq), 21, 2)
    motion = np.zeros(len(seq), dtype=np.float32)
    if len(seq) > 1:
        motion[1:] = np.linalg.norm(hand_xy[1:] - hand_xy[:-1], axis=2).mean(axis=1)
        motion[0] = motion[1]
    if smooth_window <= 1 or len(seq) < 3:
        return motion
    kernel = np.ones(smooth_window, dtype=np.float32) / float(smooth_window)
    return np.convolve(motion, kernel, mode="same").astype(np.float32)


def _low_hand_frames(
    seq: np.ndarray,
    hand: str,
    wrist_margin: float,
) -> np.ndarray:
    pose = seq[:, :_POSE_DIM].reshape(len(seq), 33, 2)
    if hand == "left":
        elbow_idx, wrist_idx = _LEFT_ELBOW, _LEFT_WRIST
    else:
        elbow_idx, wrist_idx = _RIGHT_ELBOW, _RIGHT_WRIST
    elbow_valid = _joint_is_valid(pose, elbow_idx)
    wrist_valid = _joint_is_valid(pose, wrist_idx)
    valid = elbow_valid & wrist_valid
    wrist_y = pose[:, wrist_idx, 1]
    elbow_y = pose[:, elbow_idx, 1]
    return valid & (wrist_y > (elbow_y + wrist_margin))


def _enforce_min_run(mask: np.ndarray, min_run: int) -> np.ndarray:
    if min_run <= 1 or not mask.any():
        return mask
    out = np.zeros_like(mask, dtype=bool)
    start = None
    for idx, flag in enumerate(mask):
        if flag and start is None:
            start = idx
        elif not flag and start is not None:
            if idx - start >= min_run:
                out[start:idx] = True
            start = None
    if start is not None and len(mask) - start >= min_run:
        out[start:] = True
    return out


def apply_idle_hand_mask(
    seq: np.ndarray,
    *,
    wrist_margin: float = 0.04,
    motion_threshold: float = 0.006,
    min_run: int = 4,
    require_other_active: bool = False,
) -> tuple[np.ndarray, dict[str, float]]:
    out = seq.copy()
    stats: dict[str, float] = {}

    for hand in ("left", "right"):
        start, end = _hand_ranges(hand)
        own_motion = _hand_motion(out, hand)
        other = "right" if hand == "left" else "left"
        other_motion = _hand_motion(out, other)
        low = _low_hand_frames(out, hand, wrist_margin)
        present = _hand_present(out, hand)
        idle = low & present & (own_motion < motion_threshold)
        if require_other_active:
            idle &= (other_motion >= motion_threshold)
        idle = _enforce_min_run(idle, min_run)
        out[idle, start:end] = 0.0
        stats[f"{hand}_idle_frames"] = float(idle.sum())
        stats[f"{hand}_idle_ratio"] = float(idle.mean()) if len(idle) else 0.0
        stats[f"{hand}_motion_mean"] = float(own_motion.mean()) if len(own_motion) else 0.0

    return out.astype(np.float32), stats


def apply_lower_body_pose_mask(
    seq: np.ndarray,
    *,
    pose_indices: tuple[int, ...] = _LOWER_BODY_POSE_IDXS,
) -> tuple[np.ndarray, dict[str, float]]:
    out = seq.copy().reshape(len(seq), -1, 2)
    out[:, list(pose_indices), :] = 0.0
    stats = {
        "lower_body_pose_points": float(len(pose_indices)),
        "lower_body_pose_ratio": float(len(pose_indices) / 33.0),
    }
    return out.reshape(len(seq), -1).astype(np.float32), stats


def apply_low_hand_point_mask(
    seq: np.ndarray,
    *,
    elbow_margin: float = 0.02,
    hip_margin: float = 0.0,
) -> tuple[np.ndarray, dict[str, float]]:
    out = seq.copy().reshape(len(seq), -1, 2)
    pose = out[:, :33, :]
    stats: dict[str, float] = {}

    for hand, elbow_idx, hip_idx, start in (
        ("left", _LEFT_ELBOW, _LEFT_HIP, LHAND_START // 2),
        ("right", _RIGHT_ELBOW, _RIGHT_HIP, RHAND_START // 2),
    ):
        hand_pts = out[:, start:start + 21, :]
        elbow_valid = _joint_is_valid(pose, elbow_idx)
        hip_valid = _joint_is_valid(pose, hip_idx)
        point_valid = np.any(np.abs(hand_pts) > 1e-8, axis=2)

        elbow_y = pose[:, elbow_idx, 1][:, None] + elbow_margin
        low_by_elbow = point_valid & elbow_valid[:, None] & (hand_pts[:, :, 1] > elbow_y)
        if hip_margin >= 0.0:
            hip_y = pose[:, hip_idx, 1][:, None] + hip_margin
            low_by_hip = point_valid & hip_valid[:, None] & (hand_pts[:, :, 1] > hip_y)
            low_mask = low_by_elbow | low_by_hip
        else:
            low_mask = low_by_elbow

        hand_pts[low_mask] = 0.0
        out[:, start:start + 21, :] = hand_pts
        stats[f"{hand}_low_hand_points"] = float(low_mask.sum())
        stats[f"{hand}_low_hand_point_ratio"] = float(low_mask.mean()) if low_mask.size else 0.0

    return out.reshape(len(seq), -1).astype(np.float32), stats


def apply_signing_focus_mask(
    seq: np.ndarray,
    *,
    wrist_margin: float = 0.04,
    motion_threshold: float = 0.006,
    min_run: int = 4,
    require_other_active: bool = False,
    mask_lower_body: bool = True,
    drop_low_hand_points: bool = True,
    elbow_point_margin: float = 0.02,
    hip_point_margin: float = 0.0,
) -> tuple[np.ndarray, dict[str, float]]:
    hand_masked, hand_stats = apply_idle_hand_mask(
        seq,
        wrist_margin=wrist_margin,
        motion_threshold=motion_threshold,
        min_run=min_run,
        require_other_active=require_other_active,
    )
    out = hand_masked
    stats = dict(hand_stats)
    if drop_low_hand_points:
        out, low_point_stats = apply_low_hand_point_mask(
            out,
            elbow_margin=elbow_point_margin,
            hip_margin=hip_point_margin,
        )
        stats.update(low_point_stats)
    if mask_lower_body:
        out, lower_stats = apply_lower_body_pose_mask(out)
        stats.update(lower_stats)
    return out, stats


def apply_model_input_mask(
    seq: np.ndarray,
    *,
    elbow_point_margin: float = 0.02,
    hip_point_margin: float = 0.0,
    mask_lower_body: bool = True,
    mask_low_hand: bool = False,
) -> tuple[np.ndarray, dict[str, float]]:
    out = seq.copy().astype(np.float32, copy=False)
    stats: dict[str, float] = {}

    if mask_low_hand:
        out, low_stats = apply_low_hand_point_mask(
            out,
            elbow_margin=elbow_point_margin,
            hip_margin=hip_point_margin,
        )
        stats.update(low_stats)

    if mask_lower_body:
        out, lower_stats = apply_lower_body_pose_mask(out)
        stats.update(lower_stats)

    return out.astype(np.float32, copy=False), stats
