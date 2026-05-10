"""
원천 영상 ZIP -> cache/*.npy (T, 150) native MediaPipe 추출 스크립트.

구버전 keypoint ZIP 방식 대신 원천 영상(.mp4)에서 MediaPipe를 직접 실행.
이 방식으로 학습/추론 파이프라인이 완전히 동일해짐 (변환 오차 없음).

실행:
    python -m sign_to_speech.precache                    # train+val+malmoongchi 전체
    python -m sign_to_speech.precache --split train
    python -m sign_to_speech.precache --split val
    python -m sign_to_speech.precache --split malmoongchi
    python -m sign_to_speech.precache --limit 20         # 테스트: 20개만 추출
    python -m sign_to_speech.precache --force            # 기존 캐시 덮어쓰기
"""
import argparse
import concurrent.futures as cf
import csv
import json
import os
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Optional

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    TRAIN_CSV, VAL_CSV,
    get_sentence_video_zips,
    CACHE_DIR, KEYPOINT_DIM,
    MALMOONGCHI_DIR,
)
from core.data_utils.video_to_keypoints import video_to_keypoints


# ── 헬퍼 ─────────────────────────────────────────────────────────────────────

def _read_names(csv_path: Path) -> list[str]:
    names = []
    with open(csv_path, encoding="euc-kr") as f:
        reader = csv.reader(f)
        next(reader, None)
        for row in reader:
            if len(row) >= 3 and row[2].strip():
                names.append(row[1].replace(".mp4", ""))
    return names


def _needs_extract(name: str, force: bool) -> bool:
    """캐시 파일이 없거나 구버전(134-dim)이면 True."""
    p = CACHE_DIR / f"{name}.npy"
    if not p.exists():
        return True
    if force:
        return True
    try:
        arr = np.load(p, mmap_mode="r")
        return arr.shape[-1] != KEYPOINT_DIM   # 구버전(134) → 재추출
    except Exception:
        return True


def _progress(done: int, total: int, t0: float, ok: int, already_cached: int, err: int):
    elapsed = time.time() - t0
    speed   = done / elapsed if elapsed > 0 else 0
    eta     = (total - done) / speed if speed > 0 else 0
    filled  = int(30 * done / total)
    bar     = "█" * filled + "░" * (30 - filled)
    print(
        f"  [{bar}] {done/total*100:5.1f}%  {done}/{total}"
        f"  new_ok={ok} cached={already_cached} err={err}"
        f"  {speed:.1f}it/s  ETA {eta/60:.1f}m",
        end="\r", flush=True,
    )


def _progress_ascii(done: int, total: int, t0: float, ok: int, already_cached: int, err: int):
    elapsed = time.time() - t0
    speed = done / elapsed if elapsed > 0 else 0.0
    eta = (total - done) / speed if speed > 0 else 0.0
    filled = int(30 * done / total) if total > 0 else 0
    bar = "#" * filled + "-" * (30 - filled)
    line = (
        f"  [{bar}] {done/total*100:5.1f}%  {done}/{total}"
        f"  new_ok={ok} cached={already_cached} err={err}"
        f"  {speed:.1f}it/s  ETA {eta/60:.1f}m"
    )
    print(line, end="\r", flush=True)


def _build_name_map(zip_paths: list[Path]) -> dict[str, tuple[Path, str]]:
    """
    video ZIP들을 스캔해 {video_stem: (zip_path, zip_entry)} 맵 반환.
    대규모 ZIP이므로 namelist()만 사용 (파일 데이터는 미리 읽지 않음).
    """
    name_map: dict[str, tuple[Path, str]] = {}
    for zip_path in zip_paths:
        if not zip_path.exists():
            print(f"  [WARN] ZIP 없음: {zip_path.name}")
            continue
        print(f"  [{zip_path.name}] 인덱스 스캔 중...", flush=True)
        try:
            with zipfile.ZipFile(zip_path) as zf:
                for entry in zf.namelist():
                    if entry.lower().endswith(".mp4"):
                        stem = Path(entry).stem
                        if stem not in name_map:
                            name_map[stem] = (zip_path, entry)
        except Exception as e:
            print(f"  [WARN] {zip_path.name} 스캔 실패: {e}")
    print(f"  총 {len(name_map)}개 영상 인덱스 완료", flush=True)
    return name_map


