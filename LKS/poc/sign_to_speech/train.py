"""
Sign-to-Speech (keypoint → gloss) CTC 학습

사전 조건:
    python -m sign_to_speech.precache   # 최초 1회 keypoint 캐싱

실행:
    python -m sign_to_speech.train
    python -m sign_to_speech.train --epochs 50 --batch_size 128
    python -m sign_to_speech.train --epochs 50 --batch_size 128 --resume
"""
import argparse
import csv
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    TRAIN_CSV, VAL_CSV,
    CHECKPOINTS_DIR, CACHE_DIR,
    EPOCHS, BATCH_SIZE, LR, GRAD_CLIP, KEYPOINT_DIM,
)
from sign_to_speech.dataset import get_or_build_vocab
from sign_to_speech.model import SignLSTM


# ── Dataset ───────────────────────────────────────────────────────────────────

class CachedSignDataset(Dataset):
    """
    cache/*.npy 만 읽는 Dataset. zip 미사용.
    precache.py 실행 후 사용.
    """

    def __init__(self, split: str, vocab, max_frames: int = 512):
        assert split in ("train", "val")
        csv_path = TRAIN_CSV if split == "train" else VAL_CSV

        self.vocab      = vocab
        self.max_frames = max_frames
        self.samples    = self._load(csv_path)
        print(f"[{split}] {len(self.samples)}개 샘플 로드 (vocab={len(vocab)})")

    def _load(self, csv_path: Path):
        samples = []
        missing = []
        with open(csv_path, encoding="euc-kr") as f:
            reader = csv.reader(f)
            next(reader)
            for row in reader:
                if len(row) < 3 or not row[2].strip():
                    continue
                name      = row[1].replace(".mp4", "")
                npy_path  = CACHE_DIR / f"{name}.npy"
                if not npy_path.exists():
                    missing.append(name)
                    continue
                label_ids = self.vocab.encode(row[2].strip().split())
                samples.append((npy_path, label_ids))

        if missing:
            print(f"  [WARN] 캐시 없는 샘플 {len(missing)}개 스킵 "
                  f"(먼저 실행: python -m sign_to_speech.precache)")
        return samples

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, idx):
        npy_path, label_ids = self.samples[idx]
        seq = np.load(npy_path)                       # (T, 134)
        if len(seq) > self.max_frames:
            seq = seq[:self.max_frames]
        return torch.from_numpy(seq), torch.tensor(label_ids, dtype=torch.long)

    @staticmethod
    def collate_fn(batch):
        kps, labels = zip(*batch)
        T_list = [k.shape[0] for k in kps]
        max_T  = max(T_list)
        B, D   = len(kps), kps[0].shape[1]

        kp_pad = torch.zeros(B, max_T, D)
        for i, (k, t) in enumerate(zip(kps, T_list)):
            kp_pad[i, :t] = k

        label_cat = torch.cat(labels)
        L_list    = [len(l) for l in labels]

        return (
            kp_pad,
            torch.tensor(T_list,  dtype=torch.long),
            label_cat,
            torch.tensor(L_list,  dtype=torch.long),
        )


# ── Metrics ───────────────────────────────────────────────────────────────────

def ctc_greedy_decode(log_probs: torch.Tensor, vocab) -> list[str]:
    """log_probs: (T, B, C) → list of gloss strings"""
    preds = log_probs.argmax(dim=-1).permute(1, 0)  # (B, T)
    results = []
    for seq in preds:
        tokens, prev = [], None
        for i in seq.tolist():
            if i != prev and i != 0:
                tokens.append(vocab.tokens[i])
            prev = i
        results.append(" ".join(tokens))
    return results


def wer(pred_seqs: list[str], tgt_seqs: list[str]) -> float:
    total_err = total_words = 0
    for pred, tgt in zip(pred_seqs, tgt_seqs):
        p, t = pred.split(), tgt.split()
        dp = list(range(len(t) + 1))
        for pi in p:
            new = [dp[0] + 1]
            for j, tj in enumerate(t):
                new.append(min(dp[j] + (pi != tj), dp[j+1] + 1, new[-1] + 1))
            dp = new
        total_err   += dp[-1]
        total_words += len(t)
    return total_err / max(total_words, 1)


