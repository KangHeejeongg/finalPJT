from __future__ import annotations

import argparse
from pathlib import Path

import torch

from core.config import CHECKPOINTS_DIR
from core.data_utils.distribution_alignment import (
    align_sequence_to_distribution,
    sample_cache_distribution_stats,
    sequence_distribution_stats,
)
from core.data_utils.signer_keypoints_loader import load_signer_keypoints_json
from runtime.sign_to_speech.infer import load_model
from core.sign_to_speech.model import ctc_greedy_decode


@torch.no_grad()
def _infer_gloss(seq, ckpt_path: Path) -> str:
    model, vocab = load_model(ckpt_path)
    device = next(model.parameters()).device
    x = torch.from_numpy(seq).float().unsqueeze(0).to(device)
    lengths = torch.tensor([x.shape[1]], dtype=torch.long, device=device)
    log_probs, _ = model(x, lengths=lengths)
    return ctc_greedy_decode(log_probs, vocab)[0]


def _default_ckpts() -> list[Path]:
    names = [
        "best_baseline_noaug_e078_wer04070.pt",
        "best_augment_v1_complex_e071_wer04677.pt",
        "best_augment_v2_norm_recovery_e075_bestwer04010.pt",
        "best_augment_v3_noise_framing_e084_wer03875.pt",
    ]
    return [CHECKPOINTS_DIR / name for name in names if (CHECKPOINTS_DIR / name).exists()]


def _variant_rows(seq):
    target = sample_cache_distribution_stats()
    norm = align_sequence_to_distribution(seq, target)
    return [
        ("raw", seq),
        ("raw_stride2", seq[::2].copy()),
        ("norm", norm),
        ("norm_stride2", norm[::2].copy()),
    ]


def _print_dist(seq):
    target = sample_cache_distribution_stats()
    stats = sequence_distribution_stats(seq)
    print("Distribution Gap")
    print(f"{'metric':<18} {'sample':>12} {'train_mean':>12}")
    print("-" * 46)
    for key in ["T", "center_x_mean", "center_y_mean", "shoulder_w_mean", "x_std", "y_std", "hand_energy"]:
        print(f"{key:<18} {stats[key]:>12.6f} {target[key]:>12.6f}")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Pretty comparison report for one signer_keypoints sample.")
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--ckpt", type=Path, action="append", default=None, help="repeatable checkpoint path")
    args = parser.parse_args()

    seq, stats = load_signer_keypoints_json(args.json)
    if seq is None:
        raise SystemExit(f"usable frames 없음: {stats}")

    print("Signer Input")
    print(
        f"  input={stats['input_frames']} used={stats['used_frames']} "
        f"empty_pose={stats['empty_pose_frames']} "
        f"left_missing={stats['left_hand_missing_ratio']:.2%} "
        f"right_missing={stats['right_hand_missing_ratio']:.2%} "
        f"shape={stats['shape']}"
    )
    print()
    _print_dist(seq)

    ckpts = args.ckpt or _default_ckpts()
    if not ckpts:
        raise SystemExit("비교할 checkpoint를 찾지 못했습니다.")

    variants = _variant_rows(seq)

    print("Inference Comparison")
    header = f"{'model':<48} {'raw':<16} {'raw_s2':<16} {'norm':<16} {'norm_s2':<16}"
    print(header)
    print("-" * len(header))
    for ckpt in ckpts:
        glosses = []
        for _, arr in variants:
            gloss = _infer_gloss(arr, ckpt)
            glosses.append(gloss if gloss else "(blank)")
        print(
            f"{ckpt.name:<48} "
            f"{glosses[0]:<16} {glosses[1]:<16} {glosses[2]:<16} {glosses[3]:<16}"
        )


if __name__ == "__main__":
    main()
