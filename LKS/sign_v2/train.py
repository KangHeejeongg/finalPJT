"""
sign_v2 학습 스크립트.

실행:
    cd LKS
    python -m sign_v2.train --top-k 500 --name v2-bilstm-top500
"""
import argparse
import json
import sys
import time
from pathlib import Path

import torch
import torch.nn as nn
from torch.utils.data import DataLoader

from sign_v2.config import (
    CKPT_DIR, VOCAB_PATH,
    BATCH_SIZE, LR, EPOCHS, GRAD_CLIP, WARMUP_EPOCHS, PATIENCE, MAX_FRAMES,
)
from sign_v2.data import SignDataset, get_vocab
from sign_v2.model import build_model, ctc_greedy_decode, wer


# ── 로깅 ──────────────────────────────────────────────────────────────────────

class _Tee:
    def __init__(self, *streams):
        self._streams = streams
    def write(self, data):
        for s in self._streams:
            s.write(data)
            s.flush()
    def flush(self):
        for s in self._streams:
            s.flush()
    def fileno(self):
        return self._streams[0].fileno()


def setup_logging(ckpt_dir: Path, args) -> None:
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    log_file = open(ckpt_dir / "train.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = _Tee(sys.__stdout__, log_file)
    config = vars(args).copy()
    config["started_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(ckpt_dir / "train_config.json", "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2, default=str)
    print(f"[log]    {ckpt_dir}/train.log")
    print(f"[config] {ckpt_dir}/train_config.json")


# ── LR 스케줄러 ───────────────────────────────────────────────────────────────

class WarmupReduceLR:
    def __init__(self, optimizer, warmup_epochs: int, peak_lr: float, patience: int):
        self.opt           = optimizer
        self.warmup_epochs = warmup_epochs
        self.peak_lr       = peak_lr
        self.plateau       = torch.optim.lr_scheduler.ReduceLROnPlateau(
            optimizer, mode="min", patience=patience, factor=0.5
        )
        self._epoch = 0
        self._set_lr(peak_lr / max(warmup_epochs, 1))

    def step(self, metric: float):
        self._epoch += 1
        if self._epoch <= self.warmup_epochs:
            self._set_lr(self.peak_lr * self._epoch / self.warmup_epochs)
        else:
            self.plateau.step(metric)

    def _set_lr(self, lr: float):
        for pg in self.opt.param_groups:
            pg["lr"] = lr

    def current_lr(self) -> float:
        return self.opt.param_groups[0]["lr"]


# ── 학습/검증 루프 ─────────────────────────────────────────────────────────────

def run_train(model, loader, criterion, optimizer, scaler, device):
    model.train()
    total_loss = 0.0
    t0 = time.time()
    n  = len(loader)

    for i, (kp, kp_lens, labels, label_lens) in enumerate(loader, 1):
        kp        = kp.to(device)
        kp_lens   = kp_lens.to(device)
        labels    = labels.to(device)
        label_lens = label_lens.to(device)

        optimizer.zero_grad()
        with torch.autocast(device_type=device.type, dtype=torch.float16,
                            enabled=(device.type == "cuda")):
            log_probs = model(kp, kp_lens)          # (T, B, V)
            loss = criterion(log_probs, labels, kp_lens, label_lens)

        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        nn.utils.clip_grad_norm_(model.parameters(), GRAD_CLIP)
        scaler.step(optimizer)
        scaler.update()

        if torch.isfinite(loss):
            total_loss += loss.item()
        print(f"  [Train] {i:3d}/{n} loss={total_loss/i:.4f} {time.time()-t0:.0f}s",
              end="\r", flush=True)
    print()
    return total_loss / n


def run_val(model, loader, criterion, vocab, device):
    model.eval()
    total_loss = 0.0
    pred_strs, tgt_strs = [], []
    n = len(loader)

    with torch.no_grad():
        for i, (kp, kp_lens, labels, label_lens) in enumerate(loader, 1):
            kp        = kp.to(device)
            kp_lens   = kp_lens.to(device)
            labels    = labels.to(device)
            label_lens = label_lens.to(device)

            with torch.autocast(device_type=device.type, dtype=torch.float16,
                                enabled=(device.type == "cuda")):
                log_probs = model(kp, kp_lens)
                loss = criterion(log_probs, labels, kp_lens, label_lens)

            if torch.isfinite(loss):
                total_loss += loss.item()
            pred_strs.extend(ctc_greedy_decode(log_probs, vocab))

            offset = 0
            for ll in label_lens.tolist():
                tgt = " ".join(vocab.tokens[j]
                               for j in labels[offset:offset+ll].tolist() if j > 1)
                tgt_strs.append(tgt)
                offset += ll

            print(f"  [Val]   {i:3d}/{n} loss={total_loss/i:.4f}",
                  end="\r", flush=True)
    print()
    return total_loss / n, wer(pred_strs, tgt_strs)


# ── 체크포인트 ────────────────────────────────────────────────────────────────

def save_ckpt(path: Path, epoch, model, optimizer, scheduler, val_loss, val_wer, vocab):
    torch.save({
        "epoch":     epoch,
        "model":     model.state_dict(),
        "optimizer": optimizer.state_dict(),
        "scheduler": {"epoch": scheduler._epoch,
                      "plateau": scheduler.plateau.state_dict()},
        "val_loss":  val_loss,
        "val_wer":   val_wer,
        "vocab":     vocab.tokens,
    }, path)


# ── main ──────────────────────────────────────────────────────────────────────

def train(args):
    device  = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    ckpt_dir = CKPT_DIR / args.name
    setup_logging(ckpt_dir, args)
    print(f"Device: {device}")

    # vocab
    vocab = get_vocab(top_k=args.top_k, force=args.rebuild_vocab,
                      use_aihub=not args.no_aihub)

    # dataset
    train_ds = SignDataset(vocab, split="train", top_k=args.top_k,
                           max_frames=args.max_frames, use_aihub=not args.no_aihub,
                           user_only=args.user_only)
    val_ds   = SignDataset(vocab, split="val",   top_k=args.top_k,
                           max_frames=args.max_frames, use_aihub=not args.no_aihub,
                           user_only=args.user_only)
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True,
                              collate_fn=SignDataset.collate_fn, num_workers=0)
    val_loader   = DataLoader(val_ds,   batch_size=args.batch_size, shuffle=False,
                              collate_fn=SignDataset.collate_fn, num_workers=0)
    print(f"[data] train={len(train_ds)}  val={len(val_ds)}")

    # model
    model     = build_model(vocab_size=len(vocab), arch=args.arch).to(device)
    n_params  = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"[model] {args.arch}  params={n_params:,}")

    # finetune: 가중치만 로드, optimizer는 새로 시작
    if args.finetune_from:
        ft_path = Path(args.finetune_from)
        if not ft_path.exists():
            ft_path = CKPT_DIR / args.finetune_from / "best.pt"
        print(f"[finetune] {ft_path} 에서 가중치 로드")
        ft_ckpt = torch.load(ft_path, map_location=device, weights_only=False)
        model.load_state_dict(ft_ckpt["model"], strict=False)
        print(f"  pretrain: epoch={ft_ckpt['epoch']}  "
              f"val_loss={ft_ckpt['val_loss']:.4f}  val_WER={ft_ckpt['val_wer']:.3f}")

    criterion = nn.CTCLoss(blank=0, zero_infinity=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-2)
    scheduler = WarmupReduceLR(optimizer, args.warmup_epochs, args.lr, patience=4)
    scaler    = torch.amp.GradScaler("cuda", enabled=(device.type == "cuda"))

    best_loss   = float("inf")
    best_wer_v  = float("inf")
    no_improve  = 0
    start_epoch = 1

    if args.resume:
        # 가장 최근 epoch_*.pt 또는 best.pt 로드
        ckpts = sorted(ckpt_dir.glob("epoch_*.pt"),
                       key=lambda p: int(p.stem.split("_")[1]))
        ckpt_path = ckpts[-1] if ckpts else (ckpt_dir / "best.pt")
        if ckpt_path.exists():
            print(f"[resume] {ckpt_path.name} 로드")
            ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
            model.load_state_dict(ckpt["model"])
            optimizer.load_state_dict(ckpt["optimizer"])
            start_epoch = ckpt["epoch"] + 1
            best_loss   = ckpt.get("val_loss", float("inf"))
            best_wer_v  = ckpt.get("val_wer",  float("inf"))
            print(f"  epoch={ckpt['epoch']}  best_loss={best_loss:.4f}  best_WER={best_wer_v:.3f}")
        else:
            print("[resume] 체크포인트 없음 — 처음부터 시작")

    for epoch in range(start_epoch, args.epochs + 1):
        print(f"\n{'='*55}")
        print(f"Epoch {epoch:03d}/{args.epochs}")
        print(f"{'='*55}")

        train_loss          = run_train(model, train_loader, criterion, optimizer, scaler, device)
        val_loss, val_wer_v = run_val(model, val_loader, criterion, vocab, device)
        scheduler.step(val_loss)

        print(f"  train={train_loss:.4f}  val_loss={val_loss:.4f}  "
              f"val_WER={val_wer_v:.3f}  lr={scheduler.current_lr():.2e}")

        if val_loss < best_loss:
            best_loss  = val_loss
            best_wer_v = val_wer_v
            no_improve = 0
            save_ckpt(ckpt_dir / "best.pt", epoch, model, optimizer, scheduler,
                      val_loss, val_wer_v, vocab)
            print(f"  [BEST] val_loss={best_loss:.4f}  val_WER={best_wer_v:.3f}")
        else:
            no_improve += 1
            print(f"  [EARLY] {no_improve}/{args.patience}")

        if epoch % 5 == 0:
            save_ckpt(ckpt_dir / f"epoch_{epoch:03d}.pt", epoch, model, optimizer,
                      scheduler, val_loss, val_wer_v, vocab)

        if no_improve >= args.patience:
            print(f"  [STOP] patience {args.patience} 도달, 학습 종료")
            break

    print(f"\n완료. best_loss={best_loss:.4f}  best_WER={best_wer_v:.3f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--name",          type=str,   default="run")
    parser.add_argument("--arch",          type=str,   default="conformer",
                        choices=["conformer", "bilstm"])
    parser.add_argument("--top-k",         type=int,   default=None, dest="top_k",
                        help="상위 N개 글로스만 학습 (기본: None=전체)")
    parser.add_argument("--epochs",        type=int,   default=EPOCHS)
    parser.add_argument("--batch-size",    type=int,   default=BATCH_SIZE, dest="batch_size")
    parser.add_argument("--lr",            type=float, default=LR)
    parser.add_argument("--warmup-epochs", type=int,   default=WARMUP_EPOCHS, dest="warmup_epochs")
    parser.add_argument("--patience",      type=int,   default=PATIENCE)
    parser.add_argument("--max-frames",    type=int,   default=MAX_FRAMES, dest="max_frames")
    parser.add_argument("--rebuild-vocab", action="store_true", dest="rebuild_vocab")
    parser.add_argument("--no-aihub",     action="store_true",  dest="no_aihub",
                        help="AIHUB 데이터 제외하고 말뭉치만 학습")
    parser.add_argument("--user-only",    action="store_true",  dest="user_only",
                        help="사용자 데이터(user_*.npy)만 학습 (fine-tuning용)")
    parser.add_argument("--resume",        action="store_true",
                        help="마지막 체크포인트에서 이어서 학습")
    parser.add_argument("--finetune-from", type=str, default=None, dest="finetune_from",
                        help="가중치만 로드할 체크포인트 경로 또는 run 이름 (예: v2-conformer-aihub-top2000)")
    args = parser.parse_args()
    train(args)
