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
from runtime.sign_to_speech.gloss_to_korean import gloss_to_korean
from runtime.sign_to_speech.infer import load_model
from core.sign_to_speech.model import ctc_greedy_decode


@torch.no_grad()
def _infer_seq(seq: np.ndarray, ckpt_path: Path) -> dict[str, str]:
    model, vocab = load_model(ckpt_path)
    device = next(model.parameters()).device
    x = torch.from_numpy(seq).float().unsqueeze(0).to(device)
    lengths = torch.tensor([x.shape[1]], dtype=torch.long, device=device)
    log_probs, _ = model(x, lengths=lengths)
    gloss = ctc_greedy_decode(log_probs, vocab)[0]
    korean = gloss_to_korean(gloss) if gloss.strip() else ""
    return {"gloss": gloss, "korean": korean}


def _default_ckpts() -> list[Path]:
    candidates = [
        CHECKPOINTS_DIR / "best_baseline_noaug_e078_wer04070.pt",
        CHECKPOINTS_DIR / "best_augment_v1_complex_e071_wer04677.pt",
        CHECKPOINTS_DIR / "best_augment_v2_norm_recovery_e075_bestwer04010.pt",
        CHECKPOINTS_DIR / "best_augment_v3_noise_framing_e084_wer03875.pt",
        CHECKPOINTS_DIR / "best.pt",
    ]
    return [p for p in candidates if p.exists()]


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare multiple CTC checkpoints on one signer sample.")
    parser.add_argument("--json", type=Path, required=True, help="signer_keypoints JSON path")
    parser.add_argument("--ckpt", type=Path, action="append", default=None, help="checkpoint path (repeatable)")
    parser.add_argument("--sample_size", type=int, default=300, help="number of cache samples for target stats")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    seq, signer_stats = load_signer_keypoints_json(args.json)
    if seq is None:
        raise SystemExit(f"usable frames 없음: {signer_stats}")

    ckpts = args.ckpt or _default_ckpts()
    if not ckpts:
        raise SystemExit("비교할 checkpoint를 찾지 못했습니다.")

    target_stats = sample_cache_distribution_stats(sample_size=args.sample_size, seed=args.seed)
    norm_seq = align_sequence_to_distribution(seq, target_stats)

    variants = {
        "raw": seq,
        "raw_stride2": seq[::2].copy(),
        "norm": norm_seq,
        "norm_stride2": norm_seq[::2].copy(),
    }

    print("SIGNER INPUT")
    print(
        f"  input={signer_stats['input_frames']} used={signer_stats['used_frames']} "
        f"empty_pose={signer_stats['empty_pose_frames']} "
        f"left_missing={signer_stats['left_hand_missing_ratio']:.2%} "
        f"right_missing={signer_stats['right_hand_missing_ratio']:.2%} "
        f"shape={signer_stats['shape']}"
    )

    sample_dist = sequence_distribution_stats(seq)
    print("\nDISTRIBUTION GAP")
    for key in ["T", "center_x_mean", "center_y_mean", "shoulder_w_mean", "x_std", "y_std", "hand_energy"]:
        print(
            f"  {key}: sample={sample_dist[key]:.6f} "
            f"train_mean={target_stats[key]:.6f}"
        )

    print("\nINFERENCE COMPARISON")
    for ckpt in ckpts:
        print(f"\n[{ckpt.name}]")
        for variant_name, variant_seq in variants.items():
            result = _infer_seq(variant_seq, ckpt)
            print(
                f"  - {variant_name:<12} T={len(variant_seq):>3} "
                f"gloss={result['gloss']!r} korean={result['korean']!r}"
            )


if __name__ == "__main__":
    main()
