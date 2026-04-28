"""Generate sentence JSONs for comparing transition interpolation methods."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from sign_interpolator.composer import compose_sequence
    from sign_interpolator.schemas import ClipAsset, ComposeRequest, FrameData, VERSION
    from sign_interpolator.transition_selector import TransitionSelector
else:
    from .composer import compose_sequence
    from .schemas import ClipAsset, ComposeRequest, FrameData, VERSION
    from .transition_selector import TransitionSelector


METHODS = ("linear", "smoothstep", "hermite", "catmull_rom", "bezier")
DEFAULT_WORDS = ("1", "시간_10분", "해결")
THREE_D_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORD_ROOT = THREE_D_ROOT / "data" / "words"
DEFAULT_OUTPUT_ROOT = THREE_D_ROOT / "sen" / "interpolation-tests"


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _values(block: dict[str, Any], part_name: str) -> np.ndarray:
    values = block.get(part_name, {}).get("values")
    if not isinstance(values, list):
        raise ValueError(f"Missing keypoint values for part: {part_name}")
    return np.asarray(values, dtype=np.float32)


def _build_3d_frame_block(
    image_2d: np.ndarray,
    depth_hint: np.ndarray | None,
    explicit_3d: np.ndarray | None,
    image_space: dict[str, Any],
) -> np.ndarray:
    if explicit_3d is not None:
        return explicit_3d.astype(np.float32, copy=True)

    width = float(image_space.get("width") or 1920)
    height = float(image_space.get("height") or 1080)
    coordinate_scale = max(1.0, height)
    output = np.zeros((*image_2d.shape[:2], 4), dtype=np.float32)
    output[:, :, 0] = (image_2d[:, :, 0] - (width * 0.5)) / coordinate_scale
    output[:, :, 1] = (image_2d[:, :, 1] - (height * 0.5)) / coordinate_scale
    if depth_hint is not None:
        output[:, :, 2] = -depth_hint[:, :, 0]
        output[:, :, 3] = np.minimum(image_2d[:, :, 2], depth_hint[:, :, 1])
    else:
        output[:, :, 3] = image_2d[:, :, 2]
    return output


def _pick_3d_block(keypoints: dict[str, Any]) -> dict[str, Any] | None:
    for block_name in ("estimated_3d", "calibrated_3d"):
        block = keypoints.get(block_name)
        if isinstance(block, dict):
            return block
    return None


def load_word_json_clip(word_root: Path, word_id: str) -> ClipAsset:
    path = word_root / f"{word_id}.json"
    payload = _load_json(path)
    sample = payload.get("sample")
    if not isinstance(sample, dict):
        raise ValueError(f"Word JSON has no sample: {path}")

    keypoints = sample.get("keypoints") or {}
    image_2d = keypoints.get("image_2d")
    if not isinstance(image_2d, dict):
        raise ValueError(f"Word JSON has no image_2d keypoints: {path}")

    depth_hint = keypoints.get("depth_hint") if isinstance(keypoints.get("depth_hint"), dict) else None
    explicit_3d = _pick_3d_block(keypoints)
    image_space = (sample.get("spaces") or {}).get("image_2d") or {}

    pose_2d = _values(image_2d, "pose")
    left_2d = _values(image_2d, "left_hand")
    right_2d = _values(image_2d, "right_hand")
    face_2d = _values(image_2d, "face")

    arrays = {
        "pose_2d": pose_2d,
        "left_hand_2d": left_2d,
        "right_hand_2d": right_2d,
        "face_2d": face_2d,
        "pose_3d": _build_3d_frame_block(
            pose_2d,
            _values(depth_hint, "pose") if depth_hint else None,
            _values(explicit_3d, "pose") if explicit_3d else None,
            image_space,
        ),
        "left_hand_3d": _build_3d_frame_block(
            left_2d,
            _values(depth_hint, "left_hand") if depth_hint else None,
            _values(explicit_3d, "left_hand") if explicit_3d else None,
            image_space,
        ),
        "right_hand_3d": _build_3d_frame_block(
            right_2d,
            _values(depth_hint, "right_hand") if depth_hint else None,
            _values(explicit_3d, "right_hand") if explicit_3d else None,
            image_space,
        ),
        "face_3d": _build_3d_frame_block(
            face_2d,
            _values(depth_hint, "face") if depth_hint else None,
            _values(explicit_3d, "face") if explicit_3d else None,
            image_space,
        ),
    }
    frame_count = int(sample.get("segment", {}).get("frame_count") or pose_2d.shape[0])
    return ClipAsset(
        id=str(sample.get("sample_id") or payload.get("word") or word_id),
        label=str(payload.get("word") or word_id),
        fps=int(sample.get("segment", {}).get("fps") or 30),
        source="word",
        path=path,
        arrays=arrays,
        meta={
            "source": "word-json",
            "trim_start_frame": 0,
            "trim_end_frame": max(0, frame_count - 1),
        },
    )


def _flatten(array: np.ndarray) -> list[float]:
    return array.reshape(-1).astype(np.float32).tolist()


def _frame_list_from_arrays(arrays: dict[str, np.ndarray]) -> list[FrameData]:
    frame_count = next(iter(arrays.values())).shape[0]
    return [
        {
            "version": VERSION,
            "camparam": {},
            "people": {
                "person_id": -1,
                "pose_keypoints_2d": _flatten(arrays["pose_2d"][index]),
                "pose_keypoints_3d": _flatten(arrays["pose_3d"][index]),
                "hand_left_keypoints_2d": _flatten(arrays["left_hand_2d"][index]),
                "hand_left_keypoints_3d": _flatten(arrays["left_hand_3d"][index]),
                "hand_right_keypoints_2d": _flatten(arrays["right_hand_2d"][index]),
                "hand_right_keypoints_3d": _flatten(arrays["right_hand_3d"][index]),
                "face_keypoints_2d": _flatten(arrays["face_2d"][index]),
                "face_keypoints_3d": _flatten(arrays["face_3d"][index]),
            },
        }
        for index in range(frame_count)
    ]


def _dump_model(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if hasattr(value, "dict"):
        return value.dict()
    return value


def _summarize_method(method: str, frames: list[FrameData], segments: list[Any], stats: Any) -> dict[str, Any]:
    segment_dicts = [_dump_model(segment) for segment in segments]
    stats_dict = _dump_model(stats)
    transition_segments = [segment for segment in segment_dicts if segment.get("is_transition")]
    transition_frame_counts = [
        int(segment["end_frame"]) - int(segment["start_frame"]) + 1
        for segment in transition_segments
    ]
    qualities = [
        diagnostic.get("quality")
        for diagnostic in (stats_dict.get("transition_diagnostics") or [])
        if isinstance(diagnostic.get("quality"), dict)
    ]
    failed_qualities = [quality for quality in qualities if not quality.get("passed")]
    max_speed_ratio = max((float(quality.get("max_speed_ratio") or 0.0) for quality in qualities), default=0.0)
    terminal_discontinuity = max(
        (float(quality.get("terminal_discontinuity") or 0.0) for quality in qualities),
        default=0.0,
    )
    max_overshoot = max((float(quality.get("max_overshoot") or 0.0) for quality in qualities), default=0.0)
    bilateral_spread_increase = max(
        (float(quality.get("bilateral_spread_increase") or 0.0) for quality in qualities),
        default=0.0,
    )

    return {
        "method": method,
        "frame_count": len(frames),
        "transition_segment_count": len(transition_segments),
        "transition_frame_count_avg": (
            sum(transition_frame_counts) / len(transition_frame_counts)
            if transition_frame_counts
            else 0.0
        ),
        "transition_frame_count_max": max(transition_frame_counts, default=0),
        "max_speed_ratio": max_speed_ratio,
        "terminal_discontinuity": terminal_discontinuity,
        "has_overshoot": max_overshoot > 0.0,
        "max_overshoot": max_overshoot,
        "bilateral_spread_increase": bilateral_spread_increase,
        "transition_quality": qualities,
        "warnings": [
            "transition_quality_failed"
            for _quality in failed_qualities
        ],
    }


def run_comparison(args: argparse.Namespace) -> dict[str, Any]:
    test_dir = Path(args.output_root) / args.test_name
    report: dict[str, Any] = {
        "test_name": args.test_name,
        "word_ids": args.words,
        "target_fps": args.target_fps,
        "transition_frames": args.transition_frames,
        "methods": {},
        "failed_or_warning_methods": [],
    }

    for method in METHODS:
        request = ComposeRequest(
            word_ids=list(args.words),
            target_fps=args.target_fps,
            transition_policy="generated-only",
            transition_method=method,
            transition_frames=args.transition_frames,
            start_hold_frames=args.start_hold_frames,
            end_hold_frames=args.end_hold_frames,
        )
        arrays, segments, stats = compose_sequence(
            request,
            Path(args.word_root),
            TransitionSelector(max_entries=0),
            clip_loader=load_word_json_clip,
        )
        frames = _frame_list_from_arrays(arrays)
        sentence_payload = {
            "version": VERSION,
            "fps": args.target_fps,
            "frame_count": len(frames),
            "word_ids": list(args.words),
            "transition_method": method,
            "transition_frames": args.transition_frames,
            "frames": frames,
            "segments": [_dump_model(segment) for segment in segments],
            "stats": _dump_model(stats),
        }
        _write_json(test_dir / f"{method}.json", sentence_payload)
        summary = _summarize_method(method, frames, segments, stats)
        summary["viewer_url"] = f"/sentence.html?src=/sen/interpolation-tests/{args.test_name}/{method}.json"
        report["methods"][method] = summary
        if summary["warnings"]:
            report["failed_or_warning_methods"].append(method)

    _write_json(test_dir / "report.json", report)
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test-name", default="default")
    parser.add_argument("--words", nargs="+", default=list(DEFAULT_WORDS))
    parser.add_argument("--word-root", default=str(DEFAULT_WORD_ROOT))
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    parser.add_argument("--transition-frames", type=int, default=12)
    parser.add_argument("--target-fps", type=int, choices=[20, 24, 30], default=30)
    parser.add_argument("--start-hold-frames", type=int, default=3)
    parser.add_argument("--end-hold-frames", type=int, default=4)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = run_comparison(args)
    output_dir = Path(args.output_root) / args.test_name
    print(f"Wrote interpolation comparison to {output_dir}")
    print(f"Warning methods: {', '.join(report['failed_or_warning_methods']) or '-'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
