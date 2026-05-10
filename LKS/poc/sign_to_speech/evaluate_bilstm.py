"""
BiLSTM-CTC evaluation with per-domain reporting.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import CHECKPOINTS_DIR
from sign_to_speech.dataset import Vocabulary
from sign_to_speech.evaluate import evaluate as run_eval
from core.sign_to_speech.bilstm_model import build_sign_bilstm_model


def load_model(ckpt_path: Path | None = None):
    if ckpt_path is None:
        ckpt_path = CHECKPOINTS_DIR / "bilstm" / "best.pt"
    if not ckpt_path.exists():
        raise FileNotFoundError(f"Checkpoint not found: {ckpt_path}")

    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    vocab = Vocabulary()
    vocab.tokens = ckpt["vocab"]
    vocab.stoi = {t: i for i, t in enumerate(vocab.tokens)}

    model_config = ckpt.get("model_config", {})
    model = build_sign_bilstm_model(
        vocab_size=len(vocab),
        proj_dim=model_config.get("proj_dim", 160),
        hidden_dim=model_config.get("hidden_dim", 320),
        lstm_layers=model_config.get("lstm_layers", 3),
        conv_kernel=model_config.get("conv_kernel", 5),
        dropout=model_config.get("dropout", 0.2),
    )
    model.load_state_dict(ckpt["model"])
    model.eval()

    print(f"[evaluate_bilstm] checkpoint: {ckpt_path.name}")
    print(
        f"  epoch={ckpt.get('epoch', '?')} "
        f"val_loss={ckpt.get('val_loss', float('nan')):.4f} "
        f"val_WER={ckpt.get('val_wer', float('nan')):.3f}"
    )
    if model_config:
        print(f"  model_config={model_config}")
    return model, vocab


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="BiLSTM Sign-to-Speech evaluation")
    parser.add_argument("--ckpt", type=Path, default=None)
    parser.add_argument("--split", choices=["train", "val"], default="val")
    parser.add_argument("--batch_size", type=int, default=32)
    parser.add_argument("--n_sample", type=int, default=10)
    parser.add_argument("--pipeline", action="store_true")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--export_csv", type=Path, default=None)
    parser.add_argument("--decode", choices=["beam", "greedy"], default="greedy")
    parser.add_argument("--max_frames", type=int, default=256)
    parser.add_argument("--domain", choices=["all", "aihub", "mal"], default="all")
    args = parser.parse_args()

    # Monkey-patch the evaluate module loader pattern by running its public function
    # after swapping in this module's load_model at import time.
    import sign_to_speech.evaluate as eval_module

    eval_module.load_model = load_model
    run_eval(
        ckpt_path=args.ckpt,
        split=args.split,
        batch_size=args.batch_size,
        n_sample=args.n_sample,
        pipeline=args.pipeline,
        seed=args.seed,
        export_csv=args.export_csv,
        decode_mode=args.decode,
        max_frames=args.max_frames,
        domain=args.domain,
    )
