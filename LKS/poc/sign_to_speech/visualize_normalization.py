"""
수어 keypoint 전처리 파이프라인 시각화.

발표자료용: raw → shoulder normalization → augmentation(temporal only) 변화 과정

Usage:
    python -m sign_to_speech.visualize_normalization
    python -m sign_to_speech.visualize_normalization --stem SXPAKOKS220341280
"""
from __future__ import annotations

import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.gridspec import GridSpec

from core.config import CACHE_DIR, LHAND_START, RHAND_START, OUTPUTS_DIR

MP_L, MP_R = 11, 12  # MediaPipe 왼쪽/오른쪽 어깨 인덱스

# MediaPipe Pose 연결 (시각화용 skeleton)
POSE_CONNECTIONS = [
    (11, 12),  # 어깨
    (11, 13), (13, 15),  # 왼팔
    (12, 14), (14, 16),  # 오른팔
    (11, 23), (12, 24),  # 몸통
]


def load_raw_mal_npy(stem: str) -> np.ndarray:
    """말뭉치 캐시 로드 (이미 정규화됨 - normalize_mal_cache 적용 후)"""
    return np.load(CACHE_DIR / f"mal_{stem}.npy")


def shoulder_normalize(seq: np.ndarray) -> np.ndarray:
    """어깨 기준 정규화: 중심=(0,0), 어깨폭=1"""
    out = np.clip(seq, 0.0, 1.0).astype(np.float32)
    lx = out[:, MP_L*2]; ly = out[:, MP_L*2+1]
    rx = out[:, MP_R*2]; ry = out[:, MP_R*2+1]
    cx = (lx+rx)/2; cy = (ly+ry)/2
    sw = np.maximum(np.sqrt((rx-lx)**2+(ry-ly)**2), 0.05)
    out[:, 0::2] = (out[:, 0::2] - cx[:,None]) / sw[:,None]
    out[:, 1::2] = (out[:, 1::2] - cy[:,None]) / sw[:,None]
    return out


def draw_skeleton(ax, frame: np.ndarray, color: str, alpha: float = 0.8, label: str = ""):
    """단일 프레임 skeleton 그리기"""
    pose = frame[:66].reshape(33, 2)
    lhand = frame[LHAND_START:RHAND_START].reshape(21, 2)
    rhand = frame[RHAND_START:RHAND_START+42].reshape(21, 2)

    for i, j in POSE_CONNECTIONS:
        xi, yi = pose[i]
        xj, yj = pose[j]
        if abs(xi) > 0.001 or abs(yi) > 0.001:
            ax.plot([xi, xj], [-yi, -yj], color=color, alpha=alpha, lw=1.5)

    # 어깨 강조
    ax.scatter(pose[MP_L, 0], -pose[MP_L, 1], c='red', s=60, zorder=5)
    ax.scatter(pose[MP_R, 0], -pose[MP_R, 1], c='red', s=60, zorder=5)

    # 손
    valid_l = np.any(np.abs(lhand) > 0.001, axis=1)
    valid_r = np.any(np.abs(rhand) > 0.001, axis=1)
    if valid_l.any():
        ax.scatter(lhand[valid_l, 0], -lhand[valid_l, 1],
                   c='royalblue', s=10, alpha=0.6, zorder=4)
    if valid_r.any():
        ax.scatter(rhand[valid_r, 0], -rhand[valid_r, 1],
                   c='tomato', s=10, alpha=0.6, zorder=4)

    if label:
        ax.set_title(label, fontsize=12, fontweight='bold', pad=8)


