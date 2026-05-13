"""
MimicMotion 공식 후처리 파이프라인

공식 프로젝트 페이지 방식:
  1. Face Swap        : InsightFace inswapper로 reference 얼굴 교체
  2. Frame Interpolation: ffmpeg minterpolate로 프레임 보간 (15fps → 30fps)
  3. Real-ESRGAN      : 업스케일 + 디테일 복원

설치:
    pip install insightface onnxruntime-gpu
    pip install realesrgan basicsr

Usage:
    # 전체 파이프라인
    python postprocess_video.py \\
        --input output/mimic_왼쪽.mp4 \\
        --reference ref.png \\
        --output output/mimic_왼쪽_post.mp4

    # face swap만
    python postprocess_video.py --input ... --reference ... --no-interp --no-esrgan

    # ESRGAN만 (reference 불필요)
    python postprocess_video.py --input ... --no-faceswap --no-interp
"""

import argparse
import subprocess
import sys
import tempfile
import types
from pathlib import Path

import cv2
import numpy as np
import torch

# torchvision 신버전 호환 패치
try:
    import torchvision.transforms.functional_tensor  # noqa
except ModuleNotFoundError:
    import torchvision.transforms.functional as _F
    _mod = types.ModuleType("torchvision.transforms.functional_tensor")
    _mod.__dict__.update({k: getattr(_F, k) for k in dir(_F) if not k.startswith("__")})
    sys.modules["torchvision.transforms.functional_tensor"] = _mod


# ── 유틸 ─────────────────────────────────────────────────────────────────────

def load_frames(path: str) -> tuple[list[np.ndarray], float]:
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 15.0
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    cap.release()
    return frames, fps


def save_frames(frames: list[np.ndarray], path: str, fps: float):
    h, w = frames[0].shape[:2]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for f in frames:
        writer.write(f)
    writer.release()


# ── Step 1: Face Swap ─────────────────────────────────────────────────────────

def get_reference_face(ref_image_path: str, app):
    """reference 이미지에서 얼굴 추출"""
    img = cv2.imread(ref_image_path)
    faces = app.get(img)
    if not faces:
        raise ValueError(f"reference 이미지에서 얼굴 검출 실패: {ref_image_path}")
    # 가장 큰 얼굴 선택
    ref_face = sorted(faces, key=lambda f: f.bbox[2] - f.bbox[0], reverse=True)[0]
    print(f"  Reference face 검출 완료 (신뢰도: {ref_face.det_score:.2f})")
    return ref_face


def apply_faceswap(frames: list[np.ndarray], ref_image_path: str, model_dir: Path) -> list[np.ndarray]:
    """InsightFace inswapper로 각 프레임 얼굴을 reference 얼굴로 교체"""
    try:
        from insightface.app import FaceAnalysis
        import insightface
    except ImportError:
        print("  insightface 미설치 — pip install insightface onnxruntime-gpu")
        return frames

    # inswapper 모델 다운로드
    swapper_path = model_dir / "inswapper_128.onnx"
    if not swapper_path.exists():
        print("  inswapper_128.onnx 다운로드 중...")
        import urllib.request
        url = "https://github.com/facefusion/facefusion-assets/releases/download/models/inswapper_128.onnx"
        try:
            urllib.request.urlretrieve(url, str(swapper_path))
            print("  다운로드 완료")
        except Exception as e:
            print(f"  자동 다운로드 실패: {e}")
            print(f"  수동 다운로드 후 models/inswapper_128.onnx 로 저장하세요:")
            print(f"  curl -L -o models/inswapper_128.onnx \"{url}\"")
            return frames

    app = FaceAnalysis(
        name="buffalo_l",
        providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
    )
    app.prepare(ctx_id=0, det_size=(640, 640))

    swapper = insightface.model_zoo.get_model(
        str(swapper_path),
        providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
    )

    ref_face = get_reference_face(ref_image_path, app)

    result = []
    swapped_count = 0
    for i, frame in enumerate(frames):
        print(f"  Face swap {i+1}/{len(frames)}", end="\r", flush=True)
        faces = app.get(frame)
        out = frame.copy()
        if faces:
            # 가장 큰 얼굴에만 swap 적용
            target_face = sorted(faces, key=lambda f: f.bbox[2] - f.bbox[0], reverse=True)[0]
            out = swapper.get(out, target_face, ref_face, paste_back=True)
            swapped_count += 1
        result.append(out)

    print(f"\n  {swapped_count}/{len(frames)} 프레임 face swap 완료")
    return result


# ── Step 1.5: Temporal Denoising ─────────────────────────────────────────────

def apply_temporal_denoise(input_path: str, output_path: str,
                            luma: float = 4.0, chroma: float = 3.0, temp: float = 6.0):
    """ffmpeg hqdn3d로 시간적 노이즈 제거
    luma/chroma: 공간적 강도, temp: 시간적 강도 (높을수록 강하게 제거, 기본값은 보수적)
    """
    cmd = [
        "ffmpeg", "-y",
        "-i", input_path,
        "-filter:v", f"hqdn3d={luma}:{chroma}:{temp}:{temp}",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "18",
        output_path,
    ]
    print(f"  hqdn3d(luma={luma}, chroma={chroma}, temp={temp}): {input_path} → {output_path}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ffmpeg 오류: {result.stderr[-500:]}")
        return False
    return True


# ── Step 2: Frame Interpolation ───────────────────────────────────────────────

