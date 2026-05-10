from __future__ import annotations

import argparse
import csv
import random
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.config import CACHE_DIR, OUTPUTS_DIR
from core.data_utils.distribution_alignment import sequence_distribution_stats
from core.data_utils.sequence_masking import apply_idle_hand_mask, apply_signing_focus_mask
from core.data_utils.signer_keypoints_loader import load_signer_keypoints_json
from poc.sign_to_speech.render_cache_overlays import _build_video_index, _video_capture_from_zip
from poc.sign_to_speech.visualize_dataset_samples import _build_mal_video_index
from poc.sign_to_speech.visualize_keypoints import _add_label, _blank_canvas, _overlay_mal_native, _overlay_native
from core.config import MALMOONGCHI_DIR, get_sentence_video_zips


def _pick_frame_indices(length: int, n_frames: int) -> list[int]:
    if length <= 1:
        return [0]
    idx = np.linspace(0, length - 1, num=min(n_frames, length), dtype=int)
    return sorted(set(idx.tolist()))


def _render_cell(vec: np.ndarray, title: str, frame_idx: int, total_frames: int, dataset: str = "aihub") -> np.ndarray:
    canvas = _blank_canvas(480, 360)
    overlaid = _overlay_mal_native(canvas, vec) if dataset == "mal" else _overlay_native(canvas, vec)
    _add_label(overlaid, f"{title} | f {frame_idx + 1}/{total_frames}")
    return overlaid


