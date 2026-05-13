"""
수어 영상 retargeting: 기존 수어 영상 + reference 사진 → reference 사람이 수어하는 영상

keypoint 방식과 달리 실제 영상을 driving video로 사용하므로:
- DWPose가 실제 동작에서 포즈를 정확히 추출
- 자연스러운 temporal consistency
- 글로스 단위로 다른 사람이 찍힌 영상도 reference 사람으로 통일

파이프라인:
  1. 전처리  : landscape → portrait crop, 컷 감지 → 세그먼트 분리
  2. MimicMotion: 세그먼트별 독립 추론 (ref_video + ref_image)
  3. 후처리  : 세그먼트 합치기 → face swap → frame interpolation → ESRGAN

Usage:
    python retarget_sign_video.py --video ref_video.mp4 --reference ref.png
    python retarget_sign_video.py --video ref_video.mp4 --reference ref.png \\
        --output output/retargeted.mp4 --steps 25 --no-postprocess
"""

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
import torch
from omegaconf import OmegaConf

MIMIC_DIR = Path(__file__).parent / "MimicMotion"
sys.path.insert(0, str(MIMIC_DIR))

from mimicmotion.utils.geglu_patch import patch_geglu_inplace
patch_geglu_inplace()

from constants import ASPECT_RATIO
from mimicmotion.utils.loader import create_pipeline
from mimicmotion.utils.utils import save_to_mp4  # patched version


# ── 영상 유틸 ─────────────────────────────────────────────────────────────────

def load_video(path: str) -> tuple[list[np.ndarray], float]:
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)  # BGR
    cap.release()
    return frames, fps


def save_video(frames: list[np.ndarray], path: str, fps: float):
    if not frames:
        return
    h, w = frames[0].shape[:2]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for f in frames:
        writer.write(f)
    writer.release()


# ── Step 1: 전처리 ─────────────────────────────────────────────────────────────

