from __future__ import annotations

import argparse
import csv
import random
import zipfile
from datetime import datetime
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from core.config import CACHE_DIR, OUTPUTS_DIR, MALMOONGCHI_DIR, get_sentence_video_zips
from core.data_utils.distribution_alignment import sequence_distribution_stats
from core.data_utils.signer_keypoints_loader import load_signer_keypoints_json
from poc.sign_to_speech.visualize_keypoints import (
    _JOINT_NAMES,
    _KEY_JOINTS,
    _add_label,
    _blank_canvas,
    _overlay_mal_native,
    _overlay_native,
)
from poc.sign_to_speech.render_cache_overlays import _build_video_index, _compose_frame, _video_capture_from_zip


def _pick_even_frame_indices(T: int, n: int = 5) -> list[int]:
    if T <= 1:
        return [0]
    idx = np.linspace(0, T - 1, num=min(n, T), dtype=int)
    return sorted(set(idx.tolist()))


def _overlay_for_sample(frame: np.ndarray, sample: dict, vec: np.ndarray) -> np.ndarray:
    if sample["source"] == "malmoongchi":
        return _overlay_mal_native(frame, vec)
    return _overlay_native(frame, vec)


def _load_aihub_samples(n_samples: int, rng: random.Random, names: list[str] | None = None) -> list[dict]:
    files = [p for p in sorted(CACHE_DIR.glob("NIA_SL_SEN*.npy")) if np.load(p, mmap_mode="r").shape[1] == 192]
    if names:
        wanted = set(names)
        picks = [p for p in files if p.stem in wanted]
    else:
        picks = rng.sample(files, k=min(n_samples, len(files)))
    return [{"name": p.stem, "seq": np.load(p), "source": "aihub", "path": p} for p in picks]


def _load_mal_samples(n_samples: int, rng: random.Random, stems: list[str] | None = None) -> list[dict]:
    files = [p for p in sorted(CACHE_DIR.glob("mal_*.npy")) if np.load(p, mmap_mode="r").shape[1] == 192]
    if stems:
        wanted = {f"mal_{stem}" if not stem.startswith("mal_") else stem for stem in stems}
        picks = [p for p in files if p.stem in wanted]
    else:
        picks = rng.sample(files, k=min(n_samples, len(files)))
    return [
        {
            "name": p.stem,
            "seq": np.load(p),
            "source": "malmoongchi",
            "path": p,
            "sample_id": p.stem.replace("mal_", "", 1),
        }
        for p in picks
    ]


def _load_signer_samples(json_dir: Path, n_samples: int, rng: random.Random, names: list[str] | None = None) -> list[dict]:
    files = sorted(json_dir.glob("*.json"))
    if names:
        wanted = set(names)
        picks = [p for p in files if p.stem in wanted or p.name in wanted]
    else:
        picks = rng.sample(files, k=min(n_samples, len(files)))
    out = []
    for p in picks:
        seq, stats = load_signer_keypoints_json(p)
        if seq is None:
            continue
        out.append({"name": p.stem, "seq": seq, "source": "signer", "stats": stats, "path": p})
    return out


def _sample_summary(sample: dict) -> dict[str, object]:
    seq = sample["seq"]
    dist = sequence_distribution_stats(seq)
    lhand = seq[:, 108:150].reshape(len(seq), 21, 2)
    rhand = seq[:, 150:].reshape(len(seq), 21, 2)
    face = seq[:, 66:108].reshape(len(seq), 21, 2)
    pose = seq[:, :66].reshape(len(seq), 33, 2)
    hand_std = float(np.concatenate([lhand, rhand], axis=1).reshape(len(seq), -1).std())
    return {
        "source": sample["source"],
        "name": sample["name"],
        "seq_len": len(seq),
        "center_x_mean": round(dist["center_x_mean"], 6),
        "center_y_mean": round(dist["center_y_mean"], 6),
        "shoulder_w_mean": round(dist["shoulder_w_mean"], 6),
        "x_std": round(dist["x_std"], 6),
        "y_std": round(dist["y_std"], 6),
        "hand_energy": round(dist["hand_energy"], 6),
        "pose_std": round(float(pose.reshape(len(seq), -1).std()), 6),
        "face_std": round(float(face.reshape(len(seq), -1).std()), 6),
        "hand_std": round(hand_std, 6),
    }


def _write_summary_csv(samples: list[dict], out_path: Path) -> None:
    rows = [_sample_summary(s) for s in samples]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else [])
        if rows:
            writer.writeheader()
            writer.writerows(rows)


