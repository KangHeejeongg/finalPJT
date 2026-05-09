"""
Sign-to-Speech training with:
- sentence-level CTC loss
- token-level auxiliary classification loss from morpheme segments

Validation policy:
- checkpoint / early stop / scheduler can be driven by AIHub / Malmoongchi / mixed-domain WER
- Malmoongchi validation is reported separately
- mixed-domain WER is reported for reference or monitoring
"""
import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import ConcatDataset, DataLoader, Dataset, WeightedRandomSampler

import sys

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    BATCH_SIZE,
    CACHE_DIR,
    CHECKPOINTS_DIR,
    EPOCHS,
    GRAD_CLIP,
    LR,
    MAX_SEGMENT_FRAMES,
    SEGMENT_MANIFEST_DIR,
    TOKEN_AUX_LOSS_WEIGHT,
    TRAIN_CSV,
    VAL_CSV,
)
from sign_to_speech.dataset import get_or_build_vocab
from sign_to_speech.model import build_sign_model, ctc_beam_decode, ctc_greedy_decode
from core.data_utils.sequence_masking import apply_model_input_mask
from core.sign_to_speech.dataset import MalmoongchiSignDataset


class CachedSignDataset(Dataset):
    def __init__(self, split: str, vocab, max_frames: int = 512, augment: bool = False):
        assert split in ("train", "val")
        csv_path = TRAIN_CSV if split == "train" else VAL_CSV

        self.split = split
        self.vocab = vocab
        self.max_frames = max_frames
        self.segment_map = self._load_segment_manifest(split)
        self.samples = self._load(csv_path)

        if augment and split == "train":
            from core.data_utils.augment import KeypointAugmentor

            self.augmentor = KeypointAugmentor(max_frames=max_frames)
        else:
            self.augmentor = None

        aug_str = "augment=ON" if self.augmentor else "augment=OFF"
        print(f"[{split}] loaded {len(self.samples)} samples (vocab={len(vocab)}, {aug_str})")

    def _load_segment_manifest(self, split: str) -> dict[str, list[dict]]:
        manifest_path = SEGMENT_MANIFEST_DIR / f"{split}_segments.json"
        if not manifest_path.exists():
            from sign_to_speech.build_segment_manifest import build_segment_manifest

            print(f"[{split}] segment manifest missing -> building")
            build_segment_manifest()
        if not manifest_path.exists():
            return {}
        with open(manifest_path, encoding="utf-8") as f:
            return json.load(f)

    def _load(self, csv_path: Path):
        samples = []
        missing = []
        with open(csv_path, encoding="euc-kr") as f:
            reader = csv.reader(f)
            next(reader, None)
            for row in reader:
                if len(row) < 3 or not row[2].strip():
                    continue
                name = row[1].replace(".mp4", "")
                npy_path = CACHE_DIR / f"{name}.npy"
                if not npy_path.exists():
                    missing.append(name)
                    continue

                label_ids = self.vocab.encode(row[2].strip().split())
                raw_segments = self.segment_map.get(name, [])
                samples.append((name, npy_path, label_ids, raw_segments))

        if missing:
            print(f"  [WARN] cache missing for {len(missing)} samples")
        return samples

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, idx):
        name, npy_path, label_ids, raw_segments = self.samples[idx]
        seq = np.load(npy_path)

        if self.augmentor is not None:
            seq = self.augmentor(seq)
        seq, _ = apply_model_input_mask(seq)

        seq_len = min(len(seq), self.max_frames)
        seq = seq[:seq_len]

        segments = []
        for seg in raw_segments:
            gloss = seg["gloss"]
            label = self.vocab.stoi.get(gloss)
            if label is None or label <= 1:
                continue

            start = int(seg["start_frame"])
            end = int(seg["end_frame"])
            if start >= seq_len:
                continue
            end = min(end, seq_len, start + MAX_SEGMENT_FRAMES)
            if end <= start:
                continue
            segments.append({"start": start, "end": end, "label": label, "gloss": gloss})

        return (
            name,
            torch.from_numpy(seq),
            torch.tensor(label_ids, dtype=torch.long),
            segments,
        )

    @staticmethod
    def collate_fn(batch):
        names, kps, labels, segment_lists = zip(*batch)
        lengths = [k.shape[0] for k in kps]
        max_t = max(lengths)
        batch_size, dim = len(kps), kps[0].shape[1]

        kp_pad = torch.zeros(batch_size, max_t, dim)
        for i, (k, t) in enumerate(zip(kps, lengths)):
            kp_pad[i, :t] = k

        label_cat = torch.cat(labels)
        label_lens = [len(l) for l in labels]

        segments = []
        segment_targets = []
        for batch_idx, segs in enumerate(segment_lists):
            for seg in segs:
                segments.append(
                    {
                        "batch_idx": batch_idx,
                        "start": seg["start"],
                        "end": seg["end"],
                        "gloss": seg["gloss"],
                    }
                )
                segment_targets.append(seg["label"])

        return (
            list(names),
            kp_pad,
            torch.tensor(lengths, dtype=torch.long),
            label_cat,
            torch.tensor(label_lens, dtype=torch.long),
            segments,
            torch.tensor(segment_targets, dtype=torch.long),
        )