def crop_to_portrait(frames: list[np.ndarray], resolution: int = 576) -> list[np.ndarray]:
    """landscape 영상을 인물 중심 portrait (9:16)으로 crop + resize"""
    if not frames:
        return frames

    h, w = frames[0].shape[:2]
    target_w = int(h * ASPECT_RATIO)  # 9:16 비율의 width

    if w <= target_w:
        # 이미 portrait이거나 비슷한 비율
        cropped = frames
    else:
        # 가로 중심 crop
        x1 = (w - target_w) // 2
        x2 = x1 + target_w
        cropped = [f[:, x1:x2] for f in frames]

    # resolution 기준 resize
    out_w = resolution
    out_h = int(resolution / ASPECT_RATIO // 64) * 64
    resized = [cv2.resize(f, (out_w, out_h)) for f in cropped]
    print(f"  crop & resize: {w}x{h} → {target_w}x{h} → {out_w}x{out_h}")
    return resized


def detect_cuts(frames: list[np.ndarray], threshold: float = 30.0) -> list[int]:
    """프레임 간 픽셀 차이로 컷 경계 감지, 컷 직후 프레임 인덱스 반환"""
    cuts = []
    prev_gray = None
    for i, frame in enumerate(frames):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(float)
        if prev_gray is not None:
            diff = np.mean(np.abs(gray - prev_gray))
            if diff > threshold:
                cuts.append(i)
        prev_gray = gray
    return cuts


def split_segments(frames: list[np.ndarray], cuts: list[int]) -> list[list[np.ndarray]]:
    """컷 인덱스 기준으로 프레임 목록 분할"""
    boundaries = [0] + cuts + [len(frames)]
    segments = []
    for i in range(len(boundaries) - 1):
        seg = frames[boundaries[i]:boundaries[i + 1]]
        if len(seg) >= 4:  # 너무 짧은 세그먼트 제외
            segments.append(seg)
    return segments


# ── Step 2: MimicMotion 추론 ─────────────────────────────────────────────────

def run_mimicmotion_on_segment(
    seg_frames: list[np.ndarray],
    ref_image_path: str,
    pipeline,
    task_cfg,
    device: torch.device,
    tmp_dir: Path,
    seg_idx: int,
) -> list[np.ndarray]:
    """세그먼트 영상 + reference 이미지 → MimicMotion 추론"""
    from torchvision.datasets.folder import pil_loader
    from torchvision.transforms.functional import pil_to_tensor, resize, center_crop, to_pil_image
    from mimicmotion.dwpose.preprocess import get_video_pose, get_image_pose
    import math

    # 세그먼트를 임시 파일로 저장 (DWPose가 파일 경로 필요)
    tmp_video = str(tmp_dir / f"seg_{seg_idx}.mp4")
    h, w = seg_frames[0].shape[:2]
    writer = cv2.VideoWriter(tmp_video, cv2.VideoWriter_fourcc(*"mp4v"), 30, (w, h))
    for f in seg_frames:
        writer.write(f)
    writer.release()

    # reference 이미지 처리
    image_pixels = pil_loader(ref_image_path)
    image_pixels = pil_to_tensor(image_pixels)
    ih, iw = image_pixels.shape[-2:]

    if ih > iw:
        w_target, h_target = task_cfg.resolution, int(task_cfg.resolution / ASPECT_RATIO // 64) * 64
    else:
        w_target, h_target = int(task_cfg.resolution / ASPECT_RATIO // 64) * 64, task_cfg.resolution

    h_w_ratio = float(ih) / float(iw)
    if h_w_ratio < h_target / w_target:
        h_resize, w_resize = h_target, math.ceil(h_target / h_w_ratio)
    else:
        h_resize, w_resize = math.ceil(w_target * h_w_ratio), w_target

    image_pixels = resize(image_pixels, [h_resize, w_resize], antialias=None)
    image_pixels = center_crop(image_pixels, [h_target, w_target])
    image_pixels_np = image_pixels.permute(1, 2, 0).numpy()

    # DWPose 추출 (실제 영상에서 포즈 추출)
    print(f"  DWPose 추출 중 (seg {seg_idx}, {len(seg_frames)}프레임)...")
    image_pose = get_image_pose(image_pixels_np)
    video_pose = get_video_pose(
        tmp_video,
        image_pixels_np,
        sample_stride=task_cfg.sample_stride,
    )
    pose_pixels = np.concatenate([np.expand_dims(image_pose, 0), video_pose])

    pose_tensor = torch.from_numpy(pose_pixels.copy()) / 127.5 - 1
    image_tensor = image_pixels.unsqueeze(0) / 127.5 - 1

    # MimicMotion 추론
    image_list = [to_pil_image(img.to(torch.uint8)) for img in (image_tensor + 1.0) * 127.5]
    generator = torch.Generator(device=device)
    generator.manual_seed(task_cfg.seed)

    task_cfg.num_frames = min(task_cfg.num_frames, pose_tensor.size(0))

    with torch.no_grad():
        frames_out = pipeline(
            image_list,
            image_pose=pose_tensor,
            num_frames=pose_tensor.size(0),
            tile_size=task_cfg.num_frames,
            tile_overlap=task_cfg.frames_overlap,
            height=pose_tensor.shape[-2],
            width=pose_tensor.shape[-1],
            fps=7,
            noise_aug_strength=task_cfg.noise_aug_strength,
            num_inference_steps=task_cfg.num_inference_steps,
            generator=generator,
            min_guidance_scale=task_cfg.guidance_scale,
            max_guidance_scale=task_cfg.guidance_scale,
            decode_chunk_size=8,
            output_type="pt",
            device=device,
        ).frames.cpu()

    video_frames = (frames_out * 255.0).to(torch.uint8)
    frames_np = video_frames[0, 1:].permute(0, 2, 3, 1).numpy()  # (F,H,W,C) RGB
    return [cv2.cvtColor(f, cv2.COLOR_RGB2BGR) for f in frames_np]


# ── Step 3: 세그먼트 합치기 ───────────────────────────────────────────────────

def blend_boundary(seg_a: list[np.ndarray], seg_b: list[np.ndarray], blend_frames: int = 4) -> list[np.ndarray]:
    """두 세그먼트 경계를 선형 blend로 부드럽게 연결"""
    if len(seg_a) < blend_frames or len(seg_b) < blend_frames:
        return seg_a + seg_b

    result = seg_a[:-blend_frames]
    for i in range(blend_frames):
        alpha = (i + 1) / (blend_frames + 1)
        blended = cv2.addWeighted(seg_a[-(blend_frames - i)], 1 - alpha,
                                  seg_b[i], alpha, 0)
        result.append(blended)
    result += seg_b[blend_frames:]
    return result


def concat_segments(segments: list[list[np.ndarray]], blend_frames: int = 4) -> list[np.ndarray]:
    """세그먼트들을 경계 blend하며 하나로 합치기"""
    if not segments:
        return []
    result = segments[0]
    for seg in segments[1:]:
        result = blend_boundary(result, seg, blend_frames)
    return result


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True, help="수어 영상 경로")
    parser.add_argument("--reference", required=True, help="reference 인물 이미지")
    parser.add_argument("--output", default=None)
    parser.add_argument("--resolution", type=int, default=576)
    parser.add_argument("--steps", type=int, default=25)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--fps", type=int, default=15)
    parser.add_argument("--cut-threshold", type=float, default=30.0, help="컷 감지 임계값")
    parser.add_argument("--no-postprocess", action="store_true", help="후처리 스킵")
    parser.add_argument("--esrgan-scale", type=int, default=2)
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    torch.set_default_dtype(torch.float16)
    print(f"Device: {device}")

    # ── 영상 로드 + 전처리 ────────────────────────────────────────────────────
    print(f"\n[1/4] 영상 로드 및 전처리: {args.video}")
    frames, src_fps = load_video(args.video)
    print(f"  원본: {len(frames)}프레임 @ {src_fps:.1f}fps, {frames[0].shape[1]}x{frames[0].shape[0]}")

    frames_portrait = crop_to_portrait(frames, resolution=args.resolution)

    cuts = detect_cuts(frames_portrait, threshold=args.cut_threshold)
    print(f"  컷 감지: {len(cuts)}개 (프레임 {cuts})")

    segments = split_segments(frames_portrait, cuts)
    print(f"  세그먼트: {len(segments)}개 ({[len(s) for s in segments]} 프레임)")

    # ── MimicMotion 파이프라인 로드 ───────────────────────────────────────────
    print(f"\n[2/4] MimicMotion 파이프라인 로드...")
    infer_config = OmegaConf.load(str(MIMIC_DIR / "configs/test.yaml"))
    infer_config.ckpt_path = str(MIMIC_DIR / "models/MimicMotion_1-1.pth")
    infer_config.base_model_path = "stabilityai/stable-video-diffusion-img2vid-xt-1-1"
    task_cfg = infer_config.test_case[0]
    task_cfg.num_inference_steps = args.steps
    task_cfg.seed = args.seed
    task_cfg.fps = args.fps
    task_cfg.resolution = args.resolution
    task_cfg.num_frames = 16
    task_cfg.frames_overlap = 4
    task_cfg.noise_aug_strength = 0.02
    task_cfg.sample_stride = 1  # 실제 영상이므로 모든 프레임 사용

    pipeline = create_pipeline(infer_config, device)

    # ── 세그먼트별 추론 ───────────────────────────────────────────────────────
    print(f"\n[3/4] 세그먼트별 MimicMotion 추론...")
    out_dir = Path(__file__).parent / "output"
    out_dir.mkdir(exist_ok=True)

    output_segments = []
    with tempfile.TemporaryDirectory() as tmp_dir:
        for i, seg in enumerate(segments):
            print(f"\n  세그먼트 {i+1}/{len(segments)} ({len(seg)}프레임)...")
            out_seg = run_mimicmotion_on_segment(
                seg, args.reference, pipeline, task_cfg, device,
                Path(tmp_dir), i,
            )
            output_segments.append(out_seg)
            print(f"  → {len(out_seg)}프레임 생성 완료")

    # ── 세그먼트 합치기 ───────────────────────────────────────────────────────
    print(f"\n  세그먼트 합치기 (경계 blend 4프레임)...")
    final_frames = concat_segments(output_segments, blend_frames=4)
    print(f"  최종: {len(final_frames)}프레임")

    out_path = args.output or str(out_dir / "retargeted.mp4")
    save_video(final_frames, out_path, float(args.fps))
    print(f"\n[4/4] Saved -> {out_path}")

    # ── 후처리 ───────────────────────────────────────────────────────────────
    if not args.no_postprocess:
        post_path = str(Path(out_path).with_stem(Path(out_path).stem + "_post"))
        print(f"\n후처리 시작 → {post_path}")
        subprocess.run([
            sys.executable,
            str(Path(__file__).parent / "postprocess_video.py"),
            "--input", out_path,
            "--reference", args.reference,
            "--output", post_path,
            "--target-fps", "30",
            "--esrgan-scale", str(args.esrgan_scale),
        ], check=False)


if __name__ == "__main__":
    main()
