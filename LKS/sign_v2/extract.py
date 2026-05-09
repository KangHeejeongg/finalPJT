"""
말뭉치 mp4 → 깨끗한 v2 캐시 추출.

기존 mal_*.npy 와 완전히 별도로 sign_v2/cache/ 에 저장.

파이프라인:
  말뭉치 zip 내 mp4
    → MediaPipe Holistic (pose 33pt + lhand 21pt + rhand 21pt, face 없음)
    → shoulder normalization (명시적)
    → 하체 제로 (pose 23~32번)
    → v2_{stem}.npy  (T, 150)  +  v2_{stem}.json (glosses)

실행:
    cd LKS
    python -m sign_v2.extract                  # 전체
    python -m sign_v2.extract --limit 100      # 테스트: 100개만
    python -m sign_v2.extract --force          # 기존 캐시 무시 재추출
"""
import argparse
import concurrent.futures as cf
import json
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Optional

import numpy as np

from sign_v2.config import (
    LKS_DIR, MP_LSHOULDER, MP_RSHOULDER, LOWER_BODY_START,
)

# ── 경로 ──────────────────────────────────────────────────────────────────────
MAL_DIR    = LKS_DIR / "data" / "external" / "malmoongchi"
V2_CACHE   = LKS_DIR / "data" / "derived" / "cache_v2"
GLOSS_NORM_RE = None   # lazy init


def _normalize_gloss(raw: str) -> str:
    import re
    global GLOSS_NORM_RE
    if GLOSS_NORM_RE is None:
        GLOSS_NORM_RE = re.compile(r"\([^)]*\)")
    return GLOSS_NORM_RE.sub("", raw).strip() or raw.strip()


# ── MediaPipe 추출 ────────────────────────────────────────────────────────────

def _get_holistic():
    try:
        import mediapipe as mp
        return mp.solutions.holistic.Holistic
    except AttributeError:
        import mediapipe.solutions.holistic as h
        return h.Holistic


def _extract_pose(lms) -> np.ndarray:
    arr = np.zeros((33, 2), dtype=np.float32)
    if lms:
        for i, lm in enumerate(lms.landmark):
            arr[i] = [lm.x, lm.y]
    return arr


def _extract_hand(lms) -> np.ndarray:
    arr = np.zeros((21, 2), dtype=np.float32)
    if lms:
        for i, lm in enumerate(lms.landmark):
            arr[i] = [lm.x, lm.y]
    return arr


def _shoulder_normalize(seq: np.ndarray) -> np.ndarray:
    """
    (T, 150) → shoulder-centered, shoulder-width-scaled.
    pose는 [0:66], MediaPipe 33pt × 2.
    shoulder center를 원점으로, shoulder width를 1로 스케일.
    """
    T = len(seq)
    out = seq.copy()
    pose_xy = out[:, :66].reshape(T, 33, 2)

    ls = pose_xy[:, MP_LSHOULDER]   # (T, 2)
    rs = pose_xy[:, MP_RSHOULDER]   # (T, 2)

    center = (ls + rs) / 2                                          # (T, 2)
    width  = np.linalg.norm(rs - ls, axis=1, keepdims=True)        # (T, 1)
    width  = width.clip(min=1e-6)

    all_pts = out.reshape(T, 75, 2)
    all_pts[:, :, 0] = (all_pts[:, :, 0] - center[:, 0:1]) / width
    all_pts[:, :, 1] = (all_pts[:, :, 1] - center[:, 1:2]) / width
    out = all_pts.reshape(T, 150)

    # 하체 제로 (pose point 23~32 = dim 46~66)
    out[:, LOWER_BODY_START * 2:66] = 0.0
    return out


def video_to_keypoints_150(
    mp4_bytes: bytes,
    model_complexity: int = 1,
    stride: int = 1,
) -> Optional[np.ndarray]:
    """mp4 바이트 → (T, 150) shoulder-normalized.

    Args:
        model_complexity: 0=빠름/낮은정확도  1=기본  2=느림/높은정확도
        stride: 1=전체프레임  2=격프레임(2배빠름)  3=3배빠름
    """
    import cv2

    Holistic = _get_holistic()

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        tmp.write(mp4_bytes)
        tmp_path = Path(tmp.name)

    frames = []
    try:
        cap = cv2.VideoCapture(str(tmp_path))
        frame_idx = 0
        with Holistic(static_image_mode=False,
                      model_complexity=model_complexity,
                      min_detection_confidence=0.5,
                      min_tracking_confidence=0.5) as holistic:
            while True:
                ret, bgr = cap.read()
                if not ret:
                    break
                frame_idx += 1
                if stride > 1 and (frame_idx - 1) % stride != 0:
                    continue
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                res = holistic.process(rgb)
                if res.pose_landmarks is None:
                    continue
                pose  = _extract_pose(res.pose_landmarks)
                lhand = _extract_hand(res.left_hand_landmarks)
                rhand = _extract_hand(res.right_hand_landmarks)
                frames.append(np.concatenate([pose, lhand, rhand]).flatten())
        cap.release()
    finally:
        tmp_path.unlink(missing_ok=True)

    if len(frames) < 4:
        return None

    seq = np.stack(frames).astype(np.float32)
    seq = _shoulder_normalize(seq)
    return seq


