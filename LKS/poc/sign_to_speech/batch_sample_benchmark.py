from __future__ import annotations

import sys
import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))  # LKS
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))         # LKS/poc

import torch

from core.config import CHECKPOINTS_DIR, OUTPUTS_DIR
from core.data_utils.distribution_alignment import (
    align_sequence_to_distribution,
    sample_cache_distribution_stats,
    sequence_distribution_stats,
)
from core.data_utils.signer_keypoints_loader import load_signer_keypoints_json
from core.sign_to_speech.model import ctc_greedy_decode
from runtime.sign_to_speech.gloss_to_korean import gloss_to_korean
from runtime.sign_to_speech.infer import load_model


def _default_ckpts() -> list[Path]:
    names = [
        "best_baseline_noaug_e078_wer04070.pt",
        "best_augment_v1_complex_e071_wer04677.pt",
        "best_augment_v2_norm_recovery_e075_bestwer04010.pt",
        "best_augment_v3_noise_framing_e084_wer03875.pt",
    ]
    return [CHECKPOINTS_DIR / name for name in names if (CHECKPOINTS_DIR / name).exists()]


@torch.no_grad()
def _infer_gloss(seq, ckpt_path: Path) -> tuple[str, str]:
    model, vocab = load_model(ckpt_path)
    device = next(model.parameters()).device
    x = torch.from_numpy(seq).float().unsqueeze(0).to(device)
    lengths = torch.tensor([x.shape[1]], dtype=torch.long, device=device)
    log_probs, _ = model(x, lengths=lengths)
    gloss = ctc_greedy_decode(log_probs, vocab)[0]
    korean = gloss_to_korean(gloss) if gloss.strip() else ""
    return gloss, korean


def _variant_map(seq):
    target = sample_cache_distribution_stats()
    norm = align_sequence_to_distribution(seq, target)
    return {
        "raw": seq,
        "raw_stride2": seq[::2].copy(),
        "norm": norm,
        "norm_stride2": norm[::2].copy(),
    }


def _write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "sample_name",
        "checkpoint",
        "variant",
        "blank",
        "gloss",
        "korean",
        "gloss_token_count",
        "input_frames",
        "used_frames",
        "empty_pose_frames",
        "left_hand_missing_ratio",
        "right_hand_missing_ratio",
        "seq_len",
        "center_x_mean",
        "center_y_mean",
        "shoulder_w_mean",
        "x_std",
        "y_std",
        "hand_energy",
    ]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _build_summary(rows: list[dict], json_count: int, ckpts: list[Path]) -> str:
    by_ckpt = defaultdict(list)
    by_sample = defaultdict(list)
    for row in rows:
        by_ckpt[row["checkpoint"]].append(row)
        by_sample[row["sample_name"]].append(row)

    lines: list[str] = []
    lines.append(f"# Sample Benchmark Summary")
    lines.append("")
    lines.append(f"- samples: `{json_count}`")
    lines.append(f"- checkpoints: `{len(ckpts)}`")
    lines.append(f"- variants per sample: `4`")
    lines.append("")

    lines.append("## Checkpoint Summary")
    lines.append("")
    lines.append("| checkpoint | blank/total | non_blank | norm_non_blank | norm_s2_non_blank |")
    lines.append("|---|---:|---:|---:|---:|")
    for ckpt in ckpts:
        name = ckpt.name
        rows_ckpt = by_ckpt[name]
        total = len(rows_ckpt)
        blank = sum(1 for r in rows_ckpt if r["blank"])
        non_blank = total - blank
        norm_non_blank = sum(1 for r in rows_ckpt if (not r["blank"]) and r["variant"] == "norm")
        norm_s2_non_blank = sum(1 for r in rows_ckpt if (not r["blank"]) and r["variant"] == "norm_stride2")
        lines.append(f"| {name} | {blank}/{total} | {non_blank} | {norm_non_blank} | {norm_s2_non_blank} |")
    lines.append("")

    lines.append("## Per Sample Best Hits")
    lines.append("")
    for sample_name, sample_rows in sorted(by_sample.items()):
        hits = [r for r in sample_rows if not r["blank"]]
        lines.append(f"### {sample_name}")
        if not hits:
            lines.append("- all blank")
            lines.append("")
            continue
        for r in hits:
            lines.append(
                f"- `{r['checkpoint']}` / `{r['variant']}` -> `{r['gloss']}`"
            )
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch benchmark signer_keypoints samples across checkpoints.")
    parser.add_argument("--json_dir", type=Path, required=True, help="directory containing signer_keypoints json files")
    parser.add_argument("--ckpt", type=Path, action="append", default=None, help="repeatable checkpoint path")
    parser.add_argument("--out_dir", type=Path, default=None, help="output directory")
    args = parser.parse_args()

    json_files = sorted(args.json_dir.glob("*.json"))
    if not json_files:
        raise SystemExit(f"json 없음: {args.json_dir}")

    ckpts = args.ckpt or _default_ckpts()
    if not ckpts:
        raise SystemExit("checkpoint 없음")

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    out_dir = args.out_dir or (OUTPUTS_DIR / "sample_benchmark" / timestamp)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"json files: {len(json_files)}")
    for p in json_files:
        print(f"  - {p.name}")

    print("checkpoints:")
    for p in ckpts:
        print(f"  - {p.name}")

    rows: list[dict] = []
    for sample_idx, json_path in enumerate(json_files, start=1):
        print(f"\n[{sample_idx}/{len(json_files)}] {json_path.name}")
        seq, stats = load_signer_keypoints_json(json_path)
        if seq is None:
            print(f"  usable frames 없음: {stats}")
            continue

        dist = sequence_distribution_stats(seq)
        variants = _variant_map(seq)
        for ckpt in ckpts:
            print(f"  ckpt: {ckpt.name}")
            for variant_name, arr in variants.items():
                gloss, korean = _infer_gloss(arr, ckpt)
                row = {
                    "sample_name": json_path.name,
                    "checkpoint": ckpt.name,
                    "variant": variant_name,
                    "blank": int(not gloss.strip()),
                    "gloss": gloss,
                    "korean": korean,
                    "gloss_token_count": len(gloss.split()) if gloss.strip() else 0,
                    "input_frames": stats["input_frames"],
                    "used_frames": stats["used_frames"],
                    "empty_pose_frames": stats["empty_pose_frames"],
                    "left_hand_missing_ratio": round(float(stats["left_hand_missing_ratio"]), 6),
                    "right_hand_missing_ratio": round(float(stats["right_hand_missing_ratio"]), 6),
                    "seq_len": len(arr),
                    "center_x_mean": round(dist["center_x_mean"], 6),
                    "center_y_mean": round(dist["center_y_mean"], 6),
                    "shoulder_w_mean": round(dist["shoulder_w_mean"], 6),
                    "x_std": round(dist["x_std"], 6),
                    "y_std": round(dist["y_std"], 6),
                    "hand_energy": round(dist["hand_energy"], 6),
                }
                rows.append(row)
                print(f"    - {variant_name:<12} -> {gloss!r}")

    csv_path = out_dir / "results.csv"
    json_path = out_dir / "results.json"
    md_path = out_dir / "summary.md"

    _write_csv(rows, csv_path)
    json_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(_build_summary(rows, len(json_files), ckpts), encoding="utf-8")

    print(f"\nsaved:")
    print(f"  - {csv_path}")
    print(f"  - {json_path}")
    print(f"  - {md_path}")


if __name__ == "__main__":
    main()
