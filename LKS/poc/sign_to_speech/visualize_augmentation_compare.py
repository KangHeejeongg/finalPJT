from __future__ import annotations

import argparse
import csv
import random
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.config import CACHE_DIR, MALMOONGCHI_DIR, OUTPUTS_DIR, get_sentence_video_zips
from core.data_utils.augment import KeypointAugmentor
from core.data_utils.distribution_alignment import sequence_distribution_stats
from core.data_utils.sequence_masking import apply_lower_body_pose_mask
from core.data_utils.signer_keypoints_loader import load_signer_keypoints_json
from poc.sign_to_speech.render_cache_overlays import _build_video_index, _fit_width, _pad_height, _video_capture_from_zip
from poc.sign_to_speech.visualize_dataset_samples import _build_mal_video_index
from poc.sign_to_speech.visualize_keypoints import _add_label, _blank_canvas, _overlay_mal_native, _overlay_native


def _pick_frame_indices(length: int, n_frames: int) -> list[int]:
    if length <= 1:
        return [0]
    idx = np.linspace(0, length - 1, num=min(n_frames, length), dtype=int)
    return sorted(set(idx.tolist()))


def _overlay(dataset: str, vec: np.ndarray) -> np.ndarray:
    canvas = _blank_canvas(480, 360)
    if dataset == "mal":
        return _overlay_mal_native(canvas, vec)
    return _overlay_native(canvas, vec)


def _overlay_on_frame(dataset: str, frame: np.ndarray, vec: np.ndarray) -> np.ndarray:
    if dataset == "mal":
        return _overlay_mal_native(frame, vec)
    return _overlay_native(frame, vec)


def _compose_triptych(raw_bgr: np.ndarray, orig_bgr: np.ndarray, aug_bgr: np.ndarray) -> np.ndarray:
    cols = [_fit_width(raw_bgr, 480), _fit_width(orig_bgr, 480), _fit_width(aug_bgr, 480)]
    canvas_h = max(c.shape[0] for c in cols)
    cols = [_pad_height(c, canvas_h) for c in cols]
    _add_label(cols[0], "raw video")
    _add_label(cols[1], "original overlay")
    _add_label(cols[2], "augmented overlay")
    sep = np.full((canvas_h, 12, 3), 230, dtype=np.uint8)
    return np.concatenate([cols[0], sep, cols[1], sep.copy(), cols[2]], axis=1)


