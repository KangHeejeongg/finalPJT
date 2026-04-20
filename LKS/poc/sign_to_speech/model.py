"""
LSTM + CTC 수어 인식 모델

실시간(long sentence) 고려:
  - 상태 유지형 forward 지원 (streaming 모드)
  - 슬라이딩 윈도우 추론 wrapper 제공

Input:  (B, T, 134)
Output: (T, B, vocab_size)  ← CTCLoss expects (T, B, C)
"""
from pathlib import Path
from typing import Optional, Tuple

import torch
import torch.nn as nn

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import KEYPOINT_DIM, LSTM_HIDDEN, LSTM_LAYERS, DROPOUT


class SignLSTM(nn.Module):
    def __init__(self, vocab_size: int):
        super().__init__()
        self.input_proj = nn.Sequential(
            nn.Linear(KEYPOINT_DIM, LSTM_HIDDEN),
            nn.LayerNorm(LSTM_HIDDEN),
            nn.ReLU(),
            nn.Dropout(DROPOUT),
        )
        self.lstm = nn.LSTM(
            input_size=LSTM_HIDDEN,
            hidden_size=LSTM_HIDDEN,
            num_layers=LSTM_LAYERS,
            batch_first=True,
            dropout=DROPOUT if LSTM_LAYERS > 1 else 0.0,
            bidirectional=True,
        )
        # bidirectional → hidden_size * 2
        self.classifier = nn.Linear(LSTM_HIDDEN * 2, vocab_size)

    def forward(
        self,
        x: torch.Tensor,
        hidden: Optional[Tuple] = None,
    ) -> Tuple[torch.Tensor, Tuple]:
        """
        Args:
            x:      (B, T, 134)
            hidden: LSTM hidden state (streaming 시 이전 상태 전달)
        Returns:
            log_probs: (T, B, vocab_size)  ← CTCLoss용
            hidden:    LSTM state (streaming 다음 청크로 전달)
        """
        x = self.input_proj(x)          # (B, T, hidden)
        x, hidden = self.lstm(x, hidden) # (B, T, hidden*2)
        logits = self.classifier(x)      # (B, T, vocab)
        log_probs = nn.functional.log_softmax(logits, dim=-1)
        return log_probs.permute(1, 0, 2), hidden  # (T, B, vocab)


class StreamingDecoder:
    """
    실시간 스트리밍용 슬라이딩 윈도우 CTC 디코더.
    농인↔청인 실시간 번역의 Sign-to-Speech 파이프라인에서 사용.

    사용법:
        decoder = StreamingDecoder(model, vocab, device)
        for chunk in webcam_stream():
            gloss = decoder.push(chunk)  # chunk: (T_chunk, 134) numpy
            if gloss:
                print(gloss)
    """
    def __init__(
        self,
        model: SignLSTM,
        vocab,
        device: torch.device,
        window: int = 90,   # 프레임 단위 (3초 @ 30fps)
        stride: int = 30,   # 1초마다 추론
    ):
        self.model  = model.eval()
        self.vocab  = vocab
        self.device = device
        self.window = window
        self.stride = stride

        self.buffer: list = []
        self.hidden = None

    @torch.no_grad()
    def push(self, frame: "np.ndarray") -> Optional[str]:
        """
        프레임 1장 (134,) 을 push. 윈도우가 채워지면 디코딩 결과 반환.
        """
        import numpy as np
        self.buffer.append(frame)

        if len(self.buffer) < self.window:
            return None

        # 윈도우 슬라이싱
        chunk = np.stack(self.buffer[-self.window:], axis=0)  # (W, 134)
        x = torch.from_numpy(chunk).float().unsqueeze(0).to(self.device)  # (1, W, 134)

        log_probs, self.hidden = self.model(x, self.hidden)
        # detach hidden so it doesn't accumulate graph
        self.hidden = tuple(h.detach() for h in self.hidden)

        # greedy CTC decode
        pred = log_probs.argmax(dim=-1).squeeze(1).tolist()  # (T,)
        glosses = self._ctc_decode(pred)

        # stride만큼 버퍼 소비
        self.buffer = self.buffer[self.stride:]

        return " ".join(glosses) if glosses else None

    def _ctc_decode(self, indices: list) -> list:
        """greedy CTC: 중복 제거 + blank 제거"""
        result, prev = [], None
        for i in indices:
            if i != prev and i != 0:  # 0 = blank
                result.append(self.vocab.tokens[i])
            prev = i
        return result

    def reset(self):
        self.buffer = []
        self.hidden = None
