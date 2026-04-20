"""
Transformer Encoder 기반 수어 단어 인식 모델 (2순위).

아키텍처:
  (B, T, D) → Linear Projection → Positional Encoding
  → TransformerEncoder(d=256, heads=8, layers=4) → Mean Pooling
  → Linear → (B, num_classes)

LSTM 대비 장점:
  - 비연속적 프레임 간 장거리 의존성 모델링 (의문 표정 + 수형 동시 처리)
  - 200단어 이상 확장 시 성능 우수

단점:
  - 10,000 샘플 이하에서는 LSTM보다 과적합 위험
  - 학습 시간 3–5× 증가
"""

from __future__ import annotations

import math

import torch
import torch.nn as nn


class PositionalEncoding(nn.Module):
    """사인/코사인 위치 인코딩 (고정, 학습 없음)."""

    def __init__(self, d_model: int, max_len: int = 512, dropout: float = 0.1) -> None:
        super().__init__()
        self.dropout = nn.Dropout(dropout)

        pe = torch.zeros(max_len, d_model)
        pos = torch.arange(max_len).unsqueeze(1).float()
        div = torch.exp(
            torch.arange(0, d_model, 2).float() * (-math.log(10000.0) / d_model)
        )
        pe[:, 0::2] = torch.sin(pos * div)
        pe[:, 1::2] = torch.cos(pos * div)
        self.register_buffer("pe", pe.unsqueeze(0))  # (1, max_len, d_model)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """x: (B, T, d_model)"""
        x = x + self.pe[:, :x.size(1), :]
        return self.dropout(x)


class SignTransformer(nn.Module):
    """
    수어 단어 인식 Transformer Encoder 모델.

    Parameters
    ----------
    input_dim : int       입력 피처 차원 D
    d_model : int         Transformer 내부 차원
    nhead : int           Multi-head attention 헤드 수
    num_layers : int      TransformerEncoder 레이어 수
    num_classes : int     수어 단어 수
    dropout : float
    """

    def __init__(
        self,
        input_dim: int   = 240,
        d_model: int     = 256,
        nhead: int       = 8,
        num_layers: int  = 4,
        num_classes: int = 200,
        dropout: float   = 0.1,
    ) -> None:
        super().__init__()

        # 입력 차원 → d_model 프로젝션
        self.input_proj = nn.Sequential(
            nn.Linear(input_dim, d_model),
            nn.LayerNorm(d_model),
        )

        self.pos_encoding = PositionalEncoding(d_model, dropout=dropout)

        encoder_layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=nhead,
            dim_feedforward=d_model * 4,
            dropout=dropout,
            batch_first=True,
            norm_first=True,    # Pre-LN: 학습 안정성 향상
        )
        self.encoder = nn.TransformerEncoder(encoder_layer, num_layers=num_layers)

        self.classifier = nn.Sequential(
            nn.LayerNorm(d_model),
            nn.Dropout(0.2),
            nn.Linear(d_model, num_classes),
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
        # 패딩 마스크 생성
        key_padding_mask = None
        if lengths is not None:
            B, T, _ = x.shape
            key_padding_mask = (
                torch.arange(T, device=x.device).unsqueeze(0) >= lengths.unsqueeze(1)
            )   # (B, T)  True = 패딩 위치

        # 입력 프로젝션 + 위치 인코딩
        x = self.input_proj(x)
        x = self.pos_encoding(x)

        # Transformer Encoder
        out = self.encoder(x, src_key_padding_mask=key_padding_mask)  # (B, T, d_model)

        # 유효 프레임 Mean Pooling (패딩 제외)
        if lengths is not None:
            mask = (~key_padding_mask).float().unsqueeze(-1)  # (B, T, 1)
            pooled = (out * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1)
        else:
            pooled = out.mean(dim=1)   # (B, d_model)

        return self.classifier(pooled)   # (B, num_classes)


def build_model(num_classes: int, input_dim: int = 240) -> SignTransformer:
    """SignTransformer 모델 인스턴스를 생성한다."""
    return SignTransformer(
        input_dim=input_dim,
        d_model=256,
        nhead=8,
        num_layers=4,
        num_classes=num_classes,
        dropout=0.1,
    )
