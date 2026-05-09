from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.config import OUTPUTS_DIR
from core.data_utils.distribution_alignment import sequence_distribution_stats
from core.data_utils.sequence_masking import (
    apply_idle_hand_mask,
    apply_signing_focus_mask,
)
from core.data_utils.signer_keypoints_loader import load_signer_keypoints_json
from poc.sign_to_speech.visualize_keypoints import _add_label, _blank_canvas, _overlay_native


def _pick_frame_indices(length: int, n_frames: int) -> list[int]:
    if length <= 1:
        return [0]
    idx = np.linspace(0, length - 1, num=min(n_frames, length), dtype=int)
    return sorted(set(idx.tolist()))


def _render_cell(vec: np.ndarray, title: str, frame_idx: int, total_frames: int) -> np.ndarray:
    canvas = _blank_canvas(480, 360)
    overlaid = _overlay_native(canvas, vec)
    _add_label(overlaid, f"{title} | f {frame_idx + 1}/{total_frames}")
    return overlaid


def _save_grid(
    sequences: list[tuple[str, np.ndarray]],
    out_path: Path,
    n_frames: int,
) -> None:
    total_frames = len(sequences[0][1])
    frame_indices = _pick_frame_indices(total_frames, n_frames=n_frames)
    rows = []
    for frame_idx in frame_indices:
        cols = [
            _render_cell(seq[frame_idx], name, frame_idx, total_frames)
            for name, seq in sequences
        ]
        rows.append(np.concatenate(cols, axis=1))
    grid = np.concatenate(rows, axis=0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), grid)


def _save_video(
    sequences: list[tuple[str, np.ndarray]],
    out_path: Path,
    fps: float,
) -> None:
    total_frames = len(sequences[0][1])
    writer = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (1440, 360))
    if not writer.isOpened():
        raise RuntimeError(f"failed to open video writer: {out_path}")
    try:
        for frame_idx in range(total_frames):
            cols = [
                _render_cell(seq[frame_idx], name, frame_idx, total_frames)
                for name, seq in sequences
            ]
            writer.write(np.concatenate(cols, axis=1))
    finally:
        writer.release()


def _print_stats(name: str, seq: np.ndarray) -> None:
    dist = sequence_distribution_stats(seq)
    print(
        f"  [{name}] T={len(seq)} center_y={dist['center_y_mean']:.4f} "
        f"shoulder_w={dist['shoulder_w_mean']:.4f} hand_energy={dist['hand_energy']:.5f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Visualize idle-hand / lower-body masking on signer JSON.")
    parser.add_argument("--json", type=Path, required=True, help="signer_keypoints JSON path")
    parser.add_argument("--out_dir", type=Path, default=OUTPUTS_DIR / "signing_focus_mask")
    parser.add_argument("--frames", type=int, default=6, help="number of rows in PNG grid")
    parser.add_argument("--fps", type=float, default=12.0)
    parser.add_argument("--wrist-margin", type=float, default=0.04, dest="wrist_margin")
    parser.add_argument("--motion-threshold", type=float, default=0.006, dest="motion_threshold")
    parser.add_argument("--min-run", type=int, default=4, dest="min_run")
    parser.add_argument("--require-other-active", action="store_true", dest="require_other_active")
    args = parser.parse_args()

    seq, load_stats = load_signer_keypoints_json(args.json)
    if seq is None:
        raise SystemExit(f"usable frames not found: {load_stats}")

    hand_masked, hand_stats = apply_idle_hand_mask(
        seq,
        wrist_margin=args.wrist_margin,
        motion_threshold=args.motion_threshold,
        min_run=args.min_run,
        require_other_active=args.require_other_active,
    )
    focus_masked, focus_stats = apply_signing_focus_mask(
        seq,
        wrist_margin=args.wrist_margin,
        motion_threshold=args.motion_threshold,
        min_run=args.min_run,
        require_other_active=args.require_other_active,
        mask_lower_body=True,
    )

    sequences = [
        ("original", seq),
        ("hand_masked", hand_masked),
        ("focus_masked", focus_masked),
    ]

    stem = args.json.stem
    out_dir = args.out_dir / stem
    png_path = out_dir / f"{stem}_grid.png"
    mp4_path = out_dir / f"{stem}_compare.mp4"

    _save_grid(sequences, png_path, n_frames=args.frames)
    _save_video(sequences, mp4_path, fps=args.fps)

    print("INPUT")
    print(
        f"  frames={load_stats['input_frames']} used={load_stats['used_frames']} "
        f"left_missing={load_stats['left_hand_missing_ratio']:.2%} "
        f"right_missing={load_stats['right_hand_missing_ratio']:.2%}"
    )
    print("MASK")
    print(
        f"  left_idle={hand_stats['left_idle_frames']:.0f} ({hand_stats['left_idle_ratio']:.2%}) "
        f"right_idle={hand_stats['right_idle_frames']:.0f} ({hand_stats['right_idle_ratio']:.2%}) "
        f"lower_body_points={focus_stats['lower_body_pose_points']:.0f}"
    )
    print("DISTRIBUTION")
    for name, arr in sequences:
        _print_stats(name, arr)
    print("OUTPUT")
    print(f"  png={png_path}")
    print(f"  mp4={mp4_path}")


if __name__ == "__main__":
    main()
