"""
v2 데이터 파이프라인 검증.

실행:
    cd LKS
    python -m sign_v2.verify_data           # 숫자 통계만
    python -m sign_v2.verify_data --plot    # 스켈레톤 시각화도 출력
"""
import argparse
import json
import random
from pathlib import Path

import numpy as np

from sign_v2.config import (
    CACHE_DIR, MP_LSHOULDER, MP_RSHOULDER,
    SRC_POSE_SLICE, SRC_LHAND_SLICE, SRC_RHAND_SLICE, LOWER_BODY_START,
)
from sign_v2.data import MalDataset, get_vocab, extract_features


# ── MediaPipe 상체 연결선 ─────────────────────────────────────────────────────
# pose 33pt 중 상체만 그림 (새 150-dim 레이아웃 기준, pose는 [0:33])
POSE_CONNECTIONS = [
    (11, 12),  # 어깨
    (11, 13), (13, 15),  # 왼팔
    (12, 14), (14, 16),  # 오른팔
    (0, 11), (0, 12),    # 코→어깨
]
# 손 연결선 (손목=0, 손가락 관절)
HAND_CONNECTIONS = [
    (0,1),(1,2),(2,3),(3,4),        # 엄지
    (0,5),(5,6),(6,7),(7,8),        # 검지
    (0,9),(9,10),(10,11),(11,12),   # 중지
    (0,13),(13,14),(14,15),(15,16), # 약지
    (0,17),(17,18),(18,19),(19,20), # 소지
    (5,9),(9,13),(13,17),           # 손바닥
]


def check_hand_presence(n_samples: int = 200):
    """랜덤 샘플에서 손 키포인트가 얼마나 있는지 확인."""
    npy_files = random.sample(sorted(CACHE_DIR.glob("mal_*.npy")), min(n_samples, 500))
    lhand_zero_frames = rhand_zero_frames = total_frames = 0

    for npy_path in npy_files:
        try:
            arr = np.load(npy_path).astype(np.float32)
            if arr.shape[1] != 192:
                continue
            seq = extract_features(arr)
            T = seq.shape[0]
            total_frames    += T
            lhand = seq[:, 66:108].reshape(T, 21, 2)
            rhand = seq[:, 108:150].reshape(T, 21, 2)
            lhand_zero_frames += (lhand == 0).all(axis=(1, 2)).sum()
            rhand_zero_frames += (rhand == 0).all(axis=(1, 2)).sum()
        except Exception:
            continue

    print(f"\n[손 감지율 분석] 샘플={len(npy_files)}개  총={total_frames:,}프레임")
    print(f"  왼손 감지: {(1 - lhand_zero_frames/total_frames)*100:.1f}%  "
          f"(제로 프레임 {lhand_zero_frames:,}개)")
    print(f"  오른손 감지: {(1 - rhand_zero_frames/total_frames)*100:.1f}%  "
          f"(제로 프레임 {rhand_zero_frames:,}개)")


def print_stats(seq: np.ndarray, glosses: list, name: str):
    """150-dim 시퀀스 통계 출력."""
    T = seq.shape[0]
    U = len(glosses)
    pose_xy = seq[:, :66].reshape(T, 33, 2)

    ls = pose_xy[:, MP_LSHOULDER]
    rs = pose_xy[:, MP_RSHOULDER]
    center_x = ((ls[:, 0] + rs[:, 0]) / 2).mean()
    center_y = ((ls[:, 1] + rs[:, 1]) / 2).mean()
    sh_width  = np.linalg.norm(rs - ls, axis=1).mean()

    print(f"\n{'─'*55}")
    print(f"  파일:   {name}")
    print(f"  shape:  ({T}, {seq.shape[1]})")
    print(f"  글로스: {glosses}  (U={U})")
    print(f"  T/U:    {T/U:.1f}  {'OK' if T >= 2*U else 'WARNING T<2U'}")
    print(f"  값 범위: [{seq.min():.3f}, {seq.max():.3f}]")
    print(f"  어깨 중심: ({center_x:.3f}, {center_y:.3f})  "
          f"← 0에 가까울수록 정규화 OK")
    print(f"  어깨 너비: {sh_width:.3f}  "
          f"← 1에 가까울수록 정규화 OK")

    nan_cnt = np.isnan(seq).sum()
    if nan_cnt:
        print(f"  [WARN] NaN: {nan_cnt}개")
    zero_frames = (seq == 0).all(axis=1).sum()
    print(f"  전체 제로 프레임: {zero_frames}개")