class WarmupScheduler:
    """Linear LR warmup for N epochs, then delegates to a wrapped scheduler."""

    def __init__(self, optimizer, warmup_epochs: int, peak_lr: float, after_scheduler):
        self.optimizer = optimizer
        self.warmup_epochs = warmup_epochs
        self.peak_lr = peak_lr
        self.after_scheduler = after_scheduler
        self._epoch = 0
        self._set_lr(peak_lr / max(warmup_epochs, 1))

    def step(self, metric=None):
        self._epoch += 1
        if self._epoch <= self.warmup_epochs:
            self._set_lr(self.peak_lr * self._epoch / self.warmup_epochs)
        else:
            self.after_scheduler.step(metric)

    def _set_lr(self, lr: float):
        for pg in self.optimizer.param_groups:
            pg["lr"] = lr

    def state_dict(self) -> dict:
        return {"warmup_epoch": self._epoch, "after": self.after_scheduler.state_dict()}

    def load_state_dict(self, d: dict):
        self._epoch = d.get("warmup_epoch", 0)
        self.after_scheduler.load_state_dict(d["after"])
        if self._epoch <= self.warmup_epochs:
            self._set_lr(self.peak_lr * self._epoch / self.warmup_epochs)


def wer(pred_seqs: list[str], tgt_seqs: list[str]) -> float:
    total_err = total_words = 0
    for pred, tgt in zip(pred_seqs, tgt_seqs):
        p, t = pred.split(), tgt.split()
        dp = list(range(len(t) + 1))
        for pi in p:
            new = [dp[0] + 1]
            for j, tj in enumerate(t):
                new.append(min(dp[j] + (pi != tj), dp[j + 1] + 1, new[-1] + 1))
            dp = new
        total_err += dp[-1]
        total_words += len(t)
    return total_err / max(total_words, 1)


def save_checkpoint(path: Path, epoch, model, optimizer, scheduler, val_loss, val_wer, best_val_loss, best_val_wer, vocab):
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
        },
        path,
    )


def find_last_checkpoint(checkpoint_dir: Path) -> Path | None:
    ckpts = sorted(
        checkpoint_dir.glob("epoch_*.pt"),
        key=lambda p: int(p.stem.split("_")[1]),
    )
    return ckpts[-1] if ckpts else None


def resolve_checkpoint_dir(run_name: str | None) -> Path:
    if run_name:
        return CHECKPOINTS_DIR / run_name
    return CHECKPOINTS_DIR


def build_loader(dataset, batch_size: int, shuffle: bool, device: torch.device, num_workers: int):
    return DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=shuffle,
        collate_fn=CachedSignDataset.collate_fn,
        num_workers=num_workers,
        pin_memory=(device.type == "cuda"),
        persistent_workers=(num_workers > 0),
        prefetch_factor=(4 if num_workers > 0 else None),
    )


def build_balanced_train_loader(
    datasets: list[Dataset],
    dataset_names: list[str],
    dataset_sizes: list[int],
    batch_size: int,
    device: torch.device,
    num_workers: int,
    mal_sample_factor: float = 1.0,
):
    if len(datasets) == 1:
        return build_loader(datasets[0], batch_size, True, device, num_workers)

    concat_ds = ConcatDataset(datasets)
    weights = []
    for name, size in zip(dataset_names, dataset_sizes):
        domain_weight = 1.0 / max(size, 1)
        if name == "mal":
            domain_weight *= mal_sample_factor
        weights.extend([domain_weight] * size)
    sampler = WeightedRandomSampler(
        weights=torch.tensor(weights, dtype=torch.double),
        num_samples=sum(dataset_sizes),
        replacement=True,
    )
    return DataLoader(
        concat_ds,
        batch_size=batch_size,
        sampler=sampler,
        collate_fn=CachedSignDataset.collate_fn,
        num_workers=num_workers,
        pin_memory=(device.type == "cuda"),
    )


