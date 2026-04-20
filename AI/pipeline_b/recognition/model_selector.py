"""
VRAM 기반 수어 인식 모델 선택 및 로딩.

enhance.py의 load_best_model() 패턴을 수어 인식에 적용한 fallback 체인:
  VRAM ≥ 6GB → Transformer (최고 정확도)
  VRAM 3–6GB → LSTM (균형)
  VRAM < 3GB / CPU → LSTM 경량 (hidden=128)

모델 가중치 경로 규칙:
  models/word_recognition/lstm_{num_classes}words.pt
  models/word_recognition/transformer_{num_classes}words.pt
"""

from __future__ import annotations

import time
import traceback
from pathlib import Path

import torch
import torch.nn as nn

from shared.device import get_device_config

# 모델 저장 루트
_MODELS_DIR = Path(__file__).parent.parent.parent / "models" / "word_recognition"

# VRAM 임계값
_VRAM_TRANSFORMER = 6.0   # GB 이상이면 Transformer 사용
_VRAM_LSTM_FULL   = 3.0   # GB 이상이면 full LSTM 사용
# 미만 → LSTM 경량

# 모듈 레벨 캐시
_loaded_model: nn.Module | None = None
_loaded_method: str = ""
_loaded_device: str = ""
_loaded_num_classes: int = 0


def load_recognition_model(
    num_classes: int,
    weights_path: Path | None = None,
    input_dim: int = 240,
) -> tuple[str, nn.Module, str]:
    """
    VRAM에 맞는 수어 인식 모델을 로드하여 반환한다.
    한 번 로드된 모델은 모듈 캐시에 저장된다.

    Parameters
    ----------
    num_classes : int
        인식할 수어 단어 수 (50 | 100 | 200).
    weights_path : Path | None
        사전 학습 가중치 경로. None이면 자동 탐색.
    input_dim : int
        feature_extractor 출력 차원.

    Returns
    -------
    tuple (method: str, model: nn.Module, device: str)
        method: "transformer" | "lstm" | "lstm_lite"
    """
    global _loaded_model, _loaded_method, _loaded_device, _loaded_num_classes

    # 이미 같은 num_classes 모델이 로드된 경우 재사용
    if _loaded_model is not None and _loaded_num_classes == num_classes:
        return _loaded_method, _loaded_model, _loaded_device

    cfg = get_device_config()
    device = cfg.device

    # ── 1순위: Transformer ──
    if cfg.vram_gb >= _VRAM_TRANSFORMER:
        try:
            from pipeline_b.recognition.transformer_model import build_model
            model = build_model(num_classes=num_classes, input_dim=input_dim)
            model = _load_weights(model, num_classes, "transformer", weights_path)
            model = model.to(device).eval()
            if cfg.use_fp16:
                model = model.half()
            _cache_model("transformer", model, device, num_classes)
            print(f"  [model] Transformer 로딩 완료 (VRAM={cfg.vram_gb:.1f}GB)")
            return "transformer", model, device
        except Exception as e:
            print(f"  [model] Transformer 로딩 실패 ({e}), LSTM fallback")
            traceback.print_exc()

    # ── 2순위: LSTM (full) ──
    if cfg.vram_gb >= _VRAM_LSTM_FULL or device == "cpu":
        try:
            from pipeline_b.recognition.lstm_model import build_model
            model = build_model(num_classes=num_classes, input_dim=input_dim)
            model = _load_weights(model, num_classes, "lstm", weights_path)
            model = model.to(device).eval()
            _cache_model("lstm", model, device, num_classes)
            print(f"  [model] LSTM 로딩 완료 (VRAM={cfg.vram_gb:.1f}GB)")
            return "lstm", model, device
        except Exception as e:
            print(f"  [model] LSTM 로딩 실패 ({e}), lstm_lite fallback")
            traceback.print_exc()

    # ── 3순위: LSTM 경량 (hidden=128) ──
    try:
        from pipeline_b.recognition.lstm_model import SignLSTM
        model = SignLSTM(
            input_dim=input_dim,
            hidden_dim=128,      # 절반으로 축소
            num_layers=1,
            num_classes=num_classes,
            dropout=0.2,
        )
        model = _load_weights(model, num_classes, "lstm_lite", weights_path)
        model = model.to(device).eval()
        _cache_model("lstm_lite", model, device, num_classes)
        print(f"  [model] LSTM lite 로딩 완료 (CPU/저VRAM 모드)")
        return "lstm_lite", model, device
    except Exception:
        traceback.print_exc()
        raise RuntimeError("수어 인식 모델 로딩 전체 실패")


def _load_weights(
    model: nn.Module,
    num_classes: int,
    method: str,
    weights_path: Path | None,
) -> nn.Module:
    """
    가중치 파일이 존재하면 로드하고 없으면 random init 상태로 반환.
    추론 시 가중치 없으면 경고 출력.
    """
    # 가중치 경로 결정
    path = weights_path or _MODELS_DIR / f"{method}_{num_classes}words.pt"

    if path.exists():
        t0 = time.perf_counter()
        state = torch.load(path, map_location="cpu", weights_only=True)
        model.load_state_dict(state)
        print(f"  [model] 가중치 로드: {path.name} ({(time.perf_counter()-t0)*1000:.0f}ms)")
    else:
        print(f"  [model] 가중치 없음 ({path.name}) — random init (학습 전 상태)")

    return model


def _cache_model(method: str, model: nn.Module, device: str, num_classes: int) -> None:
    global _loaded_model, _loaded_method, _loaded_device, _loaded_num_classes
    _loaded_model       = model
    _loaded_method      = method
    _loaded_device      = device
    _loaded_num_classes = num_classes


def recognize_word(
    method: str,
    model: nn.Module,
    device: str,
    features: "torch.Tensor",
) -> tuple[str, float]:
    """
    피처 텐서 1개로 수어 단어를 인식한다.

    Parameters
    ----------
    features : torch.Tensor  shape (T, D) — single sequence (batch 없음)

    Returns
    -------
    tuple (predicted_gloss_id: str, confidence: float)
        predicted_gloss_id는 정수 레이블 문자열 (gloss_to_id 역매핑 필요)
    """
    x = features.unsqueeze(0).to(device)    # (1, T, D)
    if method == "transformer" and x.dtype != torch.float32:
        x = x.float()

    with torch.no_grad():
        logits = model(x)                    # (1, num_classes)
        probs  = torch.softmax(logits, dim=-1)
        conf, pred_id = probs.max(dim=-1)

    return str(pred_id.item()), float(conf.item())