def apply_frame_interpolation(input_path: str, output_path: str, target_fps: float):
    """ffmpeg minterpolate로 프레임 보간"""
    cmd = [
        "ffmpeg", "-y",
        "-i", input_path,
        "-filter:v", f"minterpolate='mi_mode=mci:mc_mode=aobmc:me_mode=bidir:fps={target_fps}'",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "18",
        output_path,
    ]
    print(f"  ffmpeg frame interpolation: {input_path} → {output_path}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ffmpeg 오류: {result.stderr[-500:]}")
        return False
    return True


# ── Step 3: Real-ESRGAN ───────────────────────────────────────────────────────

def apply_realesrgan(frames: list[np.ndarray], scale: int, model_dir: Path) -> list[np.ndarray]:
    """Real-ESRGAN 업스케일링"""
    try:
        from realesrgan import RealESRGANer
        from basicsr.archs.rrdbnet_arch import RRDBNet
    except Exception as e:
        print(f"  realesrgan 로드 실패: {e}")
        return frames

    local = model_dir / f"RealESRGAN_x{scale}plus.pth"
    model_path = str(local) if local.exists() else \
        f"https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x{scale}plus.pth"

    model = RRDBNet(num_in_ch=3, num_out_ch=3, num_feat=64,
                    num_block=23, num_grow_ch=32, scale=scale)
    upsampler = RealESRGANer(
        scale=scale, model_path=model_path, model=model,
        tile=256, tile_pad=10, pre_pad=0,
        half=torch.cuda.is_available(),
    )

    result = []
    for i, frame in enumerate(frames):
        print(f"  ESRGAN {i+1}/{len(frames)}", end="\r", flush=True)
        out, _ = upsampler.enhance(frame, outscale=scale)
        result.append(out)
    print()
    return result


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="MimicMotion 생성 영상")
    parser.add_argument("--reference", default=None, help="reference 인물 이미지 (face swap용)")
    parser.add_argument("--output", required=True, help="최종 출력 경로")
    parser.add_argument("--target-fps", type=float, default=30.0, help="frame interpolation 목표 fps")
    parser.add_argument("--esrgan-scale", type=int, default=2, choices=[2, 4])
    parser.add_argument("--no-faceswap", action="store_true")
    parser.add_argument("--no-denoise", action="store_true", help="hqdn3d 노이즈 제거 스킵")
    parser.add_argument("--denoise-strength", type=float, default=6.0,
                        help="시간적 노이즈 제거 강도 (3~10, 기본 6)")
    parser.add_argument("--no-interp", action="store_true")
    parser.add_argument("--no-esrgan", action="store_true")
    args = parser.parse_args()

    model_dir = Path(__file__).parent / "models"
    model_dir.mkdir(exist_ok=True)

    print(f"Input : {args.input}")
    frames, src_fps = load_frames(args.input)
    print(f"  {len(frames)} frames @ {src_fps:.1f}fps")

    # Step 1: Face Swap
    if not args.no_faceswap:
        if not args.reference:
            print("Face swap 스킵 (--reference 없음)")
        else:
            print("Step 1: Face Swap (InsightFace inswapper)...")
            frames = apply_faceswap(frames, args.reference, model_dir)
    else:
        print("Step 1: Face Swap 스킵")

    # face swap 결과 임시 저장
    tmp_after_swap = str(Path(args.output).with_stem(Path(args.output).stem + "_tmp_swap"))
    save_frames(frames, tmp_after_swap, src_fps)

    # Step 1.5: Temporal Denoising (hqdn3d)
    if not args.no_denoise:
        s = args.denoise_strength
        print(f"Step 1.5: Temporal Denoising (hqdn3d, strength={s})...")
        tmp_denoise = str(Path(args.output).with_stem(Path(args.output).stem + "_tmp_denoise"))
        ok = apply_temporal_denoise(tmp_after_swap, tmp_denoise, luma=s * 0.6, chroma=s * 0.4, temp=s)
        if ok:
            frames, _ = load_frames(tmp_denoise)
            Path(tmp_denoise).unlink(missing_ok=True)
            Path(tmp_after_swap).unlink(missing_ok=True)
            tmp_after_swap = str(Path(args.output).with_stem(Path(args.output).stem + "_tmp_swap"))
            save_frames(frames, tmp_after_swap, src_fps)
        else:
            print("  denoising 실패 — 스킵")
    else:
        print("Step 1.5: Temporal Denoising 스킵")

    # Step 2: Frame Interpolation
    if not args.no_interp:
        print(f"Step 2: Frame Interpolation ({src_fps:.0f}fps → {args.target_fps:.0f}fps)...")
        tmp_interp = str(Path(args.output).with_stem(Path(args.output).stem + "_tmp_interp"))
        ok = apply_frame_interpolation(tmp_after_swap, tmp_interp, args.target_fps)
        if ok:
            frames, _ = load_frames(tmp_interp)
            print(f"  보간 후 프레임 수: {len(frames)}")
            Path(tmp_interp).unlink(missing_ok=True)
        else:
            print("  frame interpolation 실패 — 스킵")
    else:
        print("Step 2: Frame Interpolation 스킵")

    Path(tmp_after_swap).unlink(missing_ok=True)

    # Step 3: Real-ESRGAN
    if not args.no_esrgan:
        print(f"Step 3: Real-ESRGAN x{args.esrgan_scale}...")
        frames = apply_realesrgan(frames, args.esrgan_scale, model_dir)
    else:
        print("Step 3: Real-ESRGAN 스킵")

    save_frames(frames, args.output, args.target_fps if not args.no_interp else src_fps)
    h, w = frames[0].shape[:2]
    print(f"\nSaved -> {args.output} ({w}x{h}, {len(frames)} frames)")


if __name__ == "__main__":
    main()