def _save_sample_grids(samples: list[dict], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for sample in samples:
        seq = sample["seq"]
        frame_idx = _pick_even_frame_indices(len(seq), n=5)
        cols = []
        for fi in frame_idx:
            canvas = _blank_canvas(480, 360)
            col = _overlay_for_sample(canvas, sample, seq[fi])
            _add_label(col, f"{sample['source']} | {sample['name'][:18]} | f {fi+1}/{len(seq)}")
            cols.append(col)
        grid = np.concatenate(cols, axis=1)
        cv2.imwrite(str(out_dir / f"{sample['source']}_{sample['name']}_grid.png"), grid)


def _render_skeleton_mp4(sample: dict, out_path: Path, fps: float = 15.0) -> None:
    seq = sample["seq"]
    writer = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (960, 720))
    if not writer.isOpened():
        return
    try:
        for fi in range(len(seq)):
            canvas = _blank_canvas(960, 720)
            frame = _overlay_for_sample(canvas, sample, seq[fi])
            _add_label(frame, f"{sample['source']} | {sample['name'][:24]} | {fi+1}/{len(seq)}")
            writer.write(frame)
    finally:
        writer.release()


def _render_aihub_overlay_mp4(sample: dict, out_path: Path, video_index: dict[str, tuple[Path, str]], fps: float = 15.0) -> bool:
    key = sample["name"]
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
                overlay = _overlay_for_sample(frame, sample, seq[seq_idx])
                _add_label(overlay, f"{sample['name']} | {seq_idx+1}/{len(seq)}")
                composed = _compose_frame(frame, overlay, "raw video", "aihub cache overlay")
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


def _build_mal_video_index() -> dict[str, tuple[Path, str, str]]:
    index: dict[str, tuple[Path, str, str]] = {}
    for zip_path in sorted(MALMOONGCHI_DIR.glob("*.zip")):
        print(f"  [{zip_path.name}] 말뭉치 영상 인덱스 스캔 중...")
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
            json_map = {}
            mp4_map = {}
            for name in names:
                p = Path(name)
                if p.suffix.lower() == ".json":
                    json_map[p.stem] = name
                elif p.suffix.lower() == ".mp4":
                    mp4_map[p.stem] = name
            for stem, mp4_entry in mp4_map.items():
                json_entry = json_map.get(stem)
                if json_entry:
                    index[stem] = (zip_path, json_entry, mp4_entry)
    print(f"  총 {len(index)}개 말뭉치 영상 인덱스 완료")
    return index


def _render_mal_overlay_mp4(sample: dict, out_path: Path, mal_index: dict[str, tuple[Path, str, str]], fps: float = 15.0) -> bool:
    sample_id = sample.get("sample_id")
    if not sample_id or sample_id not in mal_index:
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
                overlay = _overlay_for_sample(frame, sample, seq[seq_idx])
                _add_label(overlay, f"{sample_id} | {seq_idx+1}/{len(seq)}")
                composed = _compose_frame(frame, overlay, "raw video", "mal cache overlay")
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