def _save_grid(dataset: str, name: str, seq: np.ndarray, aug_seq: np.ndarray, out_path: Path, n_frames: int) -> None:
    rows = []
    total_frames = len(seq)
    for frame_idx in _pick_frame_indices(total_frames, n_frames):
        left = _overlay(dataset, seq[frame_idx])
        right = _overlay(dataset, aug_seq[min(frame_idx, len(aug_seq) - 1)])
        _add_label(left, f"{name} | original | {frame_idx + 1}/{len(seq)}")
        _add_label(right, f"{name} | augmented | {min(frame_idx, len(aug_seq) - 1) + 1}/{len(aug_seq)}")
        sep = np.full((left.shape[0], 12, 3), 230, dtype=np.uint8)
        rows.append(np.concatenate([left, sep, right], axis=1))
    grid = np.concatenate(rows, axis=0)
    ok, encoded = cv2.imencode(out_path.suffix or ".png", grid)
    if not ok:
        raise RuntimeError(f"failed to encode image: {out_path}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(encoded.tobytes())


def _save_video_overlay_grid(
    dataset: str,
    name: str,
    raw_frames: list[np.ndarray],
    seq: np.ndarray,
    aug_seq: np.ndarray,
    out_path: Path,
    n_frames: int,
) -> None:
    rows = []
    total_frames = min(len(raw_frames), len(seq))
    for frame_idx in _pick_frame_indices(total_frames, n_frames):
        raw = raw_frames[frame_idx]
        orig = _overlay_on_frame(dataset, raw.copy(), seq[frame_idx])
        aug = _overlay_on_frame(dataset, raw.copy(), aug_seq[min(frame_idx, len(aug_seq) - 1)])
        rows.append(_compose_triptych(raw, orig, aug))
    grid = np.concatenate(rows, axis=0)
    ok, encoded = cv2.imencode(out_path.suffix or ".png", grid)
    if not ok:
        raise RuntimeError(f"failed to encode image: {out_path}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(encoded.tobytes())


def _load_aihub_samples(limit: int, rng: random.Random) -> list[dict[str, object]]:
    files = [p for p in sorted(CACHE_DIR.glob("NIA_SL_SEN*.npy")) if np.load(p, mmap_mode="r").shape[1] == 192]
    picks = rng.sample(files, k=min(limit, len(files)))
    return [{"dataset": "aihub", "name": p.stem, "seq": np.load(p), "path": p} for p in picks]


def _load_mal_samples(limit: int, rng: random.Random) -> list[dict[str, object]]:
    files = [p for p in sorted(CACHE_DIR.glob("mal_*.npy")) if np.load(p, mmap_mode="r").shape[1] == 192]
    picks = rng.sample(files, k=min(limit, len(files)))
    return [
        {
            "dataset": "mal",
            "name": p.stem,
            "sample_id": p.stem.replace("mal_", "", 1),
            "seq": np.load(p),
            "path": p,
        }
        for p in picks
    ]


def _load_signer_samples(json_dir: Path, limit: int, rng: random.Random) -> list[dict[str, object]]:
    files = sorted(json_dir.glob("*.json"))
    picks = rng.sample(files, k=min(limit, len(files)))
    out: list[dict[str, object]] = []
    for path in picks:
        seq, stats = load_signer_keypoints_json(path)
        if seq is None:
            continue
        out.append({"dataset": "signer", "name": path.stem, "seq": seq, "path": path, "stats": stats})
    return out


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


def _stats_row(sample: dict[str, object], base_seq: np.ndarray, aug_seq: np.ndarray) -> dict[str, object]:
    base = sequence_distribution_stats(base_seq)
    aug = sequence_distribution_stats(aug_seq)
    return {
        "dataset": sample["dataset"],
        "name": sample["name"],
        "base_frames": len(base_seq),
        "aug_frames": len(aug_seq),
        "base_center_y": round(base["center_y_mean"], 6),
        "aug_center_y": round(aug["center_y_mean"], 6),
        "base_shoulder_w": round(base["shoulder_w_mean"], 6),
        "aug_shoulder_w": round(aug["shoulder_w_mean"], 6),
        "base_hand_energy": round(base["hand_energy"], 6),
        "aug_hand_energy": round(aug["hand_energy"], 6),
        "source_path": str(sample["path"]),
    }


def _load_raw_frames(zip_path: Path, entry_name: str, target_len: int) -> list[np.ndarray]:
    frames: list[np.ndarray] = []
    with _video_capture_from_zip(zip_path, entry_name) as cap:
        if not cap.isOpened():
            return frames
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if frame_count <= 0:
            return frames
        target_frame_idx = np.linspace(0, frame_count - 1, num=target_len, dtype=np.int32)
        current = 0
        for video_idx in target_frame_idx:
            frame = None
            while current <= video_idx:
                ret, frame = cap.read()
                if not ret:
                    frame = None
                    break
                current += 1
            if frame is None:
                break
            frames.append(frame)
    return frames


def _raw_frames_for_sample(
    sample: dict[str, object],
    video_index: dict[str, tuple[Path, str]] | None,
    mal_index: dict[str, tuple[Path, str, str]] | None,
) -> list[np.ndarray] | None:
    if sample["dataset"] == "aihub" and video_index is not None:
        key = str(sample["name"])
        if key in video_index:
            zip_path, entry_name = video_index[key]
            return _load_raw_frames(zip_path, entry_name, len(sample["seq"]))
    if sample["dataset"] == "mal" and mal_index is not None:
        sample_id = str(sample["sample_id"])
        if sample_id in mal_index:
            zip_path, _json_entry, mp4_entry = mal_index[sample_id]
            return _load_raw_frames(zip_path, mp4_entry, len(sample["seq"]))
    return None


def _save_overlay_mp4(
    dataset: str,
    raw_frames: list[np.ndarray],
    seq: np.ndarray,
    aug_seq: np.ndarray,
    out_path: Path,
    fps: float,
) -> None:
    writer = None
    try:
        total_frames = min(len(raw_frames), len(seq))
        for frame_idx in range(total_frames):
            raw = raw_frames[frame_idx]
            orig = _overlay_on_frame(dataset, raw.copy(), seq[frame_idx])
            aug = _overlay_on_frame(dataset, raw.copy(), aug_seq[min(frame_idx, len(aug_seq) - 1)])
            composed = _compose_triptych(raw, orig, aug)
            if writer is None:
                h, w = composed.shape[:2]
                writer = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
                if not writer.isOpened():
                    raise RuntimeError(f"failed to open writer: {out_path}")
            writer.write(composed)
    finally:
        if writer is not None:
            writer.release()


def _save_signer_overlay_mp4(
    seq: np.ndarray,
    aug_seq: np.ndarray,
    out_path: Path,
    fps: float,
) -> None:
    writer = None
    try:
        total_frames = min(len(seq), len(aug_seq))
        for frame_idx in range(total_frames):
            raw = _blank_canvas(960, 720)
            orig = _overlay_on_frame("signer", raw.copy(), seq[frame_idx])
            aug = _overlay_on_frame("signer", raw.copy(), aug_seq[frame_idx])
            composed = _compose_triptych(raw, orig, aug)
            if writer is None:
                h, w = composed.shape[:2]
                writer = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
                if not writer.isOpened():
                    raise RuntimeError(f"failed to open writer: {out_path}")
            writer.write(composed)
    finally:
        if writer is not None:
            writer.release()


def main() -> None:
    parser = argparse.ArgumentParser(description="Visualize original vs augmented sequences by dataset.")
    parser.add_argument("--dataset", choices=["aihub", "mal", "signer"], required=True)
    parser.add_argument("--n_samples", type=int, default=6)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--frames", type=int, default=6)
    parser.add_argument("--signer-dir", type=Path, default=None, dest="signer_dir")
    parser.add_argument("--out_dir", type=Path, default=OUTPUTS_DIR / "augmentation_compare")
    parser.add_argument("--save-mp4", action="store_true", dest="save_mp4")
    parser.add_argument("--fps", type=float, default=12.0)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    samples = _collect_samples(args.dataset, args.n_samples, rng, args.signer_dir)
    if not samples:
        raise SystemExit(f"no samples found for dataset={args.dataset}")

    augmentor = KeypointAugmentor(max_frames=512, rng_seed=args.seed)
    out_dir = args.out_dir / args.dataset
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    video_index = None
    mal_index = None
    if args.dataset == "aihub":
        video_index = _build_video_index(get_sentence_video_zips())
    elif args.dataset == "mal" and MALMOONGCHI_DIR.exists():
        mal_index = _build_mal_video_index()

    print(f"[dataset] {args.dataset} samples={len(samples)}")
    for idx, sample in enumerate(samples, start=1):
        raw_seq = np.asarray(sample["seq"], dtype=np.float32)
        base_seq, _ = apply_lower_body_pose_mask(raw_seq)
        aug_seq = augmentor(base_seq)
        aug_seq, _ = apply_lower_body_pose_mask(aug_seq)
        name = str(sample["name"])
        png_path = out_dir / f"{name}_aug_compare.png"
        mp4_path = out_dir / f"{name}_aug_compare.mp4"
        raw_frames = _raw_frames_for_sample(sample, video_index, mal_index)
        if raw_frames:
            _save_video_overlay_grid(str(sample["dataset"]), name, raw_frames, base_seq, aug_seq, png_path, args.frames)
            if args.save_mp4:
                _save_overlay_mp4(str(sample["dataset"]), raw_frames, base_seq, aug_seq, mp4_path, args.fps)
        else:
            _save_grid(str(sample["dataset"]), name, base_seq, aug_seq, png_path, args.frames)
            if args.save_mp4 and str(sample["dataset"]) == "signer":
                _save_signer_overlay_mp4(base_seq, aug_seq, mp4_path, args.fps)
        rows.append(_stats_row(sample, base_seq, aug_seq))
        print(f"  [{idx}/{len(samples)}] {name} saved={png_path.name}")

    csv_path = out_dir / f"{args.dataset}_augmentation_summary.csv"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"[output] dir={out_dir}")
    print(f"[output] summary={csv_path}")


if __name__ == "__main__":
    main()
