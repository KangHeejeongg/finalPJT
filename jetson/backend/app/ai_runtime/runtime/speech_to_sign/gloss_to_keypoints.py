from __future__ import annotations

import json
from pathlib import Path
from typing import Any


DEFAULT_DUMMY_FILENAME = "sentence-example.json"
FALLBACK_DUMMY_FILENAMES = (
    "감사합니다__8311e7f7e1.json",
    "sample_signer_keypoints.json",
)

# 현재는 /speech-to-sign/text/keypoints 요청마다 무조건
# 3D/sen/sentence-example.json 파일 내용을 그대로 반환한다.
#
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

        docs_dir = parent / "docs"
        for name in FALLBACK_DUMMY_FILENAMES:
            fallback = docs_dir / name
            if fallback.exists():
                return fallback
    return None


def _load_payload(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"Keypoint payload must be an object: {path}")
    return payload


def load_dummy_keypoint_payload(path: Path | None = None) -> dict[str, Any]:
    dummy_path = path or _find_default_dummy_path()
    if dummy_path is None:
        raise FileNotFoundError(f"{DEFAULT_DUMMY_FILENAME} was not found under 3D/sen")
    return _load_payload(dummy_path)


def glosses_to_keypoint_payload(glosses: list[str]) -> dict[str, Any]:
    _ = glosses
    return load_dummy_keypoint_payload()
