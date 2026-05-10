"""
AIHUB keypoint JSON (zip) → numpy (T, 134)

feature layout (134-dim, x/y only, confidence 제외):
  [0:50]   pose 25pt × (x, y)
  [50:92]  hand_left 21pt × (x, y)
  [92:134] hand_right 21pt × (x, y)

zip별 내부 경로 prefix (config.KEYPOINT_ZIP_PREFIX 참고):
  ""            → {folder}/{video}/...  (01_real_sen train)
  "keypoint/"   → keypoint/{folder}/{video}/...  (09_real_sen, 09_real_word)
  "SEN/keypoint/" → SEN/keypoint/{folder}/{video}/...
  "WORD/keypoint/" → WORD/keypoint/{folder}/{video}/...

말뭉치(malmoongchi) landmarks flat keypoints layout:
  [0:75]      pose 25pt × (x,y,conf) pixel
  [75:-126]   face Npt × (x,y,conf) pixel — 생략 (N=70 or 68)
  [-126:-63]  hand_left  21pt × (x,y,conf) pixel
  [-63:]      hand_right 21pt × (x,y,conf) pixel
"""
import json
import re
import zipfile
from pathlib import Path
from typing import Optional, Tuple, List

import numpy as np

from core.config import (
    IMG_W, IMG_H, KEYPOINT_DIM, CACHE_DIR, KEYPOINT_ZIP_PREFIX,
    MP_LSHOULDER_IDX, MP_RSHOULDER_IDX, TOTAL_POINTS,
)


def _extract_xy(flat: list, n_points: int) -> np.ndarray:
    """flat [x,y,c, x,y,c, ...] → (n_points, 2)"""
    arr = np.array(flat, dtype=np.float32).reshape(n_points, 3)
    return arr[:, :2]


def parse_frame(kp_json: dict) -> np.ndarray:
    """AIHub/OpenPose-style keypoint JSON 1프레임 -> native sequence with face subset."""
    from core.data_utils.openpose_to_mediapipe import openpose_frame_to_mediapipe

    p = kp_json["people"]
    pose = _extract_xy(p["pose_keypoints_2d"],       25)
    face_flat = p.get("face_keypoints_2d", [])
    n_face = len(face_flat) // 3
    face = _extract_xy(face_flat[: n_face * 3], n_face) if n_face > 0 else np.zeros((0, 2), dtype=np.float32)
    h_l  = _extract_xy(p["hand_left_keypoints_2d"],  21)
    h_r  = _extract_xy(p["hand_right_keypoints_2d"], 21)
    for arr in (pose, face, h_l, h_r):
        if len(arr):
            arr[:, 0] /= IMG_W
            arr[:, 1] /= IMG_H
    return openpose_frame_to_mediapipe(pose, face, h_l, h_r)


def normalize_sequence(seq: np.ndarray) -> np.ndarray:
    """
    (T, 150) → 어깨 중심 기준 상대 좌표 + 어깨 너비 스케일링.
    Native MediaPipe 33pt: MP[11]=LShoulder, MP[12]=RShoulder
    """
    T = len(seq)
    pose_xy = seq[:, :66].reshape(T, 33, 2)
    r_shoulder = pose_xy[:, MP_RSHOULDER_IDX, :].copy()
    l_shoulder = pose_xy[:, MP_LSHOULDER_IDX, :].copy()
    center = (r_shoulder + l_shoulder) / 2                                   # (T, 2)
    width  = np.linalg.norm(r_shoulder - l_shoulder, axis=1, keepdims=True).clip(min=1e-6)
    out = seq.copy().reshape(T, TOTAL_POINTS, 2)
    out[:, :, 0] = (out[:, :, 0] - center[:, 0:1]) / width
    out[:, :, 1] = (out[:, :, 1] - center[:, 1:2]) / width
    return out.reshape(T, KEYPOINT_DIM)


def _folder_from_name(video_name: str) -> str:
    """NIA_SL_SEN0001_REAL17_F → '17', NIA_SL_WORD0001_SYN03_D → '03'"""
    m = re.search(r"(?:REAL|CROWD|SYN)(\d+)", video_name)
    return m.group(1) if m else "01"