def extract_glosses(zf: zipfile.ZipFile, json_member: str) -> list[str]:
    try:
        payload = json.loads(zf.read(json_member).decode("utf-8-sig"))
        sign_script = payload.get("sign_script") or {}
        gestures = sign_script.get("sign_gestures_strong") or []
        timed = []
        for g in gestures:
            raw = str(g.get("gloss_id", "") or "").strip()
            if raw:
                timed.append((float(g.get("start", 0) or 0), _normalize_gloss(raw)))
        if timed:
            return [g for _, g in sorted(timed)]
        raw = str(payload.get("sign_lang_sntenc", "") or "")
        return [_normalize_gloss(t) for t in raw.replace("/", " ").split() if t.strip()]
    except Exception:
        return []


# ── 워커 함수 (멀티프로세스용, 최상위에 정의해야 pickle 가능) ────────────────

def _worker(args_tuple):
    zip_path, json_member, mp4_member, stem, npy_out, gloss_out, complexity, stride = args_tuple
    try:
        with zipfile.ZipFile(zip_path) as zf:
            mp4_bytes = zf.read(mp4_member)
            glosses   = extract_glosses(zf, json_member)

        seq = video_to_keypoints_150(mp4_bytes,
                                     model_complexity=complexity,
                                     stride=stride)

        if seq is None or len(glosses) == 0 or seq.shape[0] < 2 * len(glosses):
            return "err", stem

        np.save(npy_out, seq)
        Path(gloss_out).write_text(
            json.dumps(glosses, ensure_ascii=False), encoding="utf-8"
        )
        return "ok", stem
    except Exception as e:
        return "err", f"{stem}: {e}"


# ── 메인 추출 루프 ────────────────────────────────────────────────────────────

def extract(
    limit: Optional[int] = None,
    force: bool = False,
    workers: int = 1,
    complexity: int = 1,
    stride: int = 1,
):
    V2_CACHE.mkdir(parents=True, exist_ok=True)

    zip_paths = sorted(MAL_DIR.glob("*.zip"))
    if not zip_paths:
        print(f"[extract] 말뭉치 zip 없음: {MAL_DIR}")
        return

    all_pairs = []
    for zip_path in zip_paths:
        with zipfile.ZipFile(zip_path) as zf:
            members = zf.namelist()
            json_map = {Path(m).stem: m for m in members if m.endswith(".json")}
            mp4_map  = {Path(m).stem: m for m in members if m.lower().endswith(".mp4")}
            for stem, jm in json_map.items():
                if stem in mp4_map:
                    all_pairs.append((zip_path, jm, mp4_map[stem], stem))

    if limit:
        all_pairs = all_pairs[:limit]

    # 이미 완료된 항목 스킵
    work_items, skip = [], 0
    for zip_path, jm, mm, stem in all_pairs:
        npy_out   = V2_CACHE / f"v2_{stem}.npy"
        gloss_out = V2_CACHE / f"v2_{stem}.json"
        if not force and npy_out.exists() and gloss_out.exists():
            skip += 1
        else:
            work_items.append((zip_path, jm, mm, stem,
                               str(npy_out), str(gloss_out),
                               complexity, stride))

    total = len(all_pairs)
    print(f"[extract] 총 {total}개  작업={len(work_items)}개  skip={skip}개")
    print(f"[extract] workers={workers}  complexity={complexity}  stride={stride}")

    ok = err = 0
    t0 = time.time()

    if workers <= 1:
        for i, item in enumerate(work_items, 1):
            status, info = _worker(item)
            if status == "ok":
                ok += 1
            else:
                err += 1
                if err <= 5:
                    print(f"\n  [ERR] {info}")
            done = skip + ok + err
            elapsed = time.time() - t0
            speed = done / elapsed if elapsed > 0 else 0
            eta   = (total - done) / speed if speed > 0 else 0
            print(f"  [{done:5d}/{total}] ok={ok} skip={skip} err={err} "
                  f"{speed:.2f}it/s  ETA {eta/60:.1f}m", end="\r", flush=True)
    else:
        with cf.ProcessPoolExecutor(max_workers=workers) as ex:
            futures = {ex.submit(_worker, item): item[3] for item in work_items}
            for fut in cf.as_completed(futures):
                status, info = fut.result()
                if status == "ok":
                    ok += 1
                else:
                    err += 1
                    if err <= 5:
                        print(f"\n  [ERR] {info}")
                done = skip + ok + err
                elapsed = time.time() - t0
                speed = done / elapsed if elapsed > 0 else 0
                eta   = (total - done) / speed if speed > 0 else 0
                print(f"  [{done:5d}/{total}] ok={ok} skip={skip} err={err} "
                      f"{speed:.2f}it/s  ETA {eta/60:.1f}m", end="\r", flush=True)

    print(f"\n[extract] 완료: ok={ok} skip={skip} err={err}  "
          f"({(time.time()-t0)/60:.1f}분)")
    print(f"[extract] 저장 위치: {V2_CACHE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit",      type=int, default=None,
                        help="테스트용: N개만 추출")
    parser.add_argument("--force",      action="store_true",
                        help="기존 캐시 무시하고 재추출")
    parser.add_argument("--workers",    type=int, default=1,
                        help="병렬 프로세스 수 (기본: 1, 권장: CPU코어수-1)")
    parser.add_argument("--complexity", type=int, default=1, choices=[0, 1, 2],
                        help="MediaPipe 모델 복잡도 (0=빠름 1=기본 2=정확)")
    parser.add_argument("--stride",     type=int, default=1,
                        help="프레임 샘플링 간격 (1=전체 2=격프레임 3=1/3)")
    args = parser.parse_args()
    extract(
        limit=args.limit,
        force=args.force,
        workers=args.workers,
        complexity=args.complexity,
        stride=args.stride,
    )