def _save_sample_videos(
    samples: list[dict],
    out_dir: Path,
    video_index: dict[str, tuple[Path, str]] | None = None,
    mal_index: dict[str, tuple[Path, str, str]] | None = None,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for sample in samples:
        out_path = out_dir / f"{sample['source']}_{sample['name']}.mp4"
        if sample["source"] == "aihub" and video_index:
            ok = _render_aihub_overlay_mp4(sample, out_path, video_index)
            if ok:
                continue
        if sample["source"] == "malmoongchi" and mal_index:
            ok = _render_mal_overlay_mp4(sample, out_path, mal_index)
            if ok:
                continue
        _render_skeleton_mp4(sample, out_path)


def _save_trajectory_plot(samples: list[dict], out_path: Path) -> None:
    if not samples:
        return
    fig, axes = plt.subplots(len(samples), 2, figsize=(10, max(3, 2.5 * len(samples))), squeeze=False)
    for row, sample in enumerate(samples):
        seq = sample["seq"]
        lwrist = seq[:, _KEY_JOINTS["LWrist"][1] * 2]
        rwrist = seq[:, _KEY_JOINTS["RWrist"][1] * 2]
        nose_y = seq[:, _KEY_JOINTS["Nose"][1] * 2 + 1]
        axes[row, 0].plot(lwrist, label="LWrist x", color="forestgreen")
        axes[row, 0].plot(rwrist, label="RWrist x", color="royalblue")
        axes[row, 0].set_title(f"{sample['source']} | {sample['name'][:22]}")
        axes[row, 0].legend(fontsize=7)
        axes[row, 1].plot(nose_y, label="Nose y", color="darkorange")
        axes[row, 1].set_title("Nose y trajectory")
        axes[row, 1].legend(fontsize=7)
    plt.tight_layout()
    plt.savefig(out_path, dpi=130, bbox_inches="tight")
    plt.close(fig)


def _save_std_heatmap(samples: list[dict], out_path: Path) -> None:
    if not samples:
        return
    data = []
    labels = []
    for sample in samples:
        seq = sample["seq"]
        row = []
        for joint_name in _JOINT_NAMES:
            mp_idx = _KEY_JOINTS[joint_name][1]
            row.append(float(seq[:, mp_idx * 2].std()))
        data.append(row)
        labels.append(f"{sample['source']}:{sample['name'][:18]}")
    arr = np.array(data, dtype=np.float32)
    fig, ax = plt.subplots(figsize=(max(8, arr.shape[1] * 1.2), max(4, arr.shape[0] * 0.45)))
    im = ax.imshow(arr, aspect="auto", cmap="viridis")
    ax.set_xticks(range(len(_JOINT_NAMES)))
    ax.set_xticklabels(_JOINT_NAMES, rotation=35, ha="right", fontsize=8)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels, fontsize=7)
    ax.set_title("Per-sample key joint x-std heatmap")
    plt.colorbar(im, ax=ax, shrink=0.8, label="std")
    plt.tight_layout()
    plt.savefig(out_path, dpi=140, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Random sample visualization across AIHub / malmoongchi / signer JSON.")
    parser.add_argument("--json_dir", type=Path, default=None, help="directory containing signer_keypoints json files")
    parser.add_argument("--n_samples", type=int, default=3, help="samples per dataset")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out_dir", type=Path, default=None)
    parser.add_argument("--save_mp4", action="store_true", help="save mp4 animations/overlays in addition to png grids")
    parser.add_argument("--mal_stem", action="append", default=None, help="specific malmoongchi sample stem(s), e.g. SXPAKOKS220338340")
    parser.add_argument("--aihub_name", action="append", default=None, help="specific AIHub cache stem(s)")
    parser.add_argument("--signer_name", action="append", default=None, help="specific signer json stem(s) or filename(s)")
    parser.add_argument(
        "--mode",
        choices=["all", "train_only", "test_only"],
        default="all",
        help="all=AIHub+malmoongchi+signer, train_only=AIHub+malmoongchi, test_only=signer only",
    )
    args = parser.parse_args()

    rng = random.Random(args.seed)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    out_dir = args.out_dir or (OUTPUTS_DIR / "dataset_viz" / timestamp)
    out_dir.mkdir(parents=True, exist_ok=True)

    aihub = []
    mal = []
    signer = []

    if args.mode in {"all", "train_only"}:
        aihub = _load_aihub_samples(args.n_samples, rng, args.aihub_name)
        mal = _load_mal_samples(args.n_samples, rng, args.mal_stem)
    if args.mode in {"all", "test_only"}:
        if args.json_dir is None:
            raise SystemExit("--json_dir is required for mode=all or mode=test_only")
        signer = _load_signer_samples(args.json_dir, args.n_samples, rng, args.signer_name)

    all_samples = aihub + mal + signer

    print(f"AIHub samples: {len(aihub)}")
    print(f"Malmoongchi samples: {len(mal)}")
    print(f"Signer samples: {len(signer)}")

    _write_summary_csv(all_samples, out_dir / "summary.csv")
    _save_sample_grids(aihub, out_dir / "aihub")
    _save_sample_grids(mal, out_dir / "malmoongchi")
    _save_sample_grids(signer, out_dir / "signer")
    if args.save_mp4:
        video_index = None
        mal_index = None
        if aihub:
            video_zips = get_sentence_video_zips()
            if video_zips:
                video_index = _build_video_index(video_zips)
        if mal:
            mal_index = _build_mal_video_index()
        _save_sample_videos(aihub, out_dir / "aihub_mp4", video_index=video_index)
        _save_sample_videos(mal, out_dir / "malmoongchi_mp4", mal_index=mal_index)
        _save_sample_videos(signer, out_dir / "signer_mp4")
    _save_trajectory_plot(all_samples, out_dir / "trajectory.png")
    _save_std_heatmap(all_samples, out_dir / "point_std_heatmap.png")

    print(f"\nsaved to: {out_dir}")
    print(f"  - {out_dir / 'summary.csv'}")
    print(f"  - {out_dir / 'trajectory.png'}")
    print(f"  - {out_dir / 'point_std_heatmap.png'}")
    print(f"  - {out_dir / 'aihub'}")
    print(f"  - {out_dir / 'malmoongchi'}")
    print(f"  - {out_dir / 'signer'}")
    if args.save_mp4:
        print(f"  - {out_dir / 'aihub_mp4'}")
        print(f"  - {out_dir / 'malmoongchi_mp4'}")
        print(f"  - {out_dir / 'signer_mp4'}")


if __name__ == "__main__":
    main()