def _extract_one(
    zip_path: Path,
    entry: str,
    *,
    model_complexity: int = 1,
    smooth_sigma: float = 1.0,
    interpolate_hands: bool = True,
    frame_stride: int = 1,
) -> Optional[np.ndarray]:
    """
    ZIP에서 mp4 한 개를 임시 파일로 추출 → MediaPipe 실행 → (T, 150) 반환.
    """
    with zipfile.ZipFile(zip_path) as zf:
        data = zf.read(entry)

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        tmp.write(data)
        tmp_path = Path(tmp.name)

    try:
        seq = video_to_keypoints(
            tmp_path,
            model_complexity=model_complexity,
            smooth_sigma=smooth_sigma,
            interpolate_hands=interpolate_hands,
            frame_stride=frame_stride,
        )   # (T, 150) or None
    finally:
        tmp_path.unlink(missing_ok=True)

    return seq


def _process_video_task(args: tuple) -> tuple[str, str]:
    (
        name,
        zip_path,
        entry,
        model_complexity,
        smooth_sigma,
        interpolate_hands,
        frame_stride,
    ) = args
    try:
        seq = _extract_one(
            zip_path,
            entry,
            model_complexity=model_complexity,
            smooth_sigma=smooth_sigma,
            interpolate_hands=interpolate_hands,
            frame_stride=frame_stride,
        )
        if seq is not None and len(seq) >= 4:
            np.save(CACHE_DIR / f"{name}.npy", seq)
            return "ok", name
        return "err", f"{name}: keypoints too short/empty"
    except Exception as e:
        return "err", f"{name}: {e}"


def _process_mal_task(args: tuple) -> tuple[str, str]:
    (
        zip_path,
        member,
        mp4_member,
        force,
        model_complexity,
        smooth_sigma,
        interpolate_hands,
        frame_stride,
    ) = args
    from core.data_utils.keypoint_loader import (
        load_malmoongchi_glosses,
        load_malmoongchi_sentence_keypoints,
    )

    stem = Path(member).stem
    cache_npy = CACHE_DIR / f"mal_{stem}.npy"
    cache_gloss = CACHE_DIR / f"mal_{stem}.json"

    try:
        if mp4_member is not None:
            seq = _extract_one(
                zip_path,
                mp4_member,
                model_complexity=model_complexity,
                smooth_sigma=smooth_sigma,
                interpolate_hands=interpolate_hands,
                frame_stride=frame_stride,
            )
            glosses = load_malmoongchi_glosses(zip_path, member)
            if seq is not None and len(seq) >= 4 and glosses:
                np.save(cache_npy, seq)
                with open(cache_gloss, "w", encoding="utf-8") as f:
                    json.dump(glosses, f, ensure_ascii=False)
                return "ok_raw", stem

        if force:
            cache_npy.unlink(missing_ok=True)
            cache_gloss.unlink(missing_ok=True)

        seq, glosses = load_malmoongchi_sentence_keypoints(zip_path, member)
        if seq is not None and glosses:
            return "ok_fallback", stem
        return "err", f"{stem}: failed to build cache"
    except Exception as e:
        return "err", f"{stem}: {e}"


# ── 메인 추출 루틴 ────────────────────────────────────────────────────────────

