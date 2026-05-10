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


# ── AIHUB 캐시 변환 (134-dim → 150-dim) ─────────────────────────────────────

# OpenPose 25pt index → MediaPipe 33pt index (openpose_to_mediapipe.py와 동일)
_OP_TO_MP = [
    (0, 0),
    (2, 12), (3, 14), (4, 16),
    (5, 11), (6, 13), (7, 15),
    (9, 24), (10, 26), (11, 28),
    (12, 23), (13, 25), (14, 27),
    (15, 5), (16, 2), (17, 8), (18, 7),
    (19, 31), (20, 17), (21, 29),
    (22, 32), (23, 18), (24, 30),
]


def _convert_134_to_150(arr: np.ndarray) -> np.ndarray:
    """
    AIHUB 구버전 캐시 (T, 134) → sign_v2 포맷 (T, 150).

    134-dim layout: pose_op25(50) + lhand(42) + rhand(42)
    150-dim layout: pose_mp33(66) + lhand(42) + rhand(42)

    OpenPose 25pt → MediaPipe 33pt 매핑 적용.
    매핑 없는 MP 포인트(고관절·무릎·발 등)는 0으로 채움(하체라 학습에 무관).
    """
    T = arr.shape[0]
    out = np.zeros((T, 150), dtype=np.float32)

    op_pose = arr[:, :50].reshape(T, 25, 2)
    mp_pose = np.zeros((T, 33, 2), dtype=np.float32)
    for op_idx, mp_idx in _OP_TO_MP:
        mp_pose[:, mp_idx] = op_pose[:, op_idx]
    out[:, :66]    = mp_pose.reshape(T, 66)
    out[:, 66:108] = arr[:, 50:92]   # lhand (동일)
    out[:, 108:150] = arr[:, 92:134]  # rhand (동일)
    return out


def extract_aihub(
    limit: Optional[int] = None,
    force: bool = False,
    **_kwargs,   # workers, complexity, stride 등 무시 (변환만)
):
    """
    기존 AIHUB 134-dim 캐시 → aihub_*.npy (T, 150) 변환.
    영상 재추출 없이 포맷 변환만 수행 (빠름).
    gloss 레이블은 CSV에서 읽어 aihub_*.json 으로 저장.
    """
    import csv, sys
    sys.path.insert(0, str(LKS_DIR))
    from core.config import (
        OFFICIAL_TRAIN_CSV, OFFICIAL_VAL_CSV,
        TRAIN_CSV, VAL_CSV,
        CACHE_DIR as OLD_CACHE,
    )

    V2_CACHE.mkdir(parents=True, exist_ok=True)

    # 1. CSV → gloss JSON 저장 (OFFICIAL 전체 + available 필터 모두 커버)
    print("[aihub] CSV에서 글로스 레이블 저장 중...")
    label_count = 0
    seen_csvs = set()
    csv_candidates = [OFFICIAL_TRAIN_CSV, OFFICIAL_VAL_CSV, TRAIN_CSV, VAL_CSV]
    for csv_path in csv_candidates:
        if not csv_path.exists() or str(csv_path) in seen_csvs:
            continue
        seen_csvs.add(str(csv_path))
        with open(csv_path, encoding="euc-kr") as f:
            reader = csv.reader(f)
            next(reader, None)   # header
            for row in reader:
                if len(row) < 3 or not row[2].strip():
                    continue
                name    = row[1].replace(".mp4", "")
                glosses = row[2].strip().split()
                gf      = V2_CACHE / f"aihub_{name}.json"
                if not gf.exists():
                    gf.write_text(json.dumps(glosses, ensure_ascii=False), encoding="utf-8")
                    label_count += 1
    print(f"  글로스 저장: {label_count}개 신규")

    # 2. 기존 134-dim 캐시 → 150-dim 변환
    all_old = sorted(OLD_CACHE.glob("NIA_SL_*.npy"))
    if limit:
        all_old = all_old[:limit]

    ok = skip = err = 0
    total = len(all_old)
    t0 = time.time()
    print(f"[aihub] 134→150 변환 시작: {total}개")

    for i, old_npy in enumerate(all_old, 1):
        name    = old_npy.stem
        npy_out = V2_CACHE / f"aihub_{name}.npy"
        gf_out  = V2_CACHE / f"aihub_{name}.json"

        if not force and npy_out.exists() and gf_out.exists():
            skip += 1
        elif not gf_out.exists():
            err += 1  # 글로스 없으면 스킵
        else:
            try:
                arr = np.load(old_npy)
                if arr.ndim != 2 or arr.shape[1] != 134:
                    err += 1
                else:
                    glosses = json.loads(gf_out.read_text(encoding="utf-8"))
                    arr150  = _convert_134_to_150(arr)
                    if arr150.shape[0] >= 2 * len(glosses) and glosses:
                        np.save(npy_out, arr150)
                        ok += 1
                    else:
                        err += 1
            except Exception:
                err += 1

        elapsed = time.time() - t0
        speed = i / elapsed if elapsed > 0 else 0
        eta   = (total - i) / speed if speed > 0 else 0
        print(f"  [{i:5d}/{total}] ok={ok} skip={skip} err={err} "
              f"{speed:.0f}it/s  ETA {eta/60:.1f}m", end="\r", flush=True)

    print(f"\n[aihub] 완료: ok={ok} skip={skip} err={err}  "
          f"({(time.time()-t0)/60:.1f}분)")


