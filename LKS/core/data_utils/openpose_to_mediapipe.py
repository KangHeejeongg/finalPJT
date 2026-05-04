"""
OpenPose-style components -> native MediaPipe sequence with selected face landmarks.

Used for Malmoongchi corpus data which provides pre-extracted OpenPose-style
pose/face/hand keypoints instead of raw videos.
"""
from __future__ import annotations

import numpy as np

from core.config import FACE_SELECTED_OP_IDX, FACE_POINTS, KEYPOINT_DIM

# OpenPose 25pt index -> MediaPipe 33pt index
_OP_TO_MP: list[tuple[int, int]] = [
    (0, 0),
    (2, 12), (3, 14), (4, 16),
    (5, 11), (6, 13), (7, 15),
    (9, 24), (10, 26), (11, 28),
    (12, 23), (13, 25), (14, 27),
    (15, 5), (16, 2), (17, 8), (18, 7),
    (19, 31), (20, 17), (21, 29),
    (22, 32), (23, 18), (24, 30),
]


def openpose_frame_to_mediapipe(
    pose_25: np.ndarray,
    face_xy: np.ndarray,
    lhand_21: np.ndarray,
    rhand_21: np.ndarray,
) -> np.ndarray:
    """OpenPose-style components -> native sequence with face subset."""
    mp_pose = np.zeros((33, 2), dtype=np.float32)
    mp_face = np.zeros((FACE_POINTS, 2), dtype=np.float32)

    for op_idx, mp_idx in _OP_TO_MP:
        mp_pose[mp_idx] = pose_25[op_idx]

    if len(face_xy) >= 68:
        for out_idx, op_idx in enumerate(FACE_SELECTED_OP_IDX):
            if op_idx < len(face_xy):
                mp_face[out_idx] = face_xy[op_idx]

    return np.concatenate([mp_pose, mp_face, lhand_21, rhand_21]).reshape(-1).astype(np.float32)


def openpose_seq_to_mediapipe(
    pose_seq: np.ndarray,
    face_seq: np.ndarray,
    lhand_seq: np.ndarray,
    rhand_seq: np.ndarray,
) -> np.ndarray:
    """OpenPose-style component sequences -> native MediaPipe sequence."""
    T = pose_seq.shape[0]
    out = np.zeros((T, KEYPOINT_DIM), dtype=np.float32)
    for t in range(T):
        out[t] = openpose_frame_to_mediapipe(
            pose_seq[t],
            face_seq[t],
            lhand_seq[t],
            rhand_seq[t],
        )
    return out