def precache(
    split: str,
    limit: Optional[int] = None,
    force: bool = False,
    *,
    model_complexity: int = 1,
    smooth_sigma: float = 1.0,
    interpolate_hands: bool = True,
    frame_stride: int = 1,
    workers: int = 1,
):
    """원천 영상 ZIP에서 MediaPipe 추출 → cache/*.npy (T, 150)"""
    assert split in ("train", "val")
    csv_path   = TRAIN_CSV if split == "train" else VAL_CSV
    video_zips = get_sentence_video_zips()

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    all_names = _read_names(csv_path)
    if limit:
        all_names = all_names[:limit]

    need = [n for n in all_names if _needs_extract(n, force)]
    # 비디오 ZIP 인덱스 구축
    name_map = _build_name_map(video_zips)
    missing_from_raw = [n for n in all_names if n not in name_map]
    if missing_from_raw:
        print(f"  [INFO] raw video missing for {len(missing_from_raw)} csv samples -> excluded")
    need = [n for n in need if n in name_map]
    skip_count = len(all_names) - len(need) - len(missing_from_raw)

    print(f"\n[precache/{split}] {len(need)} 추출 필요 / {len(all_names)} 전체  "
          f"(이미 완료 {skip_count}개, raw 없음 {len(missing_from_raw)}개)")

    if not need:
        return
    ok = err = 0
    t0 = time.time()

    tasks = [
        (name, *name_map[name], model_complexity, smooth_sigma, interpolate_hands, frame_stride)
        for name in need
    ]
    warned = 0

    if workers <= 1:
        for i, task in enumerate(tasks, 1):
            status, info = _process_video_task(task)
            if status == "ok":
                ok += 1
            else:
                err += 1
                if warned < 5:
                    print(f"  [WARN] {info}")
                    warned += 1
            _progress_ascii(i, len(need), t0, ok, skip_count, err)
    else:
        with cf.ThreadPoolExecutor(max_workers=workers) as ex:
            futures = [ex.submit(_process_video_task, task) for task in tasks]
            for i, fut in enumerate(cf.as_completed(futures), 1):
                status, info = fut.result()
                if status == "ok":
                    ok += 1
                else:
                    err += 1
                    if warned < 5:
                        print(f"  [WARN] {info}")
                        warned += 1
                _progress_ascii(i, len(need), t0, ok, skip_count, err)

    elapsed = time.time() - t0
    print(f"\n[precache/{split}] 완료: ok={ok}  err={err}  {elapsed/60:.1f}m")


