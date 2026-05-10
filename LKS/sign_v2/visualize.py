"""
스켈레톤 영상 저장 (말뭉치 & AIHUB 비교용).

실행:
    cd LKS
    python -m sign_v2.visualize                       # 말뭉치 랜덤 3개
    python -m sign_v2.visualize --aihub               # AIHUB 랜덤 3개
    python -m sign_v2.visualize --n 5                 # 랜덤 5개
    python -m sign_v2.visualize --stem SXPAKOKS220338340
"""
import argparse
import json
import random
from pathlib import Path

import cv2
import numpy as np

from sign_v2.config import CACHE_DIR, V2_CACHE_DIR

# ── 스켈레톤 연결선 ──────────────────────────────────────────────────────────
# MediaPipe 33pt (150/192-dim 말뭉치용)
POSE_CONNECTIONS_MP = [
    (11, 12),
    (11, 13), (13, 15),
    (12, 14), (14, 16),
    (0, 11),  (0, 12),
]
# OpenPose 25pt (134-dim AIHUB용)
# 0=Nose 1=Neck 2=RShoulder 3=RElbow 4=RWrist 5=LShoulder 6=LElbow 7=LWrist
POSE_CONNECTIONS_OP = [
    (1, 2), (2, 3), (3, 4),   # 오른팔
    (1, 5), (5, 6), (6, 7),   # 왼팔
    (0, 1),                    # 코→목
]
HAND_CONNECTIONS = [
    (0,1),(1,2),(2,3),(3,4),
    (0,5),(5,6),(6,7),(7,8),
    (0,9),(9,10),(10,11),(11,12),
    (0,13),(13,14),(14,15),(15,16),
    (0,17),(17,18),(18,19),(19,20),
    (5,9),(9,13),(13,17),
]

# ── 색상 (BGR) ───────────────────────────────────────────────────────────────
C_POSE  = (220, 180,  60)   # 골드
C_LHAND = ( 80, 200,  80)   # 초록
C_RHAND = ( 80,  80, 220)   # 빨강(BGR)
C_BG    = ( 20,  20,  40)   # 다크 네이비
C_AXIS  = ( 60,  60,  60)   # 그리드

W, H  = 640, 640   # 출력 해상도
FPS   = 15         # 영상 FPS (원본 30fps → 2배 슬로우)
SCALE = 160        # 좌표 → 픽셀 변환 배율 (shoulder-norm 기준)