def weighted_wer(stats: list[tuple[int, float]]) -> float:
    total = sum(size for size, _ in stats)
    if total <= 0:
        return float("inf")
    return sum(size * score for size, score in stats) / total


def weighted_mean(stats: list[tuple[int, float]]) -> float:
    total = sum(size for size, _ in stats)
    if total <= 0:
        return float("inf")
    return sum(size * score for size, score in stats) / total


def build_monitor_score(
    domain_metrics: dict[str, tuple[float, float]],
    val_counts: dict[str, int],
    monitor_domain: str,
) -> tuple[float, float]:
    if monitor_domain in domain_metrics:
        return domain_metrics[monitor_domain]
    mix_loss = weighted_mean([(val_counts[name], metric[0]) for name, metric in domain_metrics.items()])
    mix_wer = weighted_wer([(val_counts[name], metric[1]) for name, metric in domain_metrics.items()])
    return mix_loss, mix_wer


def _compute_losses(
    model,
    criterion_ctc,
    criterion_token,
    batch,
    vocab,
    device,
    decode_mode: str = "greedy",
    token_aux_weight: float = TOKEN_AUX_LOSS_WEIGHT,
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
        token_pred = segment_logits.argmax(dim=-1)
        token_acc = (token_pred == segment_targets).float().mean().item()

    total_loss = ctc_loss + token_aux_weight * token_loss

    preds = ctc_beam_decode(log_probs, vocab) if decode_mode == "beam" else ctc_greedy_decode(log_probs, vocab)
    tgt_strs = []
    offset = 0
    for ll in label_lens.tolist():
        tgt = " ".join(vocab.tokens[j] for j in labels[offset : offset + ll].tolist())
        tgt_strs.append(tgt)
        offset += ll

    blank_ratio = (log_probs.argmax(dim=-1) == 0).float().mean().item()
    return total_loss, ctc_loss, token_loss, token_acc, preds, tgt_strs, blank_ratio


def run_epoch_train(model, loader, criterion_ctc, criterion_token, optimizer, scaler, device, vocab, token_aux_weight: float):
    model.train()
    total_loss = total_ctc = total_token = total_acc = 0.0
    n = len(loader)
    t0 = time.time()

    for i, batch in enumerate(loader):
        optimizer.zero_grad()
        with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=(device.type == "cuda")):
            total, ctc, token, token_acc, _, _, _ = _compute_losses(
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
    return total_loss / n


def run_epoch_val(model, loader, criterion_ctc, criterion_token, vocab, device, token_aux_weight: float):
    model.eval()
    total_loss = total_ctc = total_token = total_acc = total_blank = 0.0
    pred_strs, tgt_strs = [], []
    n = len(loader)

    with torch.no_grad():
        for i, batch in enumerate(loader):
            with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=(device.type == "cuda")):
                total, ctc, token, token_acc, preds, targets, blank_ratio = _compute_losses(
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
            total_blank += blank_ratio
            pred_strs.extend(preds)
            tgt_strs.extend(targets)
            print(
                f"  [Val]   {i+1:3d}/{n} loss={total_loss/(i+1):.4f} "
                f"ctc={total_ctc/(i+1):.4f} tok={total_token/(i+1):.4f} "
                f"tok_acc={total_acc/(i+1):.3f} blank={total_blank/(i+1):.3f}",
                end="\r",
                flush=True,
            )

    print()
    avg_blank = total_blank / max(n, 1)
    if avg_blank > 0.95:
        print(f"  [WARN] blank ratio={avg_blank:.3f} — CTC collapse 의심!")
    return total_loss / n, wer(pred_strs, tgt_strs)


def train(args):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device}")
    checkpoint_dir = resolve_checkpoint_dir(args.name)
    print(f"[checkpoints] {checkpoint_dir}")

    if not CACHE_DIR.exists() or not any(CACHE_DIR.glob("*.npy")):
        print("[train] cache not found. Run `python -m sign_to_speech.precache` first.")
        return

    vocab = get_or_build_vocab(force=args.rebuild_vocab, skip_csv=args.mal_only_vocab)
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
            limit_files=args.limit_mal,
        )
        mal_val = MalmoongchiSignDataset(
            vocab,
            split="val",
            max_frames=args.max_frames,
            augment=False,
            limit_files=args.limit_mal,
        )
        if len(mal_train) > 0:
            train_parts.append(mal_train)
            train_names.append("mal")
            train_counts["mal"] = len(mal_train)
            print(f"[train] 말뭉치 train {len(mal_train)}개 추가")
        if len(mal_val) > 0:
            val_sets["mal"] = mal_val
            val_counts["mal"] = len(mal_val)
            print(f"[val]   말뭉치 val   {len(mal_val)}개 추가")

    if not train_parts:
        raise SystemExit("No training dataset selected.")
    if not val_sets:
        raise SystemExit("No validation dataset selected.")

    train_ds = train_parts[0] if len(train_parts) == 1 else ConcatDataset(train_parts)
    train_loader = build_balanced_train_loader(
        train_parts,
        train_names,
        [len(ds) for ds in train_parts],
        args.batch_size,
        device,
        args.num_workers,
        args.mal_sample_factor,
    )
    val_loaders = {
        name: build_loader(ds, args.batch_size, False, device, args.num_workers)
        for name, ds in val_sets.items()
    }

    print(
        f"[train] total={len(train_ds)} (AIHub={train_counts['aihub']}, Mal={train_counts['mal']})"
    )
    print(
        f"[val]   total={val_counts['aihub'] + val_counts['mal']} "
        f"(AIHub={val_counts['aihub']}, Mal={val_counts['mal']})"
    )
    if len(train_parts) > 1:
        print(f"[train] sampler=balanced, mal_sample_factor={args.mal_sample_factor:.2f}")
    print(f"[monitor] domain={args.monitor_domain}")

    model = build_sign_model(vocab_size=len(vocab)).to(device)

    if args.finetune_from:
        ft_path = Path(args.finetune_from)
        print(f"[finetune] {ft_path.name} 에서 가중치 로드")
        ft_ckpt = torch.load(ft_path, map_location="cpu", weights_only=False)
        ft_vocab_tokens = ft_ckpt.get("vocab", [])
        ft_state = ft_ckpt["model"]
        model.load_state_dict(ft_state, strict=False)
        if len(ft_vocab_tokens) != len(vocab.tokens):
            ft_stoi = {t: i for i, t in enumerate(ft_vocab_tokens)}
            with torch.no_grad():
                for head_name in ("ctc_head", "token_head"):
                    ft_w = ft_state.get(f"{head_name}.weight")
                    ft_b = ft_state.get(f"{head_name}.bias")
                    if ft_w is None:
                        continue
                    head = getattr(model, head_name, None)
                    if head is None:
                        continue
                    for new_idx, tok in enumerate(vocab.tokens):
                        old_idx = ft_stoi.get(tok)
                        if old_idx is not None and old_idx < ft_w.shape[0]:
                            head.weight.data[new_idx] = ft_w[old_idx]
                            if ft_b is not None:
                                head.bias.data[new_idx] = ft_b[old_idx]
            shared = sum(1 for tok in vocab.tokens if tok in ft_stoi)
            print(f"  vocab: {len(ft_vocab_tokens)} → {len(vocab.tokens)}, 공유 토큰={shared}")
        else:
            print(f"  vocab: {len(ft_vocab_tokens)}개 (완전 일치)")

    criterion_ctc = nn.CTCLoss(blank=0, zero_infinity=True)
    criterion_token = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-2)
    _plateau = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer,
        mode="min",
        patience=4,
        factor=0.5,
    )
    if args.warmup_epochs > 0:
        scheduler = WarmupScheduler(optimizer, args.warmup_epochs, args.lr, _plateau)
        print(f"[scheduler] warmup={args.warmup_epochs}epoch → ReduceLROnPlateau")
    else:
        scheduler = _plateau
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
            try:
                scheduler.load_state_dict(ckpt["scheduler"])
            except Exception:
                print("  [resume] scheduler state 불일치, scheduler 초기화")
            start_epoch = ckpt["epoch"] + 1
            best_val_loss = ckpt.get("best_val_loss", float("inf"))
            best_val_wer = ckpt.get("best_val_wer", ckpt.get("val_wer", float("inf")))
            print(
                f"  resume from epoch {ckpt['epoch']} "
                f"best_loss={best_val_loss:.4f} best_wer={best_val_wer:.4f}"
            )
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
        aihub_val_loss, aihub_val_wer = domain_metrics.get("aihub", (float("nan"), float("nan")))
        mal_val_loss, mal_val_wer = domain_metrics.get("mal", (float("nan"), float("nan")))
        mix_val_loss = weighted_mean([(val_counts[name], metric[0]) for name, metric in domain_metrics.items()])
        mix_val_wer = weighted_wer([(val_counts[name], metric[1]) for name, metric in domain_metrics.items()])

        monitor_score = monitor_val_loss if args.monitor_metric == "loss" else monitor_val_wer
        scheduler.step(monitor_score)
        lr_now = optimizer.param_groups[0]["lr"]
        elapsed = time.time() - t_epoch
        print(
            f"  train_loss={train_loss:.4f}  "
            f"aihub_loss={aihub_val_loss:.4f} aihub_WER={aihub_val_wer:.3f}  "
            f"mal_loss={mal_val_loss:.4f} mal_WER={mal_val_wer:.3f}  "
            f"mix_loss={mix_val_loss:.4f} mix_WER={mix_val_wer:.3f}  "
            f"monitor={args.monitor_domain}({args.monitor_metric}):{monitor_score:.4f}  "
            f"lr={lr_now:.2e}  {elapsed:.0f}s"
        )

        improved = monitor_score < best_val_loss
        if improved:
            best_val_loss = monitor_score
            best_val_wer = monitor_val_wer
            early_stop_count = 0
            save_checkpoint(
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
            )
            print(f"  [BEST] updated best checkpoint: {args.monitor_domain}_{args.monitor_metric}={monitor_score:.4f}")
        else:
            early_stop_count += 1
            print(f"  [EARLY] no {args.monitor_domain} {args.monitor_metric} improvement ({early_stop_count}/{args.patience})")

        if epoch % 5 == 0:
            ckpt_name = checkpoint_dir / f"epoch_{epoch:03d}.pt"
            save_checkpoint(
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
            )
            print(f"  [CKPT] saved {ckpt_name.name}")

        if early_stop_count >= args.patience:
            print(f"  [EARLY STOP] patience reached at epoch {epoch}")
            break

    print("\nTraining complete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", type=str, default=None,
                        help="Experiment run name. Saves checkpoints under checkpoints/<name>/")
    parser.add_argument("--epochs", type=int, default=EPOCHS)
    parser.add_argument("--batch_size", type=int, default=BATCH_SIZE)
    parser.add_argument("--lr", type=float, default=LR)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--rebuild_vocab", action="store_true")
    parser.add_argument("--mal-only-vocab", action="store_true", dest="mal_only_vocab",
                        help="vocab을 말뭉치 글로스만으로 빌드 (AIHUB CSV 제외). --no-aihub와 함께 사용.")
    parser.add_argument("--patience", type=int, default=8)
    parser.add_argument("--no-malmoongchi", action="store_true", dest="no_malmoongchi")
    parser.add_argument("--no-aihub", action="store_true", dest="no_aihub")
    parser.add_argument("--max_frames", type=int, default=256)
    parser.add_argument("--num_workers", type=int, default=0)
    parser.add_argument("--augment", action="store_true", default=True,
                        help="Enable keypoint augmentation during training (default: on)")
    parser.add_argument("--no_augment", action="store_false", dest="augment",
                        help="Disable augmentation")
    parser.add_argument("--token_aux_weight", type=float, default=TOKEN_AUX_LOSS_WEIGHT)
    parser.add_argument("--mal-sample-factor", type=float, default=1.5, dest="mal_sample_factor")
    parser.add_argument("--monitor-domain", choices=["aihub", "mal", "mix"], default="aihub")
    parser.add_argument("--limit_mal", type=int, default=None,
                        help="말뭉치 샘플 수 제한 (기본: 전체)")
    parser.add_argument("--monitor-metric", choices=["wer", "loss"], default="loss",
                        dest="monitor_metric",
                        help="early stop / best checkpoint 기준 (default: loss)")
    parser.add_argument("--warmup_epochs", type=int, default=5,
                        help="LR warmup 에폭 수. 0이면 warmup 없음")
    parser.add_argument("--finetune_from", type=str, default=None,
                        help="가중치만 로드할 체크포인트 경로 (optimizer/scheduler는 초기화)")
    args = parser.parse_args()
    train(args)