def load_video_keypoints(
    zip_path: Path,
    video_name: str,
    *,
    zip_inner_prefix: Optional[str] = None,
    top_folder: Optional[str] = None,
    use_cache: bool = True,
    normalize: bool = True,
) -> Optional[np.ndarray]:
    """
    zip에서 video_name에 해당하는 모든 프레임을 읽어 native sequence 반환.

    Args:
        zip_path:         keypoint zip 파일 경로
        video_name:       'NIA_SL_SEN0001_REAL01_F' (확장자 없이)
        zip_inner_prefix: zip 내부 경로 prefix. None이면 config.KEYPOINT_ZIP_PREFIX 참조.
                          예: "", "keypoint/", "SEN/keypoint/", "WORD/keypoint/"
        top_folder:       None이면 video_name에서 자동 추론 (REAL17 → '17')
        use_cache:        True면 cache/ 폴더에 npy 저장·재사용
        normalize:        True면 어깨 기준 정규화 적용
    """
    cache_file = CACHE_DIR / f"{video_name}.npy"
    if use_cache and cache_file.exists():
        return np.load(cache_file)

    if zip_inner_prefix is None:
        zip_inner_prefix = KEYPOINT_ZIP_PREFIX.get(str(zip_path), "")

    if top_folder is None:
        top_folder = _folder_from_name(video_name)

    prefix = f"{zip_inner_prefix}{top_folder}/{video_name}/"

    try:
        with zipfile.ZipFile(zip_path) as zf:
            frame_files = sorted(
                name for name in zf.namelist()
                if name.startswith(prefix) and name.endswith("_keypoints.json")
            )
            if not frame_files:
                return None

            frames = []
            for fname in frame_files:
                data = json.loads(zf.read(fname))
                frames.append(parse_frame(data))

        seq = np.stack(frames, axis=0).astype(np.float32)
        if normalize:
            seq = normalize_sequence(seq)

        if use_cache:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            np.save(cache_file, seq)

        return seq

    except Exception as e:
        print(f"[keypoint_loader] {video_name}: {e}")
        return None


import re as _re
_PAREN_RE = _re.compile(r"\([^)]*\)")


def _normalize_malmoongchi_gloss(gloss_id: str) -> str:
    """
    말뭉치 gloss_id → AIHUB CSV 토큰 형식으로 정규화.
    "맞다(옳다)" → "맞다"  (괄호 disambiguation 제거)
    "돈_내다"   → "돈_내다" (그대로 — AIHUB도 동일 형태 사용)
    """
    token = _PAREN_RE.sub("", gloss_id).strip()
    return token if token else gloss_id.strip()


