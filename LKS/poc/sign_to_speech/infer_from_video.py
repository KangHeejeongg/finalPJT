"""
MP4 영상 → MediaPipe keypoint 추출 → CTC 추론.

Usage:
    python -m sign_to_speech.infer_from_video --video path/to/video.mp4
    python -m sign_to_speech.infer_from_video --video path/to/video.mp4 --ckpt ../data/derived/checkpoints/mal_finetune_v1/best.pt
    python -m sign_to_speech.infer_from_video --video path/to/video.mp4 --ckpt a.pt --ckpt b.pt
"""
from __future__ import annotations

import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))  # LKS
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))         # LKS/poc

import torch
import numpy as np

from core.config import CHECKPOINTS_DIR
from core.data_utils.video_to_keypoints import video_to_keypoints
from core.data_utils.sequence_masking import apply_model_input_mask
from core.data_utils.distribution_alignment import (
    align_sequence_to_distribution,
    sample_cache_distribution_stats,
    sequence_distribution_stats,
)
from core.sign_to_speech.model import ctc_greedy_decode
from runtime.sign_to_speech.infer import load_model
from runtime.sign_to_speech.gloss_to_korean import gloss_to_korean

_MP_L, _MP_R = 11, 12

def shoulder_normalize(seq: np.ndarray) -> np.ndarray:
    """학습 캐시와 동일한 어깨 기준 정규화."""
    out = np.clip(seq, 0.0, 1.0).astype(np.float32)
    lx = out[:, _MP_L*2]; ly = out[:, _MP_L*2+1]
    rx = out[:, _MP_R*2]; ry = out[:, _MP_R*2+1]
    cx = (lx+rx)/2; cy = (ly+ry)/2
    sw = np.maximum(np.sqrt((rx-lx)**2+(ry-ly)**2), 0.05)
    out[:, 0::2] = (out[:, 0::2] - cx[:,None]) / sw[:,None]
    out[:, 1::2] = (out[:, 1::2] - cy[:,None]) / sw[:,None]
    return out


@torch.no_grad()
def _infer(seq: np.ndarray, ckpt_path: Path) -> tuple[str, str]:
    model, vocab = load_model(ckpt_path)
    device = next(model.parameters()).device
    x = torch.from_numpy(seq).float().unsqueeze(0).to(device)
    lengths = torch.tensor([x.shape[1]], dtype=torch.long, device=device)
    log_probs, _ = model(x, lengths=lengths)
    gloss = ctc_greedy_decode(log_probs, vocab)[0]
    korean = gloss_to_korean(gloss) if gloss.strip() else "(빈 결과)"
    return gloss, korean


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", type=Path, required=True, help="MP4 영상 경로")
    parser.add_argument("--ckpt", type=Path, action="append", default=None, help="체크포인트 경로 (반복 가능)")
    parser.add_argument("--stride", type=int, default=1, help="frame stride (기본=1)")
    parser.add_argument("--model_complexity", type=int, default=1, choices=[0, 1, 2],
                        help="MediaPipe 모델 복잡도 (precache --fast 썼으면 0)")
    parser.add_argument("--smooth_sigma", type=float, default=1.0,
                        help="temporal smoothing sigma (precache --fast 썼으면 0.0)")
    parser.add_argument("--fast", action="store_true",
                        help="precache --fast 설정과 맞춤 (model_complexity=0, stride=2, smooth_sigma=0)")
    parser.add_argument("--mirror", action="store_true",
                        help="x 좌표를 (1-x)로 반전 + lhand/rhand 교환 (웹캠 셀피 모드 보정)")
    args = parser.parse_args()

    if args.fast:
        args.model_complexity = 0
        args.stride = max(args.stride, 2)
        args.smooth_sigma = 0.0

    ckpts = args.ckpt or [CHECKPOINTS_DIR / "best.pt"]

    print(f"[video] {args.video.name}  ({args.video})")
    print(f"[extract] MediaPipe Holistic 실행 중... (complexity={args.model_complexity}, stride={args.stride}, smooth={args.smooth_sigma})")
    seq = video_to_keypoints(
        args.video,
        frame_stride=args.stride,
        model_complexity=args.model_complexity,
        smooth_sigma=args.smooth_sigma,
    )

    if seq is None:
        print("[ERROR] pose 검출 실패 — 영상에서 사람을 찾지 못했습니다.")
        return

    print(f"[extract] {len(seq)}프레임  dim={seq.shape[1]}")

    if args.mirror:
        # x 좌표 반전: 홀수 인덱스(x)를 1-x로 변환하고 lhand/rhand 블록 교환
        from core.config import LHAND_START, RHAND_START, HAND_DIM
        seq[:, 0::2] = 1.0 - seq[:, 0::2]          # 모든 x좌표 반전
        lhand = seq[:, LHAND_START:RHAND_START].copy()
        rhand = seq[:, RHAND_START:RHAND_START + HAND_DIM].copy()
        seq[:, LHAND_START:RHAND_START] = rhand     # lhand ↔ rhand 교환
        seq[:, RHAND_START:RHAND_START + HAND_DIM] = lhand
        print(f"[mirror] x좌표 반전 + lhand/rhand 교환 적용")

    seq = shoulder_normalize(seq)
    print(f"[norm]  어깨 정규화 완료  range=[{seq.min():.2f}, {seq.max():.2f}]")

    seq, mask_stats = apply_model_input_mask(seq)
    print(f"[mask]  lower_body 제거={mask_stats.get('lower_body_pose_points', 0):.0f}pt")

    variants = {
        "shoulder_norm":        seq,
        "shoulder_norm_s2":     seq[::2].copy(),
    }

    print()
    for ckpt in ckpts:
        if not ckpt.exists():
            print(f"[SKIP] 체크포인트 없음: {ckpt}")
            continue
        print(f"{'='*60}")
        print(f"checkpoint: {ckpt.name}")
        print(f"{'='*60}")
        for vname, arr in variants.items():
            gloss, korean = _infer(arr, ckpt)
            result = f"{gloss!r}" if gloss.strip() else "(blank)"
            print(f"  {vname:<14} → gloss: {result}")
            if gloss.strip():
                print(f"  {'':14}   한국어: {korean}")
        print()


if __name__ == "__main__":
    main()
