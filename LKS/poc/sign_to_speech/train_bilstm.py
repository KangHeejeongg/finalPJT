"""
BiLSTM-CTC training entrypoint for sign-to-speech.

Purpose:
- compare against the Conformer baseline under the same dataset pipeline
- provide a more Jetson-friendly temporal model
- allow explicit up-weighting of Malmoongchi when that domain under-trains

Examples:
    python -m sign_to_speech.train_bilstm --name bilstm_base
    python -m sign_to_speech.train_bilstm --name bilstm_mal2 --mal-sample-factor 2.0 --monitor-domain mix
    python -m sign_to_speech.train_bilstm --name bilstm_mal_only --no-aihub --monitor-domain mal
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import torch
import torch.nn as nn
from torch.utils.data import ConcatDataset, DataLoader, Dataset, WeightedRandomSampler

import sys

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import BATCH_SIZE, CACHE_DIR, CHECKPOINTS_DIR, DROPOUT, EPOCHS, GRAD_CLIP, LR
from sign_to_speech.dataset import get_or_build_vocab
from sign_to_speech.train import (
    CachedSignDataset,
    build_loader,
    find_last_checkpoint,
    weighted_wer,
    wer,
)
from core.sign_to_speech.bilstm_model import build_sign_bilstm_model, ctc_beam_decode, ctc_greedy_decode
from core.sign_to_speech.dataset import MalmoongchiSignDataset


def resolve_checkpoint_dir(run_name: str | None) -> Path:
    if run_name:
        return CHECKPOINTS_DIR / run_name
    return CHECKPOINTS_DIR / "bilstm"


def save_bilstm_checkpoint(path: Path, epoch, model, optimizer, scheduler, val_loss, val_wer, best_val_loss, best_val_wer, vocab, args):
    torch.save(
        {
            "epoch": epoch,
            "model": model.state_dict(),
            "optimizer": optimizer.state_dict(),
            "scheduler": scheduler.state_dict(),
            "val_loss": val_loss,
            "val_wer": val_wer,
            "best_val_loss": best_val_loss,
            "best_val_wer": best_val_wer,
            "vocab": vocab.tokens,
            "model_type": type(model).__name__,
            "model_family": "bilstm_ctc",
            "model_config": {
                "proj_dim": args.proj_dim,
                "hidden_dim": args.hidden_dim,
                "lstm_layers": args.lstm_layers,
                "conv_kernel": args.conv_kernel,
                "dropout": args.dropout,
            },
        },
        path,
    )


def build_domain_train_loader(
    datasets: list[Dataset],
    dataset_names: list[str],
    batch_size: int,
    device: torch.device,
    num_workers: int,
    mal_sample_factor: float,
):
    if len(datasets) == 1:
        return build_loader(datasets[0], batch_size, True, device, num_workers)

    weights = []
    total_len = 0
    for name, ds in zip(dataset_names, datasets):
        domain_weight = 1.0 / max(len(ds), 1)
        if name == "mal":
            domain_weight *= mal_sample_factor
        weights.extend([domain_weight] * len(ds))
        total_len += len(ds)

    return DataLoader(
        ConcatDataset(datasets),
        batch_size=batch_size,
        sampler=WeightedRandomSampler(
            weights=torch.tensor(weights, dtype=torch.double),
            num_samples=total_len,
            replacement=True,
        ),
        collate_fn=CachedSignDataset.collate_fn,
        num_workers=num_workers,
        pin_memory=(device.type == "cuda"),
    )


def build_monitor_score(
    domain_metrics: dict[str, tuple[float, float]],
    val_counts: dict[str, int],
    monitor_domain: str,
) -> tuple[float, float]:
    if monitor_domain in domain_metrics:
        return domain_metrics[monitor_domain]

    mix_wer = weighted_wer([(val_counts[name], metric[1]) for name, metric in domain_metrics.items()])
    mix_loss = weighted_wer([(val_counts[name], metric[0]) for name, metric in domain_metrics.items()])
    return mix_loss, mix_wer


def _compute_losses(
    model,
    criterion_ctc,
    criterion_token,
    batch,
    vocab,
    device,
    decode_mode: str = "greedy",
    token_aux_weight: float = 0.2,
):
    _, kp, kp_lens, labels, label_lens, segments, segment_targets = batch
    kp = kp.to(device)
    kp_lens = kp_lens.to(device)
    labels = labels.to(device)
    label_lens = label_lens.to(device)

    log_probs, encoded = model(kp, lengths=kp_lens)
    ctc_loss = criterion_ctc(log_probs, labels, kp_lens, label_lens)

    token_loss = torch.tensor(0.0, device=device)
    token_acc = 0.0
    if token_aux_weight > 0.0 and len(segments) > 0:
        segment_logits = model.classify_segments(encoded, segments)
        segment_targets = segment_targets.to(device)
        token_loss = criterion_token(segment_logits, segment_targets)
        token_acc = (segment_logits.argmax(dim=-1) == segment_targets).float().mean().item()

    total_loss = ctc_loss + token_aux_weight * token_loss

    preds = ctc_beam_decode(log_probs, vocab) if decode_mode == "beam" else ctc_greedy_decode(log_probs, vocab)
    tgt_strs = []
    offset = 0
    for ll in label_lens.tolist():
        tgt_strs.append(" ".join(vocab.tokens[j] for j in labels[offset : offset + ll].tolist()))
        offset += ll

    return total_loss, ctc_loss, token_loss, token_acc, preds, tgt_strs


def run_epoch_train(model, loader, criterion_ctc, criterion_token, optimizer, scaler, device, vocab, token_aux_weight: float):
    model.train()
    total_loss = total_ctc = total_token = total_acc = 0.0
    n = len(loader)
    t0 = time.time()

    for i, batch in enumerate(loader):
        optimizer.zero_grad()
        with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=(device.type == "cuda")):
            total, ctc, token, token_acc, _, _ = _compute_losses(
                model,
                criterion_ctc,
                criterion_token,
                batch,
                vocab,
                device,
                decode_mode="greedy",
                token_aux_weight=token_aux_weight,
            )

        scaler.scale(total).backward()
        scaler.unscale_(optimizer)
        nn.utils.clip_grad_norm_(model.parameters(), GRAD_CLIP)
        scaler.step(optimizer)
        scaler.update()

        if torch.isfinite(total):
            total_loss += total.item()
            total_ctc += ctc.item()
            total_token += token.item()
        total_acc += token_acc
        elapsed = time.time() - t0
        print(
            f"  [Train] {i+1:3d}/{n} loss={total_loss/(i+1):.4f} "
            f"ctc={total_ctc/(i+1):.4f} tok={total_token/(i+1):.4f} "
            f"tok_acc={total_acc/(i+1):.3f} {elapsed:.0f}s",
            end="\r",
            flush=True,
        )
    print()
    return total_loss / max(n, 1)


def run_epoch_val(model, loader, criterion_ctc, criterion_token, vocab, device, token_aux_weight: float):
    model.eval()
    total_loss = total_ctc = total_token = total_acc = 0.0
    pred_strs, tgt_strs = [], []
    n = len(loader)

    with torch.no_grad():
        for i, batch in enumerate(loader):
            with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=(device.type == "cuda")):
                total, ctc, token, token_acc, preds, targets = _compute_losses(
                    model,
                    criterion_ctc,
                    criterion_token,
                    batch,
                    vocab,
                    device,
                    decode_mode="greedy",
                    token_aux_weight=token_aux_weight,
                )
            if torch.isfinite(total):
                total_loss += total.item()
                total_ctc += ctc.item()
                total_token += token.item()
            total_acc += token_acc
            pred_strs.extend(preds)
            tgt_strs.extend(targets)
            print(
                f"  [Val]   {i+1:3d}/{n} loss={total_loss/(i+1):.4f} "
                f"ctc={total_ctc/(i+1):.4f} tok={total_token/(i+1):.4f} "
                f"tok_acc={total_acc/(i+1):.3f}",
                end="\r",
                flush=True,
            )
    print()
    return total_loss / max(n, 1), wer(pred_strs, tgt_strs)


def train(args):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device}")
    checkpoint_dir = resolve_checkpoint_dir(args.name)
    print(f"[checkpoints] {checkpoint_dir}")

    if not CACHE_DIR.exists() or not any(CACHE_DIR.glob("*.npy")):
        print("[train] cache not found. Run `python -m sign_to_speech.precache` first.")
        return

    vocab = get_or_build_vocab(force=args.rebuild_vocab)

    train_parts: list[Dataset] = []
    train_names: list[str] = []
    train_counts = {"aihub": 0, "mal": 0}
    val_counts = {"aihub": 0, "mal": 0}
    val_sets: dict[str, Dataset] = {}

    if not args.no_aihub:
        aihub_train_ds = CachedSignDataset("train", vocab, max_frames=args.max_frames, augment=args.augment)
        aihub_val_ds = CachedSignDataset("val", vocab, max_frames=args.max_frames, augment=False)
        train_parts.append(aihub_train_ds)
        train_names.append("aihub")
        train_counts["aihub"] = len(aihub_train_ds)
        val_counts["aihub"] = len(aihub_val_ds)
        val_sets["aihub"] = aihub_val_ds

    if not args.no_malmoongchi:
        mal_train = MalmoongchiSignDataset(
            vocab,
            split="train",
            max_frames=args.max_frames,
            augment=args.augment,
        )
        mal_val = MalmoongchiSignDataset(
            vocab,
            split="val",
            max_frames=args.max_frames,
            augment=False,
        )
        if len(mal_train) > 0:
            train_parts.append(mal_train)
            train_names.append("mal")
            train_counts["mal"] = len(mal_train)
        if len(mal_val) > 0:
            val_sets["mal"] = mal_val
            val_counts["mal"] = len(mal_val)

    if not train_parts:
        raise SystemExit("No training dataset selected.")
    if not val_sets:
        raise SystemExit("No validation dataset selected.")

    train_loader = build_domain_train_loader(
        train_parts,
        train_names,
        args.batch_size,
        device,
        args.num_workers,
        args.mal_sample_factor,
    )
    val_loaders = {
        name: build_loader(ds, args.batch_size, False, device, args.num_workers)
        for name, ds in val_sets.items()
    }

    total_train = sum(len(ds) for ds in train_parts)
    print(f"[train] total={total_train} (AIHub={train_counts['aihub']}, Mal={train_counts['mal']})")
    print(f"[val]   total={sum(val_counts.values())} (AIHub={val_counts['aihub']}, Mal={val_counts['mal']})")
    if len(train_parts) > 1:
        print(f"[train] sampler=balanced, mal_sample_factor={args.mal_sample_factor:.2f}")
    print(f"[monitor] domain={args.monitor_domain}")

    model = build_sign_bilstm_model(
        vocab_size=len(vocab),
        proj_dim=args.proj_dim,
        hidden_dim=args.hidden_dim,
        lstm_layers=args.lstm_layers,
        conv_kernel=args.conv_kernel,
        dropout=args.dropout,
    ).to(device)
    criterion_ctc = nn.CTCLoss(blank=0, zero_infinity=True)
    criterion_token = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer,
        mode="min",
        patience=4,
        factor=0.5,
    )
    scaler = torch.amp.GradScaler("cuda", enabled=(device.type == "cuda"))

    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    best_val_loss = float("inf")
    best_val_wer = float("inf")
    start_epoch = 1
    early_stop_count = 0

    if args.resume:
        ckpt_path = find_last_checkpoint(checkpoint_dir)
        if ckpt_path:
            print(f"[resume] loading {ckpt_path.name}")
            ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
            model.load_state_dict(ckpt["model"])
            optimizer.load_state_dict(ckpt["optimizer"])
            scheduler.load_state_dict(ckpt["scheduler"])
            start_epoch = ckpt["epoch"] + 1
            best_val_loss = ckpt.get("best_val_loss", float("inf"))
            best_val_wer = ckpt.get("best_val_wer", ckpt.get("val_wer", float("inf")))
        else:
            print("[resume] no checkpoint found, training from scratch")

    for epoch in range(start_epoch, args.epochs + 1):
        t_epoch = time.time()
        print(f"\n{'=' * 60}")
        print(f"Epoch {epoch:03d}/{args.epochs}")
        print(f"{'=' * 60}")

        train_loss = run_epoch_train(
            model,
            train_loader,
            criterion_ctc,
            criterion_token,
            optimizer,
            scaler,
            device,
            vocab,
            token_aux_weight=args.token_aux_weight,
        )

        domain_metrics: dict[str, tuple[float, float]] = {}
        for domain_name, val_loader in val_loaders.items():
            print(f"  [{domain_name.upper()} VAL]")
            domain_metrics[domain_name] = run_epoch_val(
                model,
                val_loader,
                criterion_ctc,
                criterion_token,
                vocab,
                device,
                token_aux_weight=args.token_aux_weight,
            )

        monitor_val_loss, monitor_val_wer = build_monitor_score(domain_metrics, val_counts, args.monitor_domain)
        scheduler.step(monitor_val_wer)
        lr_now = optimizer.param_groups[0]["lr"]
        elapsed = time.time() - t_epoch

        mix_val_wer = weighted_wer([(val_counts[name], metric[1]) for name, metric in domain_metrics.items()])
        mix_val_loss = weighted_wer([(val_counts[name], metric[0]) for name, metric in domain_metrics.items()])
        aihub_val_loss, aihub_val_wer = domain_metrics.get("aihub", (float("nan"), float("nan")))
        mal_val_loss, mal_val_wer = domain_metrics.get("mal", (float("nan"), float("nan")))
        print(
            f"  train_loss={train_loss:.4f}  "
            f"aihub_loss={aihub_val_loss:.4f} aihub_WER={aihub_val_wer:.3f}  "
            f"mal_loss={mal_val_loss:.4f} mal_WER={mal_val_wer:.3f}  "
            f"mix_loss={mix_val_loss:.4f} mix_WER={mix_val_wer:.3f}  "
            f"monitor={args.monitor_domain}:{monitor_val_wer:.3f}  "
            f"lr={lr_now:.2e}  {elapsed:.0f}s"
        )

        improved = monitor_val_wer < best_val_wer
        if improved:
            best_val_loss = monitor_val_loss
            best_val_wer = monitor_val_wer
            early_stop_count = 0
            save_bilstm_checkpoint(
                checkpoint_dir / "best.pt",
                epoch,
                model,
                optimizer,
                scheduler,
                monitor_val_loss,
                monitor_val_wer,
                best_val_loss,
                best_val_wer,
                vocab,
                args,
            )
            print(f"  [BEST] updated best checkpoint: {args.monitor_domain}_WER={monitor_val_wer:.4f}")
        else:
            early_stop_count += 1
            print(f"  [EARLY] no {args.monitor_domain} improvement ({early_stop_count}/{args.patience})")

        if epoch % 5 == 0:
            ckpt_name = checkpoint_dir / f"epoch_{epoch:03d}.pt"
            save_bilstm_checkpoint(
                ckpt_name,
                epoch,
                model,
                optimizer,
                scheduler,
                monitor_val_loss,
                monitor_val_wer,
                best_val_loss,
                best_val_wer,
                vocab,
                args,
            )
            print(f"  [CKPT] saved {ckpt_name.name}")

        if early_stop_count >= args.patience:
            print(f"  [EARLY STOP] patience reached at epoch {epoch}")
            break

    print("\nTraining complete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", type=str, default=None, help="Checkpoint run directory name")
    parser.add_argument("--epochs", type=int, default=EPOCHS)
    parser.add_argument("--batch_size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=LR)
    parser.add_argument("--weight_decay", type=float, default=1e-2)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--rebuild_vocab", action="store_true")
    parser.add_argument("--patience", type=int, default=8)
    parser.add_argument("--no-malmoongchi", action="store_true", dest="no_malmoongchi")
    parser.add_argument("--no-aihub", action="store_true", dest="no_aihub")
    parser.add_argument("--max_frames", type=int, default=256)
    parser.add_argument("--num_workers", type=int, default=0)
    parser.add_argument("--augment", action="store_true", default=True)
    parser.add_argument("--no_augment", action="store_false", dest="augment")
    parser.add_argument("--proj_dim", type=int, default=160)
    parser.add_argument("--hidden_dim", type=int, default=320)
    parser.add_argument("--lstm_layers", type=int, default=3)
    parser.add_argument("--conv_kernel", type=int, default=5)
    parser.add_argument("--dropout", type=float, default=DROPOUT)
    parser.add_argument("--token_aux_weight", type=float, default=0.2)
    parser.add_argument("--mal-sample-factor", type=float, default=1.5, dest="mal_sample_factor")
    parser.add_argument("--monitor-domain", choices=["aihub", "mal", "mix"], default="mix")
    args = parser.parse_args()
    train(args)