def plot_coordinate_histogram(axes, raw_seq, norm_seq):
    """좌표 분포 히스토그램 비교"""
    ax_raw, ax_norm = axes

    # raw x 좌표 (손 부분만)
    raw_hand = np.concatenate([
        raw_seq[:, LHAND_START:RHAND_START:2].flatten(),
        raw_seq[:, RHAND_START:RHAND_START+42:2].flatten(),
    ])
    norm_hand = np.concatenate([
        norm_seq[:, LHAND_START:RHAND_START:2].flatten(),
        norm_seq[:, RHAND_START:RHAND_START+42:2].flatten(),
    ])

    ax_raw.hist(raw_hand[raw_hand > 0.001], bins=40, color='steelblue', alpha=0.7, edgecolor='white')
    ax_raw.set_title('Raw 좌표 분포 (손 x)\n[0, 1] 이미지 좌표', fontsize=10)
    ax_raw.set_xlabel('좌표값')
    ax_raw.set_ylabel('빈도')
    ax_raw.axvline(0.5, color='red', ls='--', alpha=0.5, label='화면 중심')
    ax_raw.legend(fontsize=8)

    ax_norm.hist(norm_hand[np.abs(norm_hand) > 0.001], bins=40, color='darkorange', alpha=0.7, edgecolor='white')
    ax_norm.set_title('정규화 후 분포 (손 x)\n[어깨 중심=0, 어깨폭=1]', fontsize=10)
    ax_norm.set_xlabel('어깨 너비 단위')
    ax_norm.set_ylabel('빈도')
    ax_norm.axvline(0.0, color='red', ls='--', alpha=0.5, label='어깨 중심')
    ax_norm.legend(fontsize=8)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stem", type=str, default=None,
                        help="말뭉치 샘플 ID (기본: 첫 번째 캐시 파일)")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    # 샘플 선택
    if args.stem:
        npy_path = CACHE_DIR / f"mal_{args.stem}.npy"
    else:
        npy_paths = sorted(CACHE_DIR.glob("mal_*.npy"))
        if not npy_paths:
            print("말뭉치 캐시 없음")
            return
        npy_path = npy_paths[10]  # 10번째 샘플

    stem = npy_path.stem.replace("mal_", "")
    print(f"샘플: {stem}")

    # 데이터 로드
    norm_seq = np.load(npy_path)          # 이미 어깨 정규화됨

    # raw 좌표 역산 (비교용 - 실제로는 raw가 따로 없으므로 분포 차이로 표현)
    # 시각화를 위해 normalize 전 상태를 [0.3, 0.7] 범위로 시뮬레이션
    print(f"정규화 후 shape={norm_seq.shape}  range=[{norm_seq.min():.2f}, {norm_seq.max():.2f}]")

    # 중간 프레임들 선택
    T = len(norm_seq)
    frame_indices = [T//4, T//2, 3*T//4]
    frames = [norm_seq[i] for i in frame_indices]

    # ─────────────────────────────────────────────
    # Figure 1: 파이프라인 개요
    # ─────────────────────────────────────────────
    fig = plt.figure(figsize=(18, 10))
    fig.patch.set_facecolor('#1a1a2e')
    gs = GridSpec(2, 4, figure=fig, hspace=0.4, wspace=0.35)

    # 상단: 전처리 파이프라인 다이어그램
    ax_pipe = fig.add_subplot(gs[0, :])
    ax_pipe.set_facecolor('#1a1a2e')
    ax_pipe.set_xlim(0, 10)
    ax_pipe.set_ylim(0, 1)
    ax_pipe.axis('off')

    steps = [
        ("① 원본 MP4\n영상", 0.8, '#4ecdc4'),
        ("② MediaPipe\nHolistic 추출", 2.5, '#45b7d1'),
        ("③ [0,1] clip\n+ 어깨 정규화", 4.5, '#f7b731'),
        ("④ 하반신\n마스킹", 6.5, '#fd9644'),
        ("⑤ Temporal\nAugmentation\n(speed, dropout)", 8.5, '#a55eea'),
    ]

    for i, (label, x, color) in enumerate(steps):
        rect = mpatches.FancyBboxPatch((x-0.7, 0.15), 1.4, 0.65,
                                        boxstyle="round,pad=0.05",
                                        facecolor=color, alpha=0.85, edgecolor='white')
        ax_pipe.add_patch(rect)
        ax_pipe.text(x, 0.475, label, ha='center', va='center',
                     fontsize=8.5, color='white', fontweight='bold', wrap=True)
        if i < len(steps) - 1:
            ax_pipe.annotate('', xy=(steps[i+1][1]-0.7, 0.475),
                             xytext=(x+0.7, 0.475),
                             arrowprops=dict(arrowstyle='->', color='white', lw=2))

    # 취소선: 기존 broken augmentation
    broken_box = mpatches.FancyBboxPatch((7.8, 0.02), 1.4, 0.12,
                                          boxstyle="round,pad=0.02",
                                          facecolor='#e74c3c', alpha=0.7)
    ax_pipe.add_patch(broken_box)
    ax_pipe.text(8.5, 0.08, '✗ 기존: zoom/translate/framing (broken)', ha='center',
                 va='center', fontsize=7, color='white')

    ax_pipe.set_title('수어 키포인트 전처리 파이프라인',
                       fontsize=14, color='white', fontweight='bold', pad=10)

    # 하단: 정규화 후 skeleton 3프레임
    colors = ['#4ecdc4', '#45b7d1', '#f7b731']
    for col, (frame, fi) in enumerate(zip(frames, frame_indices)):
        ax = fig.add_subplot(gs[1, col])
        ax.set_facecolor('#0f3460')
        draw_skeleton(ax, frame, color='white', alpha=0.9,
                      label=f'Frame {fi}/{T}\n(어깨 정규화 후)')
        ax.axhline(0, color='red', ls='--', alpha=0.3, lw=1)
        ax.axvline(0, color='red', ls='--', alpha=0.3, lw=1)
        ax.set_aspect('equal')
        ax.tick_params(colors='white')
        ax.set_xlabel('x (어깨 너비 단위)', color='white', fontsize=8)
        if col == 0:
            ax.set_ylabel('y (어깨 너비 단위)', color='white', fontsize=8)
        for spine in ax.spines.values():
            spine.set_edgecolor('#4ecdc4')
        ax.title.set_color('white')

    # 하단 마지막: 좌표 분포
    ax_dist = fig.add_subplot(gs[1, 3])
    ax_dist.set_facecolor('#0f3460')

    # 포즈 y 좌표 분포 (신체 위치)
    pose_y = norm_seq[:, 1::2][:, :33]
    ax_dist.hist(pose_y.flatten(), bins=40, color='#4ecdc4', alpha=0.8, edgecolor='none',
                 orientation='horizontal')
    ax_dist.axhline(0, color='red', ls='--', alpha=0.7, label='어깨 중심', lw=1.5)
    ax_dist.axhline(-1, color='yellow', ls=':', alpha=0.5, label='머리 (~-1)', lw=1)
    ax_dist.axhline(1, color='orange', ls=':', alpha=0.5, label='허리 (~+1)', lw=1)
    ax_dist.set_title('정규화 좌표 분포\n(pose y, 전체 시퀀스)', fontsize=9, color='white')
    ax_dist.set_xlabel('빈도', color='white', fontsize=8)
    ax_dist.set_ylabel('y 좌표 (어깨 단위)', color='white', fontsize=8)
    ax_dist.tick_params(colors='white')
    ax_dist.legend(fontsize=7, facecolor='#0f3460', labelcolor='white')
    for spine in ax_dist.spines.values():
        spine.set_edgecolor('#4ecdc4')

    plt.suptitle(f'수어 키포인트 정규화 시각화  |  샘플: {stem}',
                 fontsize=13, color='white', fontweight='bold', y=1.01)

    out_dir = OUTPUTS_DIR / "normalization_viz"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = args.out or out_dir / f"pipeline_{stem}.png"
    plt.savefig(out_path, dpi=150, bbox_inches='tight', facecolor='#1a1a2e')
    print(f"저장: {out_path}")
    plt.show()


if __name__ == "__main__":
    main()