def parse_malmoongchi_frame(
    predictions: list,
    w: float = IMG_W,
    h: float = IMG_H,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    malmoongchi landmarks frame predictions -> normalized pose/face/hand components.

    flat keypoints 배열 구조 (build_gloss_keypoint_clips.ai_hub_person_to_prediction 참조):
      [0:75]      pose 25pt × (x,y,conf)  pixel 좌표
      [75:-126]   face Npt × (x,y,conf)   pixel 좌표 — 스킵 (N=70 or 68)
      [-126:-63]  hand_left  21pt × (x,y,conf) pixel 좌표
      [-63:]      hand_right 21pt × (x,y,conf) pixel 좌표

    w, h: 실제 영상 해상도 (JSON potogrf.width/height에서 읽어야 정확)
    """
    if not predictions:
        return (
            np.zeros((25, 2), dtype=np.float32),
            np.zeros((70, 2), dtype=np.float32),
            np.zeros((21, 2), dtype=np.float32),
            np.zeros((21, 2), dtype=np.float32),
        )
    kp = predictions[0].get("keypoints") or []
    # pose(75) + lhand(63) + rhand(63) = 201 minimum
    if len(kp) < 201:
        return (
            np.zeros((25, 2), dtype=np.float32),
            np.zeros((70, 2), dtype=np.float32),
            np.zeros((21, 2), dtype=np.float32),
            np.zeros((21, 2), dtype=np.float32),
        )
    pose  = _extract_xy(kp[0:75],    25)
    face_flat = kp[75:-126]
    n_face = len(face_flat) // 3
    face = _extract_xy(face_flat[: n_face * 3], n_face) if n_face > 0 else np.zeros((0, 2), dtype=np.float32)
    lhand = _extract_xy(kp[-126:-63], 21)
    rhand = _extract_xy(kp[-63:],    21)
    for arr in (pose, face, lhand, rhand):
        if len(arr):
            arr[:, 0] /= w
            arr[:, 1] /= h
    return pose.astype(np.float32), face.astype(np.float32), lhand.astype(np.float32), rhand.astype(np.float32)


def load_malmoongchi_sentence_keypoints(
    zip_path: Path,
    member: str,
) -> Tuple[Optional[np.ndarray], List[str]]:
    """
    말뭉치 zip + JSON member → (T, 150) native MediaPipe keypoints, gloss sequence

    OpenPose 25pt → MediaPipe 33pt 역매핑 적용. 정규화 없음.
    캐시: CACHE_DIR/mal_{stem}.npy  (keypoints, 150-dim)
          CACHE_DIR/mal_{stem}.json (gloss 리스트)

    gloss 정규화: 괄호 형태 제거 ("맞다(옳다)" → "맞다") → AIHUB vocab과 통일
    해상도: potogrf.width/height 필드로 파일별 실제 해상도 반영
    """
    from core.data_utils.openpose_to_mediapipe import openpose_seq_to_mediapipe

    stem = Path(member).stem
    cache_npy   = CACHE_DIR / f"mal_{stem}.npy"
    cache_gloss = CACHE_DIR / f"mal_{stem}.json"

    if cache_npy.exists() and cache_gloss.exists():
        arr = np.load(cache_npy)
        if arr.shape[-1] == KEYPOINT_DIM:   # 150-dim 캐시만 유효
            with open(cache_gloss, encoding="utf-8") as f:
                glosses = json.load(f)
            return arr, glosses
        # 구버전 134-dim 캐시 → 재파싱

    try:
        with zipfile.ZipFile(zip_path) as zf:
            payload = json.loads(zf.read(member).decode("utf-8-sig"))

        # 파일별 실제 해상도 사용
        potogrf = payload.get("potogrf") or {}
        w = float(potogrf.get("width") or IMG_W)
        h = float(potogrf.get("height") or IMG_H)

        landmarks = payload.get("landmarks") or []
        if not landmarks:
            return None, []

        frames_sorted = sorted(landmarks, key=lambda x: int(x.get("frame", 0) or 0))
        frames = [parse_malmoongchi_frame(f.get("predictions") or [], w, h) for f in frames_sorted]
        pose_seq = np.stack([f[0] for f in frames], axis=0).astype(np.float32)
        face_seq = np.stack([f[1] for f in frames], axis=0).astype(np.float32)
        lhand_seq = np.stack([f[2] for f in frames], axis=0).astype(np.float32)
        rhand_seq = np.stack([f[3] for f in frames], axis=0).astype(np.float32)
        seq = openpose_seq_to_mediapipe(pose_seq, face_seq, lhand_seq, rhand_seq)

        # gloss 추출: sign_gestures_strong 시간순 정렬 + 정규화
        sign_script = payload.get("sign_script") or {}
        gestures = sign_script.get("sign_gestures_strong") or []
        timed = []
        for g in gestures:
            raw_id = str(g.get("gloss_id", "") or "").strip()
            if raw_id:
                gloss_id = _normalize_malmoongchi_gloss(raw_id)
                start = float(g.get("start", 0.0) or 0.0)
                timed.append((start, gloss_id))
        if timed:
            glosses = [g for _, g in sorted(timed)]
        else:
            raw = str(payload.get("sign_lang_sntenc", "") or "")
            glosses = [_normalize_malmoongchi_gloss(t) for t in raw.replace("/", " ").split() if t.strip()]

        if not glosses:
            return None, []

        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        np.save(cache_npy, seq)
        with open(cache_gloss, "w", encoding="utf-8") as f:
            json.dump(glosses, f, ensure_ascii=False)

        return seq, glosses

    except Exception as e:
        print(f"[malmoongchi_loader] {member}: {e}")
        return None, []


def load_malmoongchi_glosses(
    zip_path: Path,
    member: str,
) -> List[str]:
    """
    Read only gloss labels from a malmoongchi JSON member.

    Used when keypoints are extracted from raw mp4 with MediaPipe but labels still
    need to come from the paired JSON annotation.
    """
    try:
        with zipfile.ZipFile(zip_path) as zf:
            payload = json.loads(zf.read(member).decode("utf-8-sig"))

        sign_script = payload.get("sign_script") or {}
        gestures = sign_script.get("sign_gestures_strong") or []
        timed = []
        for g in gestures:
            raw_id = str(g.get("gloss_id", "") or "").strip()
            if raw_id:
                gloss_id = _normalize_malmoongchi_gloss(raw_id)
                start = float(g.get("start", 0.0) or 0.0)
                timed.append((start, gloss_id))
        if timed:
            return [g for _, g in sorted(timed)]

        raw = str(payload.get("sign_lang_sntenc", "") or "")
        return [_normalize_malmoongchi_gloss(t) for t in raw.replace("/", " ").split() if t.strip()]
    except Exception as e:
        print(f"[malmoongchi_gloss] {member}: {e}")
        return []