# ── 사용자 signer_keypoints JSON → npy 변환 ──────────────────────────────────

def extract_user_json(json_dir: Path, force: bool = False):
    """
    서비스 입력 형식 JSON(signer_keypoints) → user_{stem}.npy 변환.
    파일명에서 GT 글로스 추출 ("문의 가능 2.json" → ["문의", "가능"]).
    평가용 채영씨 샘플 등 사용자 데이터를 학습에 포함할 때 사용.
    """
    import re
    V2_CACHE.mkdir(parents=True, exist_ok=True)
    json_files = sorted(json_dir.glob("*.json"))
    ok = skip = err = 0

    for jf in json_files:
        stem    = jf.stem
        npy_out = V2_CACHE / f"user_{stem}.npy"
        gf_out  = V2_CACHE / f"user_{stem}.json"

        if not force and npy_out.exists() and gf_out.exists():
            skip += 1
            continue

        # 파일명에서 글로스 추출 ("문의 가능 2" → ["문의", "가능"])
        clean   = re.sub(r"\s+\d+$", "", stem).strip()
        glosses = clean.split() if clean else []
        if not glosses:
            err += 1
            continue

        try:
            data   = json.loads(jf.read_text(encoding="utf-8"))
            if data.get("type") != "signer_keypoints":
                err += 1
                continue

            frames = data.get("frames") or []
            if not frames:
                err += 1
                continue

            def lm_xy(lms, n):
                arr = np.zeros((n, 2), dtype=np.float32)
                if lms:
                    for i, lm in enumerate(lms[:n]):
                        arr[i] = [lm["x"], lm["y"]]
                return arr

            rows = []
            for f in frames:
                pose  = lm_xy(f.get("poseLandmarks"),     33)
                lhand = lm_xy(f.get("leftHandLandmarks"),  21)
                rhand = lm_xy(f.get("rightHandLandmarks"), 21)
                rows.append(np.concatenate([pose, lhand, rhand]).flatten())

            if len(rows) < 2 * len(glosses):
                err += 1
                continue

            seq = np.stack(rows).astype(np.float32)
            seq = _shoulder_normalize(seq)

            np.save(npy_out, seq)
            gf_out.write_text(json.dumps(glosses, ensure_ascii=False), encoding="utf-8")
            ok += 1
        except Exception as e:
            err += 1
            if err <= 5:
                print(f"  [ERR] {stem}: {e}")

    print(f"[user] 변환 완료: ok={ok} skip={skip} err={err}  →  {V2_CACHE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source",     choices=["malmoongchi", "aihub", "user", "all"],
                        default="malmoongchi", help="추출 대상 (기본: malmoongchi)")
    parser.add_argument("--limit",      type=int, default=None)
    parser.add_argument("--force",      action="store_true")
    parser.add_argument("--workers",    type=int, default=1)
    parser.add_argument("--complexity", type=int, default=1, choices=[0, 1, 2])
    parser.add_argument("--stride",        type=int, default=1)
    parser.add_argument("--user-json-dir", type=str, default=None, dest="user_json_dir",
                        help="사용자 signer_keypoints JSON 폴더 (--source user 시 필요)")
    args = parser.parse_args()

    kw = dict(limit=args.limit, force=args.force,
              workers=args.workers, complexity=args.complexity, stride=args.stride)
    if args.source in ("malmoongchi", "all"):
        extract(**kw)
    if args.source in ("aihub", "all"):
        extract_aihub(**kw)
    if args.source in ("user", "all"):
        folder = getattr(args, "user_json_dir", None)
        if not folder:
            print("[user] --user-json-dir 필요")
        else:
            extract_user_json(Path(folder), force=args.force)
