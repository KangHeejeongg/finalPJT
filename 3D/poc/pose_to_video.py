"""
POC Step 2: pose skeleton video + reference image -> realistic video
ControlNet (OpenPose) + IP-Adapter + SD1.5

Usage:
    python pose_to_video.py --pose-video output/pose_왼쪽.mp4 --reference ref.jpg
    python pose_to_video.py --pose-video output/pose_왼쪽.mp4 --reference ref.jpg --ip-scale 0.7 --steps 25

Notes:
    - 첫 실행 시 HuggingFace 모델 자동 다운로드 (~6GB)
    - RTX 4070 8GB 기준 프레임당 약 3-4초
"""

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image


def load_pose_frames(video_path: str) -> tuple[list[Image.Image], float]:
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
    cap.release()
    return frames, fps


def save_video(frames: list[np.ndarray], path: str, fps: float):
    if not frames:
        return
    h, w = frames[0].shape[:2]
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*'mp4v'), fps, (w, h))
    for f in frames:
        writer.write(cv2.cvtColor(f, cv2.COLOR_RGB2BGR))
    writer.release()


def build_pipeline(use_ip_adapter: bool, device: str):
    from diffusers import ControlNetModel, StableDiffusionControlNetPipeline

    print("Loading ControlNet...")
    controlnet = ControlNetModel.from_pretrained(
        "lllyasviel/control_v11p_sd15_openpose",
        torch_dtype=torch.float16,
    )

    print("Loading SD1.5...")
    pipe = StableDiffusionControlNetPipeline.from_pretrained(
        "stable-diffusion-v1-5/stable-diffusion-v1-5",
        controlnet=controlnet,
        torch_dtype=torch.float16,
        safety_checker=None,
    ).to(device)

    pipe.enable_xformers_memory_efficient_attention()

    if use_ip_adapter:
        print("Loading IP-Adapter...")
        pipe.load_ip_adapter(
            "h94/IP-Adapter",
            subfolder="models",
            weight_name="ip-adapter_sd15.bin",
        )

    return pipe


def run_inference(
    pipe,
    pose_frame: Image.Image,
    reference: Image.Image,
    prompt: str,
    neg_prompt: str,
    steps: int,
    seed: int,
    controlnet_scale: float,
    ip_scale: float,
    use_ip_adapter: bool,
) -> Image.Image:
    generator = torch.Generator(device=pipe.device).manual_seed(seed)

    kwargs = dict(
        prompt=prompt,
        negative_prompt=neg_prompt,
        image=pose_frame,
        num_inference_steps=steps,
        generator=generator,
        controlnet_conditioning_scale=controlnet_scale,
        guidance_scale=7.0,
    )

    if use_ip_adapter:
        pipe.set_ip_adapter_scale(ip_scale)
        kwargs["ip_adapter_image"] = reference

    result = pipe(**kwargs)
    return result.images[0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pose-video", required=True, help="Phase 1 생성 pose skeleton 영상 경로")
    parser.add_argument("--reference", default=None, help="reference 인물 이미지 경로 (IP-Adapter 사용 시 필수)")
    parser.add_argument("--output", default=None, help="출력 영상 경로 (기본: output/realistic_*.mp4)")
    parser.add_argument("--prompt", default="a person performing sign language, natural pose, photorealistic, high quality")
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--controlnet-scale", type=float, default=0.9)
    parser.add_argument("--ip-scale", type=float, default=0.6, help="IP-Adapter 강도 (0~1)")
    parser.add_argument("--no-ip-adapter", action="store_true", help="IP-Adapter 없이 ControlNet만 사용")
    parser.add_argument("--size", type=int, default=512)
    parser.add_argument("--max-frames", type=int, default=None, help="테스트용 최대 프레임 수")
    args = parser.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Device: {device}")

    use_ip = not args.no_ip_adapter

    pose_frames, fps = load_pose_frames(args.pose_video)
    print(f"Pose frames: {len(pose_frames)} @ {fps:.1f}fps")

    if args.max_frames:
        pose_frames = pose_frames[:args.max_frames]
        print(f"Limiting to {len(pose_frames)} frames")

    reference = None
    if args.reference:
        reference = Image.open(args.reference).convert("RGB").resize((args.size, args.size))
    elif use_ip:
        print("ERROR: IP-Adapter 사용 시 --reference 필요")
        return
    pose_frames = [f.resize((args.size, args.size)) for f in pose_frames]

    pipe = build_pipeline(use_ip_adapter=use_ip, device=device)

    neg_prompt = "blurry, bad anatomy, deformed hands, extra fingers, missing fingers, low quality, worst quality"

    out_frames = []
    for i, pose_frame in enumerate(pose_frames):
        print(f"Frame {i + 1}/{len(pose_frames)}...", end="\r", flush=True)
        img = run_inference(
            pipe=pipe,
            pose_frame=pose_frame,
            reference=reference,
            prompt=args.prompt,
            neg_prompt=neg_prompt,
            steps=args.steps,
            seed=args.seed,
            controlnet_scale=args.controlnet_scale,
            ip_scale=args.ip_scale,
            use_ip_adapter=use_ip,
        )
        out_frames.append(np.array(img))

    print()

    if args.output:
        out_path = args.output
    else:
        stem = Path(args.pose_video).stem
        out_path = str(Path(args.pose_video).parent / f"realistic_{stem}.mp4")

    save_video(out_frames, out_path, fps)
    print(f"Saved -> {out_path}")


if __name__ == "__main__":
    main()
