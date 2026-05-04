"""
Stochastic keypoint augmentation for native MediaPipe sequences with face subset.

Thread-safe: uses numpy.random.default_rng per instance (safe with num_workers > 0).
Training-only: pass augmentor=None for val/test.
"""
from __future__ import annotations

import numpy as np

from core.config import FACE_POINTS, FACE_START, HAND_DIM, HAND_POINTS, LHAND_START, RHAND_START, TOTAL_POINTS

# ── MediaPipe 33pt signing-relevant joint flat indices (x only, y = x+1) ──────
# RShoulder=MP[12] → flat 24, LShoulder=MP[11] → flat 22
_MP_RSHOULDER = 12
_MP_LSHOULDER = 11

# Arm joint pairs for horizontal flip: (left_mp_idx, right_mp_idx)
_FLIP_POSE_PAIRS: list[tuple[int, int]] = [
    (11, 12),  # LShoulder <-> RShoulder
    (13, 14),  # LElbow    <-> RElbow
    (15, 16),  # LWrist    <-> RWrist
    (23, 24),  # LHip      <-> RHip
    (25, 26),  # LKnee     <-> RKnee
    (27, 28),  # LAnkle    <-> RAnkle
    ( 2,  5),  # LEye      <-> REye
    ( 7,  8),  # LEar      <-> REar
    (29, 30),  # LHeel     <-> RHeel
    (31, 32),  # LFootIdx  <-> RFootIdx
]
_FLIP_FACE_PAIRS: list[tuple[int, int]] = [
    (0, 5), (1, 4), (2, 3),
    (6, 12), (7, 11), (8, 10), (9, 13),
    (15, 20),
]

# Arm joint indices for limb scale (flat x-coord index = mp_idx * 2)
_ARM_JOINTS = {
    "R": [(_MP_RSHOULDER, 12), (14, 14), (16, 16)],  # (parent_mp, child_mp)
    "L": [(_MP_LSHOULDER, 11), (13, 13), (15, 15)],
}


