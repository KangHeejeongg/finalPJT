"""
수어 단어 인식 모델 학습 스크립트.

50 → 100 → 200 단어 단계적 확장 전략:
  Stage 1: 50단어 LSTM (빠른 검증)
  Stage 2: 100단어 LSTM/Transformer 비교
  Stage 3: 200단어 최종 모델

사용법:
    python -m pipeline_b.recognition.train_word \
        --splits data/splits_50.json \
        --model lstm \
        --epochs 50 \
        --output models/word_recognition/lstm_50words.pt
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader

from shared.keypoint_schema import parse_aihub_json
from pipeline_b.recognition.feature_extractor import FeatureConfig, extract_features
from shared.device import get_device_config
from shared.timing import step_banner


# ──────────────────────────────────────────────
# Dataset
# ──────────────────────────────────────────────

class SignWordDataset(Dataset):
    """
    AI Hub 수어 단어 키포인트 데이터셋.

    Parameters
    ----------
    clip_ids : list[str]
        사용할 클립 ID 목록.
    gloss_to_id : dict[str, int]
        글로스 → 정수 레이블 매핑.
    kp_dir : Path
        AI Hub 키포인트 JSON 디렉토리.
    config : FeatureConfig
    """

    def __init__(
        self,
        clip_ids: list[str],
        gloss_to_id: dict[str, int],
        kp_dir: Path,
        config: FeatureConfig,
    ) -> None:
        self.config     = config
        self.gloss_to_id = gloss_to_id
        self.samples: list[tuple[Path, int]] = []

        # clip_id → Path + 레이블 매핑
        for clip_id in clip_ids:
            path = kp_dir / f"{clip_id}.json"
            if not path.exists():
                # 하위 디렉토리 탐색
                matches = list(kp_dir.rglob(f"{clip_id}.json"))
                path = matches[0] if matches else None

            if path is None:
                continue

            try:
                seq = parse_aihub_json(path, clip_id=clip_id)
                label = gloss_to_id.get(seq.gloss)
                if label is not None:
                    self.samples.append((path, label))
            except Exception as e:
                print(f"  [dataset] 로드 실패 {clip_id}: {e}")

        print(f"  [dataset] {len(self.samples)}개 샘플 로드 완료")

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int):
        path, label = self.samples[idx]
        seq = parse_aihub_json(path)
        features = extract_features(seq, self.config)
        return torch.from_numpy(features), torch.tensor(label, dtype=torch.long)


def collate_fn(batch):
    """가변 길이 시퀀스를 패딩하여 배치로 묶는다."""
    features, labels = zip(*batch)
    lengths = torch.tensor([f.shape[0] for f in features], dtype=torch.int64)
    T_max = int(lengths.max().item())
    D = features[0].shape[1]

    padded = torch.zeros(len(features), T_max, D)
    for i, feat in enumerate(features):
        padded[i, :feat.shape[0], :] = feat

    return padded, lengths, torch.stack(labels)


# ──────────────────────────────────────────────
# 학습 루프
# ──────────────────────────────────────────────

def train(args) -> None:
    step_banner(0, f"수어 단어 인식 학습 — {args.model} 모델")

    # 분할 파일 로드
    with open(args.splits, encoding="utf-8") as f:
        splits = json.load(f)

    gloss_to_id: dict[str, int] = splits["gloss_to_id"]
    num_classes = len(gloss_to_id)
    kp_dir = Path(args.kp_dir)

    print(f"  클래스 수: {num_classes}, 학습 샘플: {len(splits['train'])}")

    # 피처 설정
    train_config = FeatureConfig(target_len=60, augment=True)
    val_config   = FeatureConfig(target_len=60, augment=False)

    # 데이터셋
    train_ds = SignWordDataset(splits["train"], gloss_to_id, kp_dir, train_config)
    val_ds   = SignWordDataset(splits["val"],   gloss_to_id, kp_dir, val_config)

    train_loader = DataLoader(
        train_ds, batch_size=args.batch_size,
        shuffle=True, num_workers=2, collate_fn=collate_fn,
    )
    val_loader = DataLoader(
        val_ds, batch_size=args.batch_size,
        shuffle=False, num_workers=2, collate_fn=collate_fn,
    )

    # 모델 생성
    cfg = get_device_config()
    device = cfg.device

    # 입력 차원을 첫 번째 샘플에서 추출
    sample_feat, _ = train_ds[0]
    input_dim = sample_feat.shape[1]
    print(f"  입력 피처 차원: {input_dim}")

    if args.model == "transformer":
        from pipeline_b.recognition.transformer_model import build_model
    else:
        from pipeline_b.recognition.lstm_model import build_model

    model = build_model(num_classes=num_classes, input_dim=input_dim).to(device)
    total_params = sum(p.numel() for p in model.parameters())
    print(f"  파라미터 수: {total_params:,}")

    # 옵티마이저
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs)
    criterion = nn.CrossEntropyLoss(label_smoothing=0.1)

    # ── 학습 루프 ──
    best_val_acc = 0.0
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    for epoch in range(1, args.epochs + 1):
        # Train
        model.train()
        train_loss = 0.0
        t0 = time.perf_counter()

        for feat, lengths, labels in train_loader:
            feat, lengths, labels = feat.to(device), lengths.to(device), labels.to(device)

            optimizer.zero_grad()
            logits = model(feat, lengths)
            loss = criterion(logits, labels)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            train_loss += loss.item()

        train_loss /= len(train_loader)

        # Validation
        val_acc, val_top5 = _evaluate(model, val_loader, device)

        scheduler.step()
        elapsed = time.perf_counter() - t0

        print(
            f"  Epoch {epoch:3d}/{args.epochs} | "
            f"loss={train_loss:.4f} | "
            f"val_top1={val_acc:.3f} | "
            f"val_top5={val_top5:.3f} | "
            f"{elapsed:.1f}s"
        )

        # 최고 모델 저장
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            torch.save(model.state_dict(), output_path)
            print(f"  → 모델 저장: {output_path} (top1={val_acc:.3f})")

    print(f"\n[train] 완료. 최고 val_top1={best_val_acc:.3f}")


def _evaluate(model, loader, device) -> tuple[float, float]:
    """Top-1 / Top-5 정확도를 계산한다."""
    model.eval()
    correct_1 = correct_5 = total = 0

    with torch.no_grad():
        for feat, lengths, labels in loader:
            feat, lengths, labels = feat.to(device), lengths.to(device), labels.to(device)
            logits = model(feat, lengths)
            _, top5 = logits.topk(5, dim=1)
            correct_1 += (top5[:, 0] == labels).sum().item()
            correct_5 += (top5 == labels.unsqueeze(1)).any(dim=1).sum().item()
            total    += labels.size(0)

    return correct_1 / total, correct_5 / total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="수어 단어 인식 모델 학습")
    parser.add_argument("--splits",     type=str,   required=True,
                        help="train_val_split.py 출력 JSON")
    parser.add_argument("--kp-dir",     type=str,   default="data/raw/keypoint_json")
    parser.add_argument("--model",      type=str,   default="lstm",
                        choices=["lstm", "transformer"])
    parser.add_argument("--epochs",     type=int,   default=50)
    parser.add_argument("--batch-size", type=int,   default=32)
    parser.add_argument("--lr",         type=float, default=1e-3)
    parser.add_argument("--output",     type=str,   required=True,
                        help="모델 가중치 저장 경로 (.pt)")
    train(parser.parse_args())
