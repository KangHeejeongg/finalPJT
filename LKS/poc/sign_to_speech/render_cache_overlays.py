from __future__ import annotations

import argparse
import random
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from core.config import CACHE_DIR, OUTPUTS_DIR, get_sentence_video_zips
from poc.sign_to_speech.visualize_keypoints import _add_label, _overlay_native


def _iter_video_entries(zip_path: Path):
    with zipfile.ZipFile(zip_path) as zf:
        for name in zf.namelist():
            p = Path(name)
            if p.suffix.lower() == ".mp4":
                yield p.stem, name


def _build_video_index(zips: list[Path]) -> dict[str, tuple[Path, str]]:
    index: dict[str, tuple[Path, str]] = {}
    for zip_path in zips:
        print(f"  [{zip_path.name}] 영상 인덱스 스캔 중...")
        for stem, entry in _iter_video_entries(zip_path):
            index[stem] = (zip_path, entry)
    print(f"  총 {len(index)}개 영상 인덱스 완료")
    return index


@contextmanager
def _video_capture_from_zip(zip_path: Path, entry_name: str):
    with zipfile.ZipFile(zip_path) as zf:
        data = zf.read(entry_name)

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        tmp.write(data)
        tmp_path = Path(tmp.name)

    cap = cv2.VideoCapture(str(tmp_path))
    try:
        yield cap
    finally:
        cap.release()
        tmp_path.unlink(missing_ok=True)


def _load_candidate_cache_files(cache_dir: Path, video_index: dict[str, tuple[Path, str]]) -> list[Path]:
    candidates: list[Path] = []
    for path in sorted(cache_dir.glob("NIA_SL_SEN*.npy")):
        if path.stem not in video_index:
            continue
        try:
            arr = np.load(path, mmap_mode="r")
        except Exception:
            continue
        if arr.ndim != 2 or arr.shape[1] != 192 or arr.shape[0] < 2:
            continue
        candidates.append(path)
    return candidates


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
    return cv2.copyMakeBorder(
        img,
        pad_top,
        pad_bottom,
        0,
        0,
        cv2.BORDER_CONSTANT,
        value=(245, 245, 245),
    )


def _compose_frame(raw_bgr: np.ndarray, overlay_bgr: np.ndarray, title_left: str, title_right: str) -> np.ndarray:
    raw = _fit_width(raw_bgr, 640)
    ov = _fit_width(overlay_bgr, 640)
    canvas_h = max(raw.shape[0], ov.shape[0])
    raw = _pad_height(raw, canvas_h)
    ov = _pad_height(ov, canvas_h)
    _add_label(raw, title_left)
    _add_label(ov, title_right)
    separator = np.full((canvas_h, 12, 3), 230, dtype=np.uint8)
    return np.concatenate([raw, separator, ov], axis=1)


def _render_one(cache_path: Path, video_index: dict[str, tuple[Path, str]], out_dir: Path, fps: float) -> Optional[Path]:
    seq = np.load(cache_path)
    zip_path, entry_name = video_index[cache_path.stem]
    out_path = out_dir / f"{cache_path.stem}_overlay.mp4"

    with _video_capture_from_zip(zip_path, entry_name) as cap:
        if not cap.isOpened():
            print(f"  [WARN] 비디오 열기 실패: {cache_path.stem}")
            return None

        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if frame_count <= 0:
            print(f"  [WARN] frame count 확인 실패: {cache_path.stem}")
            return None

        target_frame_idx = np.linspace(0, frame_count - 1, num=len(seq), dtype=np.int32)
        writer: Optional[cv2.VideoWriter] = None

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

                overlay = _overlay_native(frame, seq[seq_idx])
                _add_label(
                    overlay,
                    f"{cache_path.stem}  seq={seq_idx + 1}/{len(seq)}  video~{video_idx + 1}/{frame_count}",
                )
                composed = _compose_frame(frame, overlay, "raw video", "cache overlay")
                if writer is None:
                    out_h, out_w = composed.shape[:2]
                    writer = cv2.VideoWriter(
                        str(out_path),
                        cv2.VideoWriter_fourcc(*"mp4v"),
                        fps,
                        (out_w, out_h),
                    )
                    if not writer.isOpened():
                        print(f"  [WARN] writer 생성 실패: {out_path.name}")
                        return None
                writer.write(composed)
        finally:
            if writer is not None:
                writer.release()

    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render random cache samples as side-by-side raw video + cache overlay MP4 files.",
    )
    parser.add_argument("--n_samples", type=int, default=3, help="랜덤 샘플 개수 (default: 3)")
    parser.add_argument("--seed", type=int, default=42, help="랜덤 시드 (default: 42)")
    parser.add_argument(
        "--out_dir",
        type=Path,
        default=OUTPUTS_DIR / "overlay_videos",
        help="출력 디렉터리 (default: data/derived/outputs/overlay_videos)",
    )
    parser.add_argument("--fps", type=float, default=15.0, help="출력 mp4 fps (default: 15)")
    args = parser.parse_args()

    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    video_zips = get_sentence_video_zips()
    if not video_zips:
        raise SystemExit("raw sentence video zip을 찾지 못했습니다.")

    print("raw sentence video zip:")
    for z in video_zips:
        print(f"  - {z}")

    video_index = _build_video_index(video_zips)
    candidates = _load_candidate_cache_files(CACHE_DIR, video_index)
    if not candidates:
        raise SystemExit("렌더 가능한 192-dim NIA cache 파일을 찾지 못했습니다.")

    rng = random.Random(args.seed)
    picks = rng.sample(candidates, k=min(args.n_samples, len(candidates)))

    print(f"\n렌더 대상 {len(picks)}개:")
    for path in picks:
        print(f"  - {path.name}")

    saved: list[Path] = []
    for idx, cache_path in enumerate(picks, start=1):
        print(f"\n[{idx}/{len(picks)}] 렌더링: {cache_path.name}")
        out_path = _render_one(cache_path, video_index, out_dir, fps=args.fps)
        if out_path is not None:
            saved.append(out_path)
            print(f"  saved: {out_path}")

    print(f"\n완료: {len(saved)}개 저장")
    for path in saved:
        print(f"  - {path}")


if __name__ == "__main__":
    main()