class KeypointAugmentor:
    """
    Stochastic augmentation for raw MediaPipe sequences with face subset.

    Each augmentation is applied independently with its own probability.
    Call the instance with a (T, 150) numpy array to get the augmented array.
    """

    def __init__(
        self,
        # temporal
        p_speed:      float = 0.5,  speed_range:  tuple = (0.75, 1.33),
        p_mask:       float = 0.5,  mask_frames:  tuple = (10, 30),  mask_count: tuple = (1, 2),
        p_dropout:    float = 0.3,  dropout_frac: tuple = (0.05, 0.10),
        # spatial -- raw [0,1] coordinate space
        p_noise:      float = 0.8,  noise_sigma:  tuple = (0.005, 0.015),
        p_zoom:       float = 0.5,  zoom_range:   tuple = (0.75, 1.25),
        p_translate:  float = 0.4,  translate_mag: float = 0.08,
        p_rotate:     float = 0.3,  rotate_deg:   tuple = (-12.0, 12.0),
        p_flip:       float = 0.3,
        # misc
        max_frames:   int   = 512,
        rng_seed:     int | None = None,
    ):
        self.p_speed      = p_speed;      self.speed_range   = speed_range
        self.p_mask       = p_mask;       self.mask_frames   = mask_frames
        self.mask_count   = mask_count
        self.p_dropout    = p_dropout;    self.dropout_frac  = dropout_frac
        self.p_noise      = p_noise;      self.noise_sigma   = noise_sigma
        self.p_zoom       = p_zoom;       self.zoom_range    = zoom_range
        self.p_translate  = p_translate;  self.translate_mag = translate_mag
        self.p_rotate     = p_rotate;     self.rotate_deg    = rotate_deg
        self.p_flip       = p_flip
        self.max_frames   = max_frames
        self.rng          = np.random.default_rng(rng_seed)

    def __call__(self, seq: np.ndarray) -> np.ndarray:
        """Apply all augmentations stochastically."""
        seq = seq.astype(np.float32, copy=True)
        r = self.rng

        if r.random() < self.p_speed:
            seq = self._temporal_speed(seq)
        if r.random() < self.p_mask:
            seq = self._time_mask(seq)
        if r.random() < self.p_dropout:
            seq = self._frame_dropout(seq)
        if r.random() < self.p_zoom:
            seq = self._crop_zoom(seq)
        if r.random() < self.p_translate:
            seq = self._translate(seq)
        if r.random() < self.p_rotate:
            seq = self._rotate_2d(seq)
        if r.random() < self.p_flip:
            seq = self._horizontal_flip(seq)
        if r.random() < self.p_noise:
            seq = self._gaussian_noise(seq)

        if len(seq) > self.max_frames:
            seq = seq[:self.max_frames]
        return seq

    # ── Temporal augmentations ────────────────────────────────────────────────

    def _temporal_speed(self, seq: np.ndarray) -> np.ndarray:
        """Resample sequence at random speed in speed_range via linear interpolation."""
        T_orig = len(seq)
        factor = float(self.rng.uniform(*self.speed_range))
        T_new  = max(4, min(self.max_frames, int(round(T_orig / factor))))
        t_old  = np.linspace(0, T_orig - 1, T_orig)
        t_new  = np.linspace(0, T_orig - 1, T_new)
        return np.stack(
            [np.interp(t_new, t_old, seq[:, d]) for d in range(seq.shape[1])],
            axis=1,
        ).astype(np.float32)

    def _time_mask(self, seq: np.ndarray) -> np.ndarray:
        """Zero out 1-2 random windows of consecutive frames (SpecAugment-style)."""
        seq = seq.copy()
        T = len(seq)
        n_masks = int(self.rng.integers(*self.mask_count, endpoint=True))
        size    = int(self.rng.integers(*self.mask_frames, endpoint=True))
        for _ in range(n_masks):
            if T <= size:
                break
            start = int(self.rng.integers(0, T - size))
            seq[start:start + size] = 0.0
        return seq

    def _frame_dropout(self, seq: np.ndarray) -> np.ndarray:
        """Randomly remove p_frac of frames. Minimum 4 frames."""
        T = len(seq)
        frac   = float(self.rng.uniform(*self.dropout_frac))
        n_drop = max(0, min(T - 4, int(round(T * frac))))
        if n_drop == 0:
            return seq
        drop_idx = self.rng.choice(T, size=n_drop, replace=False)
        keep     = np.setdiff1d(np.arange(T), drop_idx)
        return seq[keep]

    # ── Spatial augmentations (raw [0,1] coordinate space) ───────────────────

    def _crop_zoom(self, seq: np.ndarray) -> np.ndarray:
        """
        Simulate different camera distances by remapping coordinates to a
        random crop window of the [0,1] space.
        zoom > 1 = person appears larger (camera closer)
        zoom < 1 = person appears smaller (camera farther)
        Coordinates are clipped to [0, 1].
        """
        zoom = float(self.rng.uniform(*self.zoom_range))
        # Choose crop window center randomly (avoid pushing person fully out of frame)
        cx = float(self.rng.uniform(0.25, 0.75))
        cy = float(self.rng.uniform(0.20, 0.80))
        half = 0.5 / zoom  # half-width of the crop in [0,1] space

        x_min = cx - half
        x_max = cx + half
        y_min = cy - half
        y_max = cy + half

        out = seq.copy().reshape(len(seq), TOTAL_POINTS, 2)
        out[:, :, 0] = (out[:, :, 0] - x_min) / (x_max - x_min)
        out[:, :, 1] = (out[:, :, 1] - y_min) / (y_max - y_min)
        return np.clip(out.reshape(len(seq), -1), 0.0, 1.0).astype(np.float32)

    def _translate(self, seq: np.ndarray) -> np.ndarray:
        """Shift all coordinates by a random offset. Clips to [0, 1]."""
        dx = float(self.rng.uniform(-self.translate_mag, self.translate_mag))
        dy = float(self.rng.uniform(-self.translate_mag, self.translate_mag))
        out = seq.copy().reshape(len(seq), TOTAL_POINTS, 2)
        out[:, :, 0] += dx
        out[:, :, 1] += dy
        return np.clip(out.reshape(len(seq), -1), 0.0, 1.0).astype(np.float32)

    def _rotate_2d(self, seq: np.ndarray) -> np.ndarray:
        """
        Rotate all keypoints around the body center (shoulder midpoint per frame).
        Clips to [0, 1] after rotation.
        """
        angle_rad = float(self.rng.uniform(*self.rotate_deg)) * np.pi / 180.0
        cos_a, sin_a = np.cos(angle_rad), np.sin(angle_rad)
        R = np.array([[cos_a, -sin_a], [sin_a, cos_a]], dtype=np.float32)

        out = seq.copy().reshape(len(seq), TOTAL_POINTS, 2)
        pose = out[:, :33, :]
        # Compute per-frame body center from shoulders
        center = (pose[:, _MP_RSHOULDER, :] + pose[:, _MP_LSHOULDER, :]) / 2.0  # (T, 2)
        out -= center[:, None, :]             # center at origin
        out  = out @ R.T                      # rotate
        out += center[:, None, :]             # restore
        return np.clip(out.reshape(len(seq), -1), 0.0, 1.0).astype(np.float32)

    def _horizontal_flip(self, seq: np.ndarray) -> np.ndarray:
        """
        Mirror all x-coordinates around the frame center (x -> 1 - x).
        Swap left <-> right arm joints and hand blocks.
        """
        out = seq.copy().reshape(len(seq), TOTAL_POINTS, 2)

        # Flip all x
        out[:, :, 0] = 1.0 - out[:, :, 0]

        # Swap pose joint pairs
        for li, ri in _FLIP_POSE_PAIRS:
            tmp = out[:, li, :].copy()
            out[:, li, :] = out[:, ri, :]
            out[:, ri, :] = tmp

        face_start = FACE_START // 2
        lhand_start = LHAND_START // 2
        rhand_start = RHAND_START // 2

        for li, ri in _FLIP_FACE_PAIRS:
            tmp = out[:, face_start + li, :].copy()
            out[:, face_start + li, :] = out[:, face_start + ri, :]
            out[:, face_start + ri, :] = tmp

        tmp = out[:, lhand_start:lhand_start + HAND_POINTS, :].copy()
        out[:, lhand_start:lhand_start + HAND_POINTS, :] = out[:, rhand_start:rhand_start + HAND_POINTS, :]
        out[:, rhand_start:rhand_start + HAND_POINTS, :] = tmp

        return out.reshape(len(seq), -1).astype(np.float32)

    def _gaussian_noise(self, seq: np.ndarray) -> np.ndarray:
        """Add i.i.d. Gaussian noise to all coordinates. Clips to [0, 1]."""
        sigma = float(self.rng.uniform(*self.noise_sigma))
        noise = self.rng.normal(0.0, sigma, size=seq.shape).astype(np.float32)
        return np.clip(seq + noise, 0.0, 1.0).astype(np.float32)
