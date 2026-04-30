from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "sign-sentence-keypoints/v1"
DEFAULT_DUMMY_FILENAME = "sentence-example.json"

# TODO: 나중에 실제 keypoint 사전을 붙일 때는 gloss_to_video.py가
# 영상 clip을 찾는 방식과 동일하게 처리한다.
#
# 사용할 사전 파일:
#   data/derived/word_keypoint_db_generated.json
#
# 사전 형식:
# {
#   "hello": "D:/.../word_keypoint_clips_generated/hello.json",
#   "school": "D:/.../word_keypoint_clips_generated/school.json"
# }
# 각 대상 JSON은 sign-sentence-keypoints/v1 payload 형식을 따른다.
#
# 경로 해석은 gloss_to_video._resolve_clip_path()와 같은 방식으로 구현한다:
# 1. DB에 저장된 원본 경로의 Windows 백슬래시를 슬래시로 정규화한다.
# 2. 원본 경로 그대로 파일이 존재하는지 먼저 확인한다.
# 3. 없으면 파일명만 뽑아서 로컬 keypoint clip 디렉터리 아래에서 다시 찾는다.
#    예: GENERATED_WORD_KEYPOINT_CLIPS_DIR / candidate.name
# 4. 원본 경로에 "word_keypoint_clips_generated" 같은 알려진 디렉터리 segment가
#    포함되어 있으면, 그 뒤쪽 상대 경로를 현재 로컬 base dir 아래로 다시 붙인다.
# 5. 후보 경로를 대소문자 무시 기준으로 중복 제거하고, 실제 존재하는 첫 경로를 사용한다.
#
# 경로를 찾은 뒤 payload 처리 흐름:
# 1. 영상 DB와 동일하게 get_active_word_keypoint_db_path()로 사전 파일을 읽는다.
# 2. 각 gloss에 매핑된 JSON 경로를 keypoint용 _resolve_clip_path()로 찾는다.
# 3. 찾은 sign-sentence-keypoints/v1 JSON의 frames를 글로스 순서대로 이어붙인다.
# 4. 각 gloss마다 start_frame/end_frame을 가진 segment를 만든다.
# 5. keypoint 조회 결과를 기반으로 실제 resolved_glosses, missing_glosses,
#    coverage를 반환한다.


def _find_default_dummy_path() -> Path | None:
    current = Path(__file__).resolve()
    for parent in current.parents:
        candidate = parent / "3D" / "sen" / DEFAULT_DUMMY_FILENAME
        if candidate.exists():
            return candidate
    return None


def _empty_people() -> dict[str, Any]:
    return {
        "person_id": -1,
        "pose_keypoints_2d": [0.0] * 75,
        "pose_keypoints_3d": [0.0] * 100,
        "hand_left_keypoints_2d": [0.0] * 63,
        "hand_left_keypoints_3d": [0.0] * 84,
        "hand_right_keypoints_2d": [0.0] * 63,
        "hand_right_keypoints_3d": [0.0] * 84,
        "face_keypoints_2d": [0.0] * 210,
        "face_keypoints_3d": [0.0] * 280,
    }


def _fallback_payload(frame_count: int = 1) -> dict[str, Any]:
    frames = [
        {
            "version": 1.3,
            "camparam": {},
            "people": _empty_people(),
        }
        for _ in range(frame_count)
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "fps": 30,
        "frame_count": len(frames),
        "frames": frames,
        "segments": [],
        "stats": {
            "source_clip_count": 0,
            "generated_transition_count": 0,
            "output_frame_count": len(frames),
        },
    }


def _load_payload(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"Keypoint payload must be an object: {path}")
    return payload


def _with_dummy_metadata(payload: dict[str, Any], source: str) -> dict[str, Any]:
    result = copy.deepcopy(payload)
    frames = result.get("frames")
    if not isinstance(frames, list):
        frames = []
        result["frames"] = frames

    result["schema_version"] = result.get("schema_version") or SCHEMA_VERSION
    result["fps"] = result.get("fps") or 30
    result["frame_count"] = len(frames)

    stats = result.get("stats")
    if not isinstance(stats, dict):
        stats = {}
        result["stats"] = stats
    stats["dummy"] = True
    stats["source"] = source
    stats["output_frame_count"] = len(frames)

    if not isinstance(result.get("segments"), list):
        result["segments"] = []

    return result


def load_dummy_keypoint_payload(path: Path | None = None) -> dict[str, Any]:
    dummy_path = path or _find_default_dummy_path()
    if dummy_path is not None and dummy_path.exists():
        try:
            return _with_dummy_metadata(_load_payload(dummy_path), dummy_path.name)
        except Exception as exc:  # noqa: BLE001
            print(f"[gloss_to_keypoints] failed to load dummy payload: {exc}")

    return _with_dummy_metadata(_fallback_payload(), "generated-fallback")


def glosses_to_keypoint_payload(glosses: list[str]) -> dict[str, Any]:
    payload = load_dummy_keypoint_payload()
    payload["requested_glosses"] = list(glosses)
    return payload
    payload = load_dummy_keypoint_payload()
    payload["requested_glosses"] = list(glosses)
    return payload