def to_px(x: float, y: float) -> tuple[int, int]:
    """shoulder-normalized 좌표 → 픽셀."""
    px = int(W // 2 + x * SCALE)
    py = int(H // 2 + y * SCALE)
    return px, py


def draw_skel(img, pts, connections, color):
    for i, j in connections:
        pi, pj = pts[i], pts[j]
        if (pi == 0).all() or (pj == 0).all():
            continue
        cv2.line(img, to_px(*pi), to_px(*pj), color, 2, cv2.LINE_AA)
    for p in pts:
        if (p == 0).all():
            continue
        cv2.circle(img, to_px(*p), 4, color, -1, cv2.LINE_AA)


def draw_frame_mal(seq_150: np.ndarray, t: int, glosses: list, name: str) -> np.ndarray:
    """말뭉치 150-dim 프레임 렌더링."""
    img = np.full((H, W, 3), C_BG, dtype=np.uint8)
    cv2.line(img, (W//2, 0), (W//2, H), C_AXIS, 1)
    cv2.line(img, (0, H//2), (W, H//2), C_AXIS, 1)
    cv2.circle(img, (W//2, H//2), 4, (100, 100, 0), -1)

    pose_xy  = seq_150[t, :66].reshape(33, 2)
    lhand_xy = seq_150[t, 66:108].reshape(21, 2)
    rhand_xy = seq_150[t, 108:150].reshape(21, 2)

    draw_skel(img, pose_xy,  POSE_CONNECTIONS_MP, C_POSE)
    draw_skel(img, lhand_xy, HAND_CONNECTIONS,    C_LHAND)
    draw_skel(img, rhand_xy, HAND_CONNECTIONS,    C_RHAND)

    cv2.putText(img, f"[MAL] {name}", (10, 22),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (180,180,180), 1)
    cv2.putText(img, f"frame {t+1}/{len(seq_150)}",
                (10, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (130,130,130), 1)
    cv2.putText(img, " / ".join(glosses), (10, H-12),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200,200,100), 1)
    return img


def draw_frame_aihub(seq_134: np.ndarray, t: int, name: str) -> np.ndarray:
    """AIHUB 134-dim 프레임 렌더링 (OpenPose 25pt)."""
    img = np.full((H, W, 3), C_BG, dtype=np.uint8)
    cv2.line(img, (W//2, 0), (W//2, H), C_AXIS, 1)
    cv2.line(img, (0, H//2), (W, H//2), C_AXIS, 1)
    cv2.circle(img, (W//2, H//2), 4, (100, 100, 0), -1)

    pose_xy  = seq_134[t, :50].reshape(25, 2)
    lhand_xy = seq_134[t, 50:92].reshape(21, 2)
    rhand_xy = seq_134[t, 92:134].reshape(21, 2)

    draw_skel(img, pose_xy,  POSE_CONNECTIONS_OP, C_POSE)
    draw_skel(img, lhand_xy, HAND_CONNECTIONS,    C_LHAND)
    draw_skel(img, rhand_xy, HAND_CONNECTIONS,    C_RHAND)

    cv2.putText(img, f"[AIHUB] {name}", (10, 22),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (180,180,180), 1)
    cv2.putText(img, f"frame {t+1}/{len(seq_134)}",
                (10, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (130,130,130), 1)
    return img


def render_video_mal(npy_path: Path, out_path: Path):
    gloss_path = V2_CACHE_DIR / (npy_path.stem + ".json")
    glosses = json.loads(gloss_path.read_text(encoding="utf-8")) if gloss_path.exists() else []

    seq = np.load(npy_path).astype(np.float32)
    if seq.shape[1] != 150:
        print(f"  [SKIP-MAL] {npy_path.stem}: dim={seq.shape[1]} (150 필요)")
        return
    _write_video(seq, out_path, lambda t: draw_frame_mal(seq, t, glosses, npy_path.stem))


def render_video_aihub(npy_path: Path, out_path: Path):
    arr = np.load(npy_path).astype(np.float32)
    if arr.shape[1] != 134:
        print(f"  [SKIP-AIHUB] {npy_path.stem}: dim={arr.shape[1]} (134 필요)")
        return
    _write_video(arr, out_path, lambda t: draw_frame_aihub(arr, t, npy_path.stem))


def _write_video(seq: np.ndarray, out_path: Path, frame_fn):
    T = len(seq)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(
        str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H)
    )
    for t in range(T):
        writer.write(frame_fn(t))
    writer.release()
    print(f"  저장: {out_path}  ({T}프레임)")


def render_video_from_mp4(mp4_path: Path, out_path: Path, glosses: list = None):
    """임의 mp4 파일을 extract.py와 동일한 파이프라인으로 추출 후 렌더링."""
    from sign_v2.extract import video_to_keypoints_150
    glosses = glosses or []

    print(f"  추출 중: {mp4_path.name} ...", end=" ", flush=True)
    seq = video_to_keypoints_150(mp4_path.read_bytes())
    if seq is None:
        print("SKIP (keypoint 없음)")
        return
    print(f"{len(seq)}프레임")
    _write_video(seq, out_path, lambda t: draw_frame_mal(seq, t, glosses, mp4_path.stem))


def main(args):
    out_dir = Path(args.out_dir)

    # ── 폴더 내 mp4 직접 처리 ───────────────────────────────────────────────
    # ── signer_keypoints JSON 폴더 ─────────────────────────────────────────────
    if args.signer_json:
        from sign_v2.evaluate import parse_signer_json, gt_from_filename
        json_dir  = Path(args.signer_json)
        json_files = sorted(json_dir.glob("*.json"))
        print(f"[signer_json] {json_dir}  {len(json_files)}개 → {out_dir}")
        for jp in json_files:
            glosses  = gt_from_filename(jp.stem)
            seq      = parse_signer_json(jp)
            if seq is None:
                print(f"  SKIP {jp.name} (파싱 실패)")
                continue
            out_path = out_dir / f"signer_{jp.stem}.mp4"
            print(f"  렌더링: {jp.name}  {seq.shape[0]}프레임  GT={glosses}")
            _write_video(seq, out_path,
                         lambda t, s=seq, g=glosses, n=jp.stem: draw_frame_mal(s, t, g, n))
        print("완료.")
        return

    if args.folder:
        folder = Path(args.folder)
        mp4_files = sorted(folder.glob("*.mp4"))
        print(f"[folder] {folder}  mp4={len(mp4_files)}개 → {out_dir}")
        for mp4_path in mp4_files:
            # 같은 이름의 JSON이 있으면 글로스 읽기
            json_path = mp4_path.with_suffix(".json")
            glosses = []
            if json_path.exists():
                try:
                    payload = json.loads(json_path.read_text(encoding="utf-8-sig"))
                    sign_script = payload.get("sign_script") or {}
                    gestures = sign_script.get("sign_gestures_strong") or []
                    from sign_v2.extract import _normalize_gloss
                    timed = [(float(g.get("start", 0) or 0),
                              _normalize_gloss(str(g.get("gloss_id", "") or "")))
                             for g in gestures if g.get("gloss_id")]
                    glosses = [g for _, g in sorted(timed)] if timed else []
                except Exception:
                    pass
            out_path = out_dir / f"{mp4_path.stem}_skel.mp4"
            render_video_from_mp4(mp4_path, out_path, glosses)
        print("완료.")
        return

    if args.aihub_v2:
        # AIHUB v2 캐시 (150-dim, 변환 완료)
        all_npy = sorted(V2_CACHE_DIR.glob("aihub_*.npy"))
        if args.stem:
            targets = [V2_CACHE_DIR / f"aihub_{args.stem}.npy"]
        else:
            targets = random.sample(all_npy, min(args.n, len(all_npy)))
        print(f"[AIHUB-v2] {len(targets)}개 렌더링 → {out_dir}")
        for npy_path in targets:
            gloss_path = V2_CACHE_DIR / (npy_path.stem + ".json")
            glosses = json.loads(gloss_path.read_text(encoding="utf-8")) \
                      if gloss_path.exists() else []
            render_video_mal(npy_path, out_dir / f"{npy_path.stem}.mp4")
    elif args.aihub:
        # AIHUB 구버전 134-dim
        all_npy = [p for p in sorted(CACHE_DIR.glob("*.npy"))
                   if not p.stem.startswith("mal_")]
        if args.stem:
            targets = [CACHE_DIR / f"{args.stem}.npy"]
        else:
            targets = random.sample(all_npy, min(args.n, len(all_npy)))
        print(f"[AIHUB-134] {len(targets)}개 렌더링 → {out_dir}")
        for npy_path in targets:
            render_video_aihub(npy_path, out_dir / f"aihub134_{npy_path.stem}.mp4")
    else:
        # 말뭉치 v2 캐시
        if args.stem:
            targets = [V2_CACHE_DIR / f"v2_{args.stem}.npy"]
        else:
            all_npy = sorted(V2_CACHE_DIR.glob("v2_*.npy"))
            targets = random.sample(all_npy, min(args.n, len(all_npy)))
        print(f"[MAL-v2] {len(targets)}개 렌더링 → {out_dir}")
        for npy_path in targets:
            render_video_mal(npy_path, out_dir / f"{npy_path.stem}.mp4")

    print("완료.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--n",       type=int, default=3,
                        help="랜덤 샘플 수 (기본: 3)")
    parser.add_argument("--stem",    type=str, default=None,
                        help="특정 파일 stem")
    parser.add_argument("--aihub",    action="store_true",
                        help="AIHUB 구버전 134-dim 캐시 렌더링")
    parser.add_argument("--aihub-v2", action="store_true", dest="aihub_v2",
                        help="AIHUB 변환 완료 150-dim 캐시 렌더링")
    parser.add_argument("--folder",      type=str, default=None,
                        help="mp4 파일이 있는 폴더 경로 (직접 추출+시각화)")
    parser.add_argument("--signer-json", type=str, default=None, dest="signer_json",
                        help="signer_keypoints JSON 폴더 (서비스 입력 형식)")
    parser.add_argument("--out-dir", type=str,
                        default="data/derived/visualize_v2",
                        dest="out_dir")
    args = parser.parse_args()
    main(args)
