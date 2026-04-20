"""
GPU/CPU 디바이스 감지 및 VRAM 기반 모델 크기 선택 유틸.

모든 모델 로더가 직접 torch.cuda를 호출하는 대신 이 모듈을 임포트하여
일관된 디바이스 설정을 사용한다.
"""

from __future__ import annotations

import os
from typing import NamedTuple

# DeviceConfig: 디바이스 정보 묶음
class DeviceConfig(NamedTuple):
    device: str        # "cuda" 또는 "cpu"
    vram_gb: float     # GPU VRAM GB (CPU면 0.0)
    use_fp16: bool     # float16 사용 가능 여부


# 모듈 레벨 캐시 — 최초 호출 시 1회만 감지
_device_config: DeviceConfig | None = None


def get_device_config() -> DeviceConfig:
    """
    현재 환경의 디바이스 정보를 반환한다.
    결과는 모듈 레벨에 캐시되어 반복 호출 시 재감지하지 않는다.
    """
    global _device_config
    if _device_config is not None:
        return _device_config

    try:
        import torch

        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            vram_gb = props.total_memory / (1024 ** 3)
            # Ampere 이상(compute >= 8.0)은 bfloat16 지원, 그 외는 float16
            use_fp16 = True
            device = "cuda"
            print(f"  [device] GPU 감지: {props.name} | VRAM {vram_gb:.1f}GB | fp16={use_fp16}")
        else:
            vram_gb = 0.0
            use_fp16 = False
            device = "cpu"
            print("  [device] GPU 없음 → CPU 모드")

    except ImportError:
        # torch가 없는 환경 (데이터 전처리 전용 등)
        vram_gb = 0.0
        use_fp16 = False
        device = "cpu"
        print("  [device] PyTorch 미설치 → CPU 모드")

    _device_config = DeviceConfig(device=device, vram_gb=vram_gb, use_fp16=use_fp16)
    return _device_config


def select_model_size(vram_gb: float, size_map: dict[float, str], default: str) -> str:
    """
    VRAM 용량에 따라 적절한 모델 크기를 선택한다.

    Parameters
    ----------
    vram_gb : float
        사용 가능한 VRAM (GB). CPU면 0.0.
    size_map : dict[float, str]
        {최소_vram_gb: 모델_크기} 내림차순 정렬 권장.
        예: {8.0: "large-v3", 4.0: "medium", 2.0: "small"}
    default : str
        어떤 임계값도 충족 못할 때 반환할 기본값.

    Returns
    -------
    str
        선택된 모델 크기 문자열.
    """
    for min_vram, size in sorted(size_map.items(), reverse=True):
        if vram_gb >= min_vram:
            return size
    return default


if __name__ == "__main__":
    cfg = get_device_config()
    print(f"device={cfg.device}, vram={cfg.vram_gb:.1f}GB, fp16={cfg.use_fp16}")