def _save_grid(
    dataset: str,
    name: str,
    sequences: list[tuple[str, np.ndarray]],
    out_path: Path,
    n_frames: int,
) -> None:
    total_frames = len(sequences[0][1])
    rows = []
    for frame_idx in _pick_frame_indices(total_frames, n_frames=n_frames):
        cols = [_render_cell(seq[frame_idx], f"{name} | {label}", frame_idx, total_frames, dataset=dataset) for label, seq in sequences]
        rows.append(np.concatenate(cols, axis=1))
    grid = np.concatenate(rows, axis=0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(out_path.suffix or ".png", grid)
    if not ok:
        raise RuntimeError(f"failed to encode image: {out_path}")
    out_path.write_bytes(encoded.tobytes())


def _fit_width(img: np.ndarray, width: int) -> np.ndarray:
    h, w = img.shape[:2]
    if w == width:
        return img
    out_h = max(1, int(round(h * width / w)))
    return cv2.resize(img, (width, out_h), interpolation=cv2.INTER_AREA)


def _pad_height(img: np.ndarray, height: int) -> np.ndarray:
    h, w = img.shape[:2]
    if h == height:
        return img
    if h > height:
        return cv2.resize(img, (w, height), interpolation=cv2.INTER_AREA)
    pad_top = (height - h) // 2
    pad_bottom = height - h - pad_top
    return cv2.copyMakeBorder(img, pad_top, pad_bottom, 0, 0, cv2.BORDER_CONSTANT, value=(245, 245, 245))


def _compose_triptych(raw_bgr: np.ndarray, orig_bgr: np.ndarray, masked_bgr: np.ndarray) -> np.ndarray:
    cols = [_fit_width(raw_bgr, 480), _fit_width(orig_bgr, 480), _fit_width(masked_bgr, 480)]
    canvas_h = max(c.shape[0] for c in cols)
    cols = [_pad_height(c, canvas_h) for c in cols]
    _add_label(cols[0], "raw video")
    _add_label(cols[1], "original overlay")
    _add_label(cols[2], "focus masked overlay")
    sep = np.full((canvas_h, 12, 3), 230, dtype=np.uint8)
    return np.concatenate([cols[0], sep, cols[1], sep.copy(), cols[2]], axis=1)


def _load_aihub_samples(limit: int, rng: random.Random) -> list[dict[str, object]]:
    files = []
    for path in sorted(CACHE_DIR.glob("NIA_SL_SEN*.npy")):
        try:
            arr = np.load(path, mmap_mode="r")
        except Exception:
            continue
        if arr.ndim == 2 and arr.shape[1] == 192:
            files.append(path)
    picks = rng.sample(files, k=min(limit, len(files)))
    return [{"dataset": "aihub", "name": p.stem, "seq": np.load(p), "path": p} for p in picks]


def _load_mal_samples(limit: int, rng: random.Random) -> list[dict[str, object]]:
    files = []
    for path in sorted(CACHE_DIR.glob("mal_*.npy")):
        try:
            arr = np.load(path, mmap_mode="r")
        except Exception:
            continue
        if arr.ndim == 2 and arr.shape[1] == 192:
            files.append(path)
    picks = rng.sample(files, k=min(limit, len(files)))
    return [{"dataset": "mal", "name": p.stem, "seq": np.load(p), "path": p} for p in picks]


def _load_signer_samples(json_dir: Path, limit: int, rng: random.Random) -> list[dict[str, object]]:
    files = sorted(json_dir.glob("*.json"))
    picks = rng.sample(files, k=min(limit, len(files)))
    rows: list[dict[str, object]] = []
    for path in picks:
        seq, stats = load_signer_keypoints_json(path)
        if seq is None:
            continue
        rows.append({"dataset": "signer", "name": path.stem, "seq": seq, "path": path, "load_stats": stats})
    return rows


def _collect_samples(dataset: str, limit: int, rng: random.Random, signer_dir: Path | None) -> list[dict[str, object]]:
    if dataset == "aihub":
        return _load_aihub_samples(limit, rng)
    if dataset == "mal":
        return _load_mal_samples(limit, rng)
    if dataset == "signer":
        if signer_dir is None:
            raise SystemExit("--signer-dir is required when dataset=signer")
        return _load_signer_samples(signer_dir, limit, rng)
    raise ValueError(f"unsupported dataset: {dataset}")


def _sample_row(
    sample: dict[str, object],
    hand_stats: dict[str, float],
    focus_stats: dict[str, float],
) -> dict[str, object]:
    seq = sample["seq"]
    original = sequence_distribution_stats(seq)
    return {
        "dataset": sample["dataset"],
        "name": sample["name"],
        "frames": len(seq),
        "left_idle_ratio": round(hand_stats["left_idle_ratio"], 6),
        "right_idle_ratio": round(hand_stats["right_idle_ratio"], 6),
        "left_idle_frames": int(hand_stats["left_idle_frames"]),
        "right_idle_frames": int(hand_stats["right_idle_frames"]),
        "left_low_hand_point_ratio": round(focus_stats.get("left_low_hand_point_ratio", 0.0), 6),
        "right_low_hand_point_ratio": round(focus_stats.get("right_low_hand_point_ratio", 0.0), 6),
        "lower_body_pose_points": int(focus_stats["lower_body_pose_points"]),
        "center_y_mean": round(original["center_y_mean"], 6),
        "shoulder_w_mean": round(original["shoulder_w_mean"], 6),
        "hand_energy": round(original["hand_energy"], 6),
        "source_path": str(sample["path"]),
    }


def _render_overlay_mp4_aihub(
    sample: dict[str, object],
    focus_masked: np.ndarray,
    out_path: Path,
    video_index: dict[str, tuple[Path, str]],
    fps: float = 12.0,
) -> bool:
    key = str(sample["name"])
    if key not in video_index:
        return False
    zip_path, entry_name = video_index[key]
    seq = sample["seq"]
    with _video_capture_from_zip(zip_path, entry_name) as cap:
        if not cap.isOpened():
            return False
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if frame_count <= 0:
            return False
        target_frame_idx = np.linspace(0, frame_count - 1, num=len(seq), dtype=np.int32)
        writer = None
        try:
            current = 0
            for seq_idx, video_idx in enumerate(target_frame_idx):
                while current <= video_idx:
                    ret, frame = cap.read()
                    if not ret:
                        frame = None
                        break
                    current += 1
                if frame is None:
                    break
                original_overlay = _overlay_native(frame, seq[seq_idx])
                masked_overlay = _overlay_native(frame, focus_masked[seq_idx])
                composed = _compose_triptych(frame, original_overlay, masked_overlay)
                if writer is None:
                    h, w = composed.shape[:2]
                    writer = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
                    if not writer.isOpened():
                        return False
                writer.write(composed)
        finally:
            if writer is not None:
                writer.release()
    return True


def _render_overlay_mp4_mal(
    sample: dict[str, object],
    focus_masked: np.ndarray,
    out_path: Path,
    mal_index: dict[str, tuple[Path, str, str]],
    fps: float = 12.0,
) -> bool:
    sample_id = str(sample["name"]).replace("mal_", "", 1)
    if sample_id not in mal_index:
        return False
    zip_path, _json_entry, mp4_entry = mal_index[sample_id]
    seq = sample["seq"]
    with _video_capture_from_zip(zip_path, mp4_entry) as cap:
        if not cap.isOpened():
            return False
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if frame_count <= 0:
            return False
        target_frame_idx = np.linspace(0, frame_count - 1, num=len(seq), dtype=np.int32)
        writer = None
        try:
            current = 0
            for seq_idx, video_idx in enumerate(target_frame_idx):
                while current <= video_idx:
                    ret, frame = cap.read()
                    if not ret:
                        frame = None
                        break
                    current += 1
                if frame is None:
                    break
                original_overlay = _overlay_mal_native(frame, seq[seq_idx])
                masked_overlay = _overlay_mal_native(frame, focus_masked[seq_idx])
                composed = _compose_triptych(frame, original_overlay, masked_overlay)
                if writer is None:
                    h, w = composed.shape[:2]
                    writer = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
                    if not writer.isOpened():
                        return False
                writer.write(composed)
        finally:
            if writer is not None:
                writer.release()
    return True


def _render_overlay_mp4_signer(
    sample: dict[str, object],
    focus_masked: np.ndarray,
    out_path: Path,
    fps: float = 12.0,
) -> bool:
    seq = sample["seq"]
    writer = None
    try:
        for seq_idx in range(len(seq)):
            raw_canvas = _blank_canvas(960, 720)
            original_overlay = _overlay_native(raw_canvas, seq[seq_idx])
            masked_overlay = _overlay_native(raw_canvas, focus_masked[seq_idx])
            composed = _compose_triptych(raw_canvas, original_overlay, masked_overlay)
            if writer is None:
                h, w = composed.shape[:2]
                writer = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
                if not writer.isOpened():
                    return False
            writer.write(composed)
    finally:
        if writer is not None:
            writer.release()
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Random-sample signing-focus mask visualizer by dataset.")
    parser.add_argument("--dataset", choices=["aihub", "mal", "signer"], required=True)
    parser.add_argument("--n_samples", type=int, default=6)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--frames", type=int, default=6, help="rows per sample grid")
    parser.add_argument("--out_dir", type=Path, default=OUTPUTS_DIR / "signing_focus_mask_samples")
    parser.add_argument("--signer-dir", type=Path, default=None, dest="signer_dir")
    parser.add_argument("--save-mp4", action="store_true", dest="save_mp4")
    parser.add_argument("--fps", type=float, default=12.0)
    parser.add_argument("--wrist-margin", type=float, default=0.04, dest="wrist_margin")
    parser.add_argument("--motion-threshold", type=float, default=0.006, dest="motion_threshold")
    parser.add_argument("--min-run", type=int, default=4, dest="min_run")
    parser.add_argument("--require-other-active", action="store_true", dest="require_other_active")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    samples = _collect_samples(args.dataset, args.n_samples, rng, args.signer_dir)
    if not samples:
        raise SystemExit(f"no samples found for dataset={args.dataset}")

    out_dir = args.out_dir / args.dataset
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    video_index = None
    mal_index = None
    if args.save_mp4 and args.dataset == "aihub":
        video_index = _build_video_index(get_sentence_video_zips())
    if args.save_mp4 and args.dataset == "mal" and MALMOONGCHI_DIR.exists():
        mal_index = _build_mal_video_index()

    print(f"[dataset] {args.dataset}  samples={len(samples)}")
    for idx, sample in enumerate(samples, start=1):
        seq = sample["seq"]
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
        name = str(sample["name"])
        png_path = out_dir / f"{name}_grid.png"
        mp4_path = out_dir / f"{name}_overlay.mp4"
        _save_grid(
            str(sample["dataset"]),
            name,
            [
                ("original", seq),
                ("hand_masked", hand_masked),
                ("focus_masked", focus_masked),
            ],
            png_path,
            n_frames=args.frames,
        )
        if args.save_mp4:
            if args.dataset == "aihub" and video_index is not None:
                _render_overlay_mp4_aihub(sample, focus_masked, mp4_path, video_index, fps=args.fps)
            elif args.dataset == "mal" and mal_index is not None:
                _render_overlay_mp4_mal(sample, focus_masked, mp4_path, mal_index, fps=args.fps)
            elif args.dataset == "signer":
                _render_overlay_mp4_signer(sample, focus_masked, mp4_path, fps=args.fps)
        rows.append(_sample_row(sample, hand_stats, focus_stats))
        print(
            f"  [{idx}/{len(samples)}] {name} "
            f"left_idle={hand_stats['left_idle_ratio']:.2%} "
            f"right_idle={hand_stats['right_idle_ratio']:.2%} "
            f"left_low={focus_stats.get('left_low_hand_point_ratio', 0.0):.2%} "
            f"right_low={focus_stats.get('right_low_hand_point_ratio', 0.0):.2%} "
            f"saved={png_path.name}"
        )

    csv_path = out_dir / f"{args.dataset}_summary.csv"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"[output] dir={out_dir}")
    print(f"[output] summary={csv_path}")


if __name__ == "__main__":
    main()