def precache_malmoongchi(
    limit: Optional[int] = None,
    force: bool = False,
    *,
    model_complexity: int = 1,
    smooth_sigma: float = 1.0,
    interpolate_hands: bool = True,
    frame_stride: int = 1,
    workers: int = 1,
):
    """
    말뭉치 zip → OpenPose→MediaPipe 역매핑 → cache/mal_*.npy (T, 150).
    raw 영상 없이 JSON 랜드마크만 사용 (역매핑 방식).
    """
    from core.data_utils.keypoint_loader import (
        load_malmoongchi_glosses,
        load_malmoongchi_sentence_keypoints,
    )

    if not MALMOONGCHI_DIR.exists():
        print(f"[precache/malmoongchi] 디렉토리 없음: {MALMOONGCHI_DIR}")
        return

    zip_paths = sorted(MALMOONGCHI_DIR.glob("*.zip"))
    if not zip_paths:
        print("[precache/malmoongchi] zip 없음")
        return

    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    all_members: list[tuple[Path, str, Optional[str]]] = []
    for zip_path in zip_paths:
        try:
            with zipfile.ZipFile(zip_path) as zf:
                members = zf.namelist()
                json_map = {Path(m).stem: m for m in members if m.endswith(".json")}
                mp4_map = {Path(m).stem: m for m in members if m.lower().endswith(".mp4")}
                for stem, json_member in json_map.items():
                    all_members.append((zip_path, json_member, mp4_map.get(stem)))
        except Exception as e:
            print(f"  [WARN] {zip_path.name}: {e}")

    if limit:
        all_members = all_members[:limit]

    total = len(all_members)
    print(f"[precache/malmoongchi] {total}개 샘플 ({len(zip_paths)}개 zip)")

    raw_ready = sum(1 for _, _, mp4_member in all_members if mp4_member is not None)
    print(f"[precache/malmoongchi] raw pairs: {raw_ready}")

    ok = skip = err = 0
    raw_ok = fallback_ok = 0
    t0 = time.time()

    work_items: list[tuple[Path, str, Optional[str]]] = []
    for i, (zip_path, member, mp4_member) in enumerate(all_members, 1):
        stem = Path(member).stem
        cache_npy   = CACHE_DIR / f"mal_{stem}.npy"
        cache_gloss = CACHE_DIR / f"mal_{stem}.json"

        already_ok = (cache_npy.exists() and cache_gloss.exists()
                      and not force
                      and np.load(cache_npy, mmap_mode="r").shape[-1] == KEYPOINT_DIM)
        if already_ok:
            skip += 1
        else:
            work_items.append((zip_path, member, mp4_member))

        if i <= 10 or i % 10 == 0 or i == total:
            _progress_ascii(i, total, t0, ok, skip, err)

    tasks = [
        (zip_path, member, mp4_member, force, model_complexity, smooth_sigma, interpolate_hands, frame_stride)
        for zip_path, member, mp4_member in work_items
    ]
    warned = 0
    done = skip

    if workers <= 1:
        iterator = (_process_mal_task(task) for task in tasks)
    else:
        executor = cf.ThreadPoolExecutor(max_workers=workers)
        iterator = (f.result() for f in cf.as_completed([executor.submit(_process_mal_task, task) for task in tasks]))

    try:
        for status, info in iterator:
            done += 1
            if status == "ok_raw":
                ok += 1
                raw_ok += 1
            elif status == "ok_fallback":
                ok += 1
                fallback_ok += 1
            else:
                err += 1
                if warned < 5:
                    print(f"  [WARN] {info}")
                    warned += 1
            if done <= 10 or done % 10 == 0 or done == total:
                _progress_ascii(done, total, t0, ok, skip, err)
    finally:
        if workers > 1:
            executor.shutdown(wait=True)

    elapsed = time.time() - t0
    print(f"\n[precache/malmoongchi] 완료: ok={ok}  skip={skip}  err={err}  {elapsed/60:.1f}m")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="원천 영상 -> MediaPipe keypoint 캐시 생성")
    parser.add_argument("--split", choices=["train", "val", "all", "malmoongchi"], default="all")
    parser.add_argument("--limit", type=int, default=None,
                        help="테스트용: 처음 N개만 추출")
    parser.add_argument("--force", action="store_true",
                        help="기존 캐시 무시하고 재추출")
    parser.add_argument("--model_complexity", type=int, choices=[0, 1, 2], default=1,
                        help="MediaPipe Holistic model complexity (default: 1)")
    parser.add_argument("--smooth_sigma", type=float, default=1.0,
                        help="Temporal smoothing sigma (default: 1.0, 0=off)")
    parser.add_argument("--frame_stride", type=int, default=1,
                        help="Process every Nth frame for faster extraction (default: 1)")
    parser.add_argument("--workers", type=int, default=1,
                        help="Parallel worker processes for video extraction (default: 1)")
    parser.add_argument("--no_interpolate_hands", action="store_false", dest="interpolate_hands",
                        help="Disable missing-hand interpolation")
    parser.add_argument("--fast", action="store_true",
                        help="Faster preset: model_complexity=0, frame_stride=2, smooth_sigma=0")
    args = parser.parse_args()

    model_complexity = args.model_complexity
    smooth_sigma = args.smooth_sigma
    frame_stride = max(1, args.frame_stride)
    workers = max(1, args.workers)
    interpolate_hands = args.interpolate_hands
    if args.fast:
        model_complexity = 0
        frame_stride = max(frame_stride, 2)
        smooth_sigma = 0.0

    if args.split == "malmoongchi":
        precache_malmoongchi(
            limit=args.limit,
            force=args.force,
            model_complexity=model_complexity,
            smooth_sigma=smooth_sigma,
            interpolate_hands=interpolate_hands,
            frame_stride=frame_stride,
            workers=workers,
        )
    elif args.split == "all":
        precache("train", limit=args.limit, force=args.force,
                 model_complexity=model_complexity, smooth_sigma=smooth_sigma,
                 interpolate_hands=interpolate_hands, frame_stride=frame_stride,
                 workers=workers)
        precache("val",   limit=args.limit, force=args.force,
                 model_complexity=model_complexity, smooth_sigma=smooth_sigma,
                 interpolate_hands=interpolate_hands, frame_stride=frame_stride,
                 workers=workers)
        precache_malmoongchi(
            limit=args.limit,
            force=args.force,
            model_complexity=model_complexity,
            smooth_sigma=smooth_sigma,
            interpolate_hands=interpolate_hands,
            frame_stride=frame_stride,
            workers=workers,
        )
    else:
        precache(args.split, limit=args.limit, force=args.force,
                 model_complexity=model_complexity, smooth_sigma=smooth_sigma,
                 interpolate_hands=interpolate_hands, frame_stride=frame_stride,
                 workers=workers)