def plot_skeleton(seq: np.ndarray, glosses: list, name: str, frame_idx: int = None):
    """중간 프레임 스켈레톤을 matplotlib으로 시각화."""
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("  [SKIP] matplotlib 없음. pip install matplotlib")
        return

    T = seq.shape[0]
    # 손이 있는 프레임 우선 선택
    if frame_idx is not None:
        t = frame_idx
    else:
        lhand_active = ~(seq[:, 66:108] == 0).all(axis=1)
        rhand_active = ~(seq[:, 108:150] == 0).all(axis=1)
        both_active  = np.where(lhand_active & rhand_active)[0]
        either_active = np.where(lhand_active | rhand_active)[0]
        if len(both_active) > 0:
            t = int(both_active[len(both_active) // 2])
        elif len(either_active) > 0:
            t = int(either_active[len(either_active) // 2])
        else:
            t = T // 2

    pose_xy  = seq[t, :66].reshape(33, 2)
    lhand_xy = seq[t, 66:108].reshape(21, 2)
    rhand_xy = seq[t, 108:150].reshape(21, 2)

    fig, ax = plt.subplots(figsize=(5, 7))
    ax.set_aspect("equal")
    ax.invert_yaxis()   # 이미지 좌표계: y 아래로
    ax.set_facecolor("#1a1a2e")
    ax.set_title(f"{name}\nframe={t}/{T}  glosses={glosses}", fontsize=8)

    def draw_pts(pts, connections, color, pt_color):
        for i, j in connections:
            if pts[i].any() and pts[j].any():
                ax.plot([pts[i,0], pts[j,0]], [pts[i,1], pts[j,1]],
                        color=color, lw=1.5, alpha=0.8)
        mask = (pts != 0).any(axis=1)
        ax.scatter(pts[mask, 0], pts[mask, 1], c=pt_color, s=20, zorder=5)

    draw_pts(pose_xy,  POSE_CONNECTIONS,  "#4fc3f7", "#e0f7fa")
    draw_pts(lhand_xy, HAND_CONNECTIONS,  "#a5d6a7", "#c8e6c9")
    draw_pts(rhand_xy, HAND_CONNECTIONS,  "#ef9a9a", "#ffcdd2")

    # 어깨 중심 표시
    ls, rs = pose_xy[MP_LSHOULDER], pose_xy[MP_RSHOULDER]
    if ls.any() and rs.any():
        cx, cy = (ls + rs) / 2
        ax.axhline(cy, color="yellow", lw=0.5, alpha=0.3)
        ax.axvline(cx, color="yellow", lw=0.5, alpha=0.3)
        ax.scatter([cx], [cy], c="yellow", s=60, zorder=6, marker="+")

    plt.tight_layout()
    plt.show()


# ── main ──────────────────────────────────────────────────────────────────────

def main(args):
    print("=" * 55)
    print("sign_v2 데이터 검증")
    print("=" * 55)

    # 1. vocab 로드 (없으면 빌드)
    vocab = get_vocab(top_k=args.top_k)
    top_k_set = set(vocab.tokens[2:])

    # 2. 손 감지율 먼저 확인
    check_hand_presence()

    # 3. 캐시 파일 목록에서 랜덤 샘플링
    npy_files = sorted(CACHE_DIR.glob("mal_*.npy"))
    print(f"\n[cache] mal_*.npy 파일: {len(npy_files):,}개")

    # top-k 통과하는 파일만 필터
    valid_files = []
    for npy in npy_files:
        gf = CACHE_DIR / (npy.stem + ".json")
        if not gf.exists():
            continue
        try:
            glosses = json.loads(gf.read_text(encoding="utf-8"))
            if glosses and all(g in top_k_set for g in glosses):
                valid_files.append((npy, glosses))
        except Exception:
            continue

    print(f"[cache] top-{args.top_k} 필터 후: {len(valid_files):,}개")

    samples = random.sample(valid_files, min(args.n, len(valid_files)))

    # 3. 각 샘플 검증
    print(f"\n[샘플 {len(samples)}개 검증]")
    for npy_path, glosses in samples:
        arr = np.load(npy_path).astype(np.float32)

        # 192-dim 원본 체크
        if arr.shape[1] != 192:
            print(f"  [WARN] {npy_path.stem}: shape={arr.shape} — 192-dim 아님")
            continue

        # v2 변환 적용
        seq = extract_features(arr)

        print_stats(seq, glosses, npy_path.stem)

        if args.plot:
            plot_skeleton(seq, glosses, npy_path.stem)

    # 4. 전체 통계
    print(f"\n{'='*55}")
    print("[전체 데이터셋 통계]")
    vocab_ds = get_vocab(top_k=args.top_k)
    ds_train = MalDataset(vocab_ds, split="train", top_k=args.top_k)
    ds_val   = MalDataset(vocab_ds, split="val",   top_k=args.top_k)
    print(f"  train: {len(ds_train)}개  val: {len(ds_val)}개")

    T_list = [s.shape[0] for s, _ in [ds_train[i] for i in range(len(ds_train))]]
    U_list = [l.shape[0] for _, l in [ds_train[i] for i in range(len(ds_train))]]
    T_arr, U_arr = np.array(T_list), np.array(U_list)
    print(f"  시퀀스 길이(T): mean={T_arr.mean():.0f}  "
          f"min={T_arr.min()}  max={T_arr.max()}")
    print(f"  글로스 수(U):   mean={U_arr.mean():.1f}  "
          f"min={U_arr.min()}  max={U_arr.max()}")
    print(f"  T/U 비율:       mean={( T_arr/U_arr).mean():.1f}")
    print(f"  vocab 크기:     {len(vocab_ds)}개")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--top-k", type=int, default=500, dest="top_k")
    parser.add_argument("--n",     type=int, default=5,
                        help="확인할 샘플 수 (기본: 5)")
    parser.add_argument("--plot",  action="store_true",
                        help="matplotlib 스켈레톤 시각화")
    args = parser.parse_args()
    main(args)
