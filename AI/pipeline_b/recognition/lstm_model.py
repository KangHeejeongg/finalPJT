"""
BiLSTM + Temporal Attention 기반 수어 단어 인식 모델.

아키텍처:
  (B, T, D) → LayerNorm → BiLSTM(256×2) → Attention Pooling → FC → (B, num_classes)

선택 이유:
  - 10,000 샘플 규모에서 Transformer보다 안정적
  - 학습 속도 빠름 → 50→100→200 단어 반복 실험에 적합
  - CPU 추론 2–5ms → 레이턴시 요건 여유 달성
"""

from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F


class TemporalAttention(nn.Module):
    """
    LSTM hidden states 위의 additive attention pooling.
    어떤 프레임이 분류에 중요한지 학습한다.
    """

    def __init__(self, hidden_dim: int) -> None:
        super().__init__()
        self.attention = nn.Linear(hidden_dim, 1)

    def forward(self, hidden: torch.Tensor, lengths: torch.Tensor | None = None) -> torch.Tensor:
        """
        Parameters
        ----------
        hidden : (B, T, H)
        lengths : (B,) — 실제 시퀀스 길이 (None이면 전체 사용)

        Returns
        -------
        (B, H)  — attention-weighted 평균
        """
        # attention weight: (B, T, 1)
        scores = self.attention(hidden)

        # 패딩 마스크 적용
        if lengths is not None:
            B, T, _ = hidden.shape
            mask = torch.arange(T, device=hidden.device).unsqueeze(0) >= lengths.unsqueeze(1)
            scores = scores.masked_fill(mask.unsqueeze(-1), float("-inf"))

        weights = F.softmax(scores, dim=1)          # (B, T, 1)
        pooled  = (hidden * weights).sum(dim=1)     # (B, H)
        return pooled


class SignLSTM(nn.Module):
    """
    수어 단어 인식 BiLSTM 모델.

    Parameters
    ----------
    input_dim : int       입력 피처 차원 D (feature_extractor 출력)
    hidden_dim : int      LSTM hidden 크기 (단방향 기준, 실제는 ×2)
    num_layers : int      LSTM 레이어 수
    num_classes : int     수어 단어 수 (글로스 어휘 크기)
    dropout : float       드롭아웃 비율
    """

    def __init__(
        self,
        input_dim: int   = 240,
        hidden_dim: int  = 256,
        num_layers: int  = 2,
        num_classes: int = 200,
        dropout: float   = 0.3,
    ) -> None:
        super().__init__()

        self.norm = nn.LayerNorm(input_dim)

        self.lstm = nn.LSTM(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            bidirectional=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )

        # BiLSTM 출력 = hidden_dim * 2
        self.attention = TemporalAttention(hidden_dim * 2)

        self.classifier = nn.Sequential(
            nn.Dropout(0.4),
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(hidden_dim, num_classes),
        )

    def forward(
        self,
        x: torch.Tensor,
        lengths: torch.Tensor | None = None,
    ) -> torch.Tensor:
        """
        Parameters
        ----------
        x : (B, T, D)
        lengths : (B,) | None

        Returns
        -------
        logits : (B, num_classes)
        """
        x = self.norm(x)

        # pack_padded_sequence로 패딩 효율화
        if lengths is not None:
            packed = nn.utils.rnn.pack_padded_sequence(
                x, lengths.cpu(), batch_first=True, enforce_sorted=False
            )
            out, _ = self.lstm(packed)
            out, _ = nn.utils.rnn.pad_packed_sequence(out, batch_first=True)
        else:
            out, _ = self.lstm(x)

        pooled = self.attention(out, lengths)   # (B, H*2)
        return self.classifier(pooled)          # (B, num_classes)


def build_model(num_classes: int, input_dim: int = 240) -> SignLSTM:
    """SignLSTM 모델 인스턴스를 생성한다."""
    return SignLSTM(
        input_dim=input_dim,
        hidden_dim=256,
        num_layers=2,
        num_classes=num_classes,
        dropout=0.3,
    )
