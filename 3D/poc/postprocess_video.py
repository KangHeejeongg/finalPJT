"""
후처리 파이프라인: MimicMotion 생성 영상 품질 향상

단계:
  1. Real-ESRGAN  : 저해상도 → 고해상도 upscaling + 디테일 복원
  2. CodeFormer   : 얼굴 선명화 / 복원

설치:
    pip install basicsr facexlib gfpgan
    pip install realesrgan

Usage:
    python postprocess_video.py --input output/mimic_왼쪽.mp4 --output output/mimic_왼쪽_post.mp4
    python postprocess_video.py --input output/mimic_왼쪽.mp4 --output output/mimic_왼쪽_post.mp4 --no-face
"""

import argparse
import sys
import types
import tempfile
from pathlib import Path

import cv2
import numpy as np
import torch

# torchvision 신버전에서 functional_tensor 제거됨 → basicsr/realesrgan/gfpgan 호환 패치
try:
    import torchvision.transforms.functional_tensor  # noqa
except ModuleNotFoundError:
    import torchvision.transforms.functional as _F
    _mod = types.ModuleType("torchvision.transforms.functional_tensor")
    _mod.__dict__.update({k: getattr(_F, k) for k in dir(_F) if not k.startswith("__")})
    sys.modules["torchvision.transforms.functional_tensor"] = _mod


def load_frames(video_path: str) -> tuple[list[np.ndarray], float]:
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 15.0
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)  # BGR
    cap.release()
    return frames, fps


def save_frames(frames: list[np.ndarray], path: str, fps: float):
    if not frames:
        return
    h, w = frames[0].shape[:2]
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for f in frames:
        writer.write(f)
    writer.release()


def apply_realesrgan(frames: list[np.ndarray], scale: int = 2, model_path: str | None = None) -> list[np.ndarray]:
    """Real-ESRGAN으로 upscaling"""
    try:
        from realesrgan import RealESRGANer
        from basicsr.archs.rrdbnet_arch import RRDBNet
    except Exception as e:
        print(f"realesrgan 로드 실패: {e}")
        return frames

    # 로컬 모델 우선, 없으면 다운로드
    if model_path is None:
        local = Path(__file__).parent / f"models/RealESRGAN_x{scale}plus.pth"
        model_path = str(local) if local.exists() else \
            f"https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x{scale}plus.pth"

    model = RRDBNet(num_in_ch=3, num_out_ch=3, num_feat=64,
                    num_block=23, num_grow_ch=32, scale=scale)
    upsampler = RealESRGANer(
        scale=scale,
        model_path=model_path,
        model=model,
        tile=256,
        tile_pad=10,
        pre_pad=0,
        half=torch.cuda.is_available(),
    )

    result = []
    for i, frame in enumerate(frames):
        print(f"  ESRGAN {i+1}/{len(frames)}", end="\r")
        out, _ = upsampler.enhance(frame, outscale=scale)
        result.append(out)
    print()
    return result


def apply_gfpgan(frames: list[np.ndarray]) -> list[np.ndarray]:
    """GFPGAN으로 얼굴 선명화"""
    try:
        from gfpgan import GFPGANer
    except Exception as e:
        print(f"gfpgan 로드 실패: {e}")
        return frames

    local = Path(__file__).parent / "models/GFPGANv1.3.pth"
    gfpgan_path = str(local) if local.exists() else \
        "https://github.com/TencentARC/GFPGAN/releases/download/v1.3.0/GFPGANv1.3.pth"
    restorer = GFPGANer(
        model_path=gfpgan_path,
        upscale=1,
        arch="clean",
        channel_multiplier=2,
    )

    result = []
    for i, frame in enumerate(frames):
        print(f"  GFPGAN {i+1}/{len(frames)}", end="\r")
        _, _, out = restorer.enhance(frame, has_aligned=False, only_center_face=False, paste_back=True)
        result.append(out)
    print()
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--scale", type=int, default=2, help="ESRGAN upscale 배수 (2 or 4)")
    parser.add_argument("--no-esrgan", action="store_true", help="ESRGAN 스킵")
    parser.add_argument("--no-face", action="store_true", help="얼굴 복원 스킵")
    args = parser.parse_args()

    print(f"Loading: {args.input}")
    frames, fps = load_frames(args.input)
    print(f"  {len(frames)} frames @ {fps:.1f}fps")

    if not args.no_esrgan:
        print(f"Step 1: Real-ESRGAN x{args.scale}...")
        frames = apply_realesrgan(frames, scale=args.scale)

    if not args.no_face:
        print("Step 2: GFPGAN face restoration...")
        frames = apply_gfpgan(frames)

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    save_frames(frames, args.output, fps)
    h, w = frames[0].shape[:2]
    print(f"Saved -> {args.output} ({w}x{h})")


if __name__ == "__main__":
    main()