# ── Checkpoint ────────────────────────────────────────────────────────────────

def save_checkpoint(path: Path, epoch, model, optimizer, scheduler,
                    val_loss, val_wer, best_val_loss, vocab):
    torch.save({
        "epoch":         epoch,
        "model":         model.state_dict(),
        "optimizer":     optimizer.state_dict(),
        "scheduler":     scheduler.state_dict(),
        "val_loss":      val_loss,
        "val_wer":       val_wer,
        "best_val_loss": best_val_loss,
        "vocab":         vocab.tokens,
    }, path)


def find_last_checkpoint() -> Path | None:
    ckpts = sorted(
        CHECKPOINTS_DIR.glob("epoch_*.pt"),
        key=lambda p: int(p.stem.split("_")[1]),
    )
    return ckpts[-1] if ckpts else None


# ── Training ──────────────────────────────────────────────────────────────────

def run_epoch_train(model, loader, criterion, optimizer, device, epoch, total_epochs):
    model.train()
    total_loss = 0.0
    t0 = time.time()
    n  = len(loader)

    for i, (kp, kp_lens, labels, label_lens) in enumerate(loader):
        kp         = kp.to(device)
        kp_lens    = kp_lens.to(device)
        labels     = labels.to(device)
        label_lens = label_lens.to(device)

        log_probs, _ = model(kp)
        loss = criterion(log_probs, labels, kp_lens, label_lens)

        optimizer.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), args_grad_clip)
        optimizer.step()

        total_loss += loss.item()
        avg = total_loss / (i + 1)
        elapsed = time.time() - t0
        print(
            f"  [Train] {i+1:3d}/{n}  loss={avg:.4f}  {elapsed:.0f}s",
            end="\r", flush=True,
        )

    print()
    return total_loss / n


def run_epoch_val(model, loader, criterion, vocab, device):
    model.eval()
    total_loss = 0.0
    pred_strs, tgt_strs = [], []
    n = len(loader)

    with torch.no_grad():
        for i, (kp, kp_lens, labels, label_lens) in enumerate(loader):
            kp         = kp.to(device)
            kp_lens    = kp_lens.to(device)
            labels     = labels.to(device)
            label_lens = label_lens.to(device)

            log_probs, _ = model(kp)
            loss = criterion(log_probs, labels, kp_lens, label_lens)
            total_loss += loss.item()

            preds = ctc_greedy_decode(log_probs, vocab)
            pred_strs.extend(preds)

            offset = 0
            for ll in label_lens.tolist():
                tgt = " ".join(vocab.tokens[j] for j in labels[offset:offset+ll].tolist())
                tgt_strs.append(tgt)
                offset += ll

            print(f"  [Val]   {i+1:3d}/{n}", end="\r", flush=True)

    print()
    return total_loss / n, wer(pred_strs, tgt_strs)


# ── Main ──────────────────────────────────────────────────────────────────────

args_grad_clip = GRAD_CLIP  # 전역으로 노출 (run_epoch_train 내부에서 참조)


def train(args):
    global args_grad_clip
    args_grad_clip = args.grad_clip

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device}")

    # ── 캐시 확인 ──────────────────────────────────────────────────────────
    if not CACHE_DIR.exists() or not any(CACHE_DIR.glob("*.npy")):
        print("[train] 캐시 없음 → 먼저 실행하세요:")
        print("  python -m sign_to_speech.precache")
        return

    # ── 데이터 ─────────────────────────────────────────────────────────────
    vocab    = get_or_build_vocab(force=args.rebuild_vocab)
    train_ds = CachedSignDataset("train", vocab)
    val_ds   = CachedSignDataset("val",   vocab)

    train_loader = DataLoader(
        train_ds, batch_size=args.batch_size, shuffle=True,
        collate_fn=CachedSignDataset.collate_fn,
        num_workers=0, pin_memory=(device.type == "cuda"),
    )
    val_loader = DataLoader(
        val_ds, batch_size=args.batch_size, shuffle=False,
        collate_fn=CachedSignDataset.collate_fn,
        num_workers=0, pin_memory=(device.type == "cuda"),
    )

    # ── 모델 ───────────────────────────────────────────────────────────────
    model     = SignLSTM(vocab_size=len(vocab)).to(device)
    criterion = nn.CTCLoss(blank=0, zero_infinity=True)
    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, patience=5, factor=0.5,
    )

    CHECKPOINTS_DIR.mkdir(parents=True, exist_ok=True)
    best_val_loss = float("inf")
    start_epoch   = 1

    # ── Resume ─────────────────────────────────────────────────────────────
    if args.resume:
        ckpt_path = find_last_checkpoint()
        if ckpt_path:
            print(f"[resume] {ckpt_path.name} 로드")
            ckpt = torch.load(ckpt_path, map_location=device)
            model.load_state_dict(ckpt["model"])
            optimizer.load_state_dict(ckpt["optimizer"])
            scheduler.load_state_dict(ckpt["scheduler"])
            start_epoch   = ckpt["epoch"] + 1
            best_val_loss = ckpt.get("best_val_loss", float("inf"))
            print(f"  epoch {ckpt['epoch']} 이후부터 시작  best={best_val_loss:.4f}")
        else:
            print("[resume] 체크포인트 없음 → 처음부터 학습")

    # ── 학습 루프 ───────────────────────────────────────────────────────────
    for epoch in range(start_epoch, args.epochs + 1):
        t_epoch = time.time()
        print(f"\n{'='*60}")
        print(f"Epoch {epoch:03d}/{args.epochs}")
        print(f"{'='*60}")

        train_loss = run_epoch_train(
            model, train_loader, criterion, optimizer, device, epoch, args.epochs
        )
        val_loss, val_wer = run_epoch_val(
            model, val_loader, criterion, vocab, device
        )

        scheduler.step(val_loss)
        lr_now = optimizer.param_groups[0]["lr"]
        elapsed = time.time() - t_epoch

        print(
            f"  train_loss={train_loss:.4f}  val_loss={val_loss:.4f}  "
            f"WER={val_wer:.3f}  lr={lr_now:.2e}  {elapsed:.0f}s"
        )

        # ── 체크포인트 ────────────────────────────────────────────────────
        is_best = val_loss < best_val_loss
        if is_best:
            best_val_loss = val_loss
            save_checkpoint(
                CHECKPOINTS_DIR / "best.pt",
                epoch, model, optimizer, scheduler,
                val_loss, val_wer, best_val_loss, vocab,
            )
            print(f"  [BEST] Best 저장  val_loss={val_loss:.4f}")

        if epoch % 5 == 0:
            ckpt_name = CHECKPOINTS_DIR / f"epoch_{epoch:03d}.pt"
            save_checkpoint(
                ckpt_name,
                epoch, model, optimizer, scheduler,
                val_loss, val_wer, best_val_loss, vocab,
            )
            print(f"  [BEST] {ckpt_name.name} 저장")

    print("\n학습 완료")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs",     type=int,   default=EPOCHS)
    parser.add_argument("--batch_size", type=int,   default=BATCH_SIZE)
    parser.add_argument("--lr",         type=float, default=LR)
    parser.add_argument("--grad_clip",  type=float, default=GRAD_CLIP)
    parser.add_argument("--resume",        action="store_true",
                        help="마지막 체크포인트에서 이어서 학습")
    parser.add_argument("--rebuild_vocab", action="store_true",
                        help="vocab.json 강제 재빌드 (전체 CSV 기준)")
    args = parser.parse_args()
    train(args)
