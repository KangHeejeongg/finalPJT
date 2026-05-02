import logging

from fastapi import FastAPI

from app.ai_runtime.state import get_ai_runtime_state
from app.services.translation_service import (
    run_sign_to_speech,
    run_speech_to_sign_audio,
    run_speech_to_sign_text,
)
from app.websocket.manager import manager

logger = logging.getLogger(__name__)

FRAME_REQUIRED_KEYS = (
    "poseLandmarks",
    "leftHandLandmarks",
    "rightHandLandmarks",
    "faceLandmarks",
    "videoWidth",
    "videoHeight",
)

LANDMARK_REQUIRED_KEYS = ("x", "y", "z", "visibility")
SIGN_TO_SPEECH_RESULT_KEYS = ("glosses", "korean", "audio_url")
SPEECH_TO_SIGN_RESULT_KEYS = (
    "korean",
    "glosses",
    "gloss_str",
    "keypoint_url",
    "keypoint_path",
    "keypoint_payload",
    "resolved_glosses",
    "missing_glosses",
    "coverage",
    "timings",
)
INVALID_SIGN_TO_SPEECH_RESULT_MESSAGE = "invalid sign_to_speech result payload"
INVALID_SPEECH_TO_SIGN_RESULT_MESSAGE = "invalid speech_to_sign result payload"
SUPPORTED_HEARING_AUDIO_FORMATS = {"webm", "wav"}


"""
- 청인 message 핸들러
- app: app.state 에 있는 공용 AI Runtime 사용하기 위함
- data: json data
"""
async def handle_hearing_message(app: FastAPI, data: dict) -> None:

    # message type 조회
    msg_type = data.get("type")

    # 간단한 health check 용 message 처리 
    if msg_type == "ping":

        # 청인 쪽 현재 연결에 pong message 응답 
        websocket = manager.hearing
        if websocket is not None:
            await websocket.send_json({"type": "pong"})
        return

    # 청인이 text 를 보낸 경우 실제 speech-to-sign 흐름으로 넘김
    if msg_type == "hearing_text":
        await handle_hearing_text(app, data)
        return

    # 청인이 음성을 보낸 경우 처리
    if msg_type == "hearing_audio":
        await handle_hearing_audio(app, data)
        return

    # 미지원 타입 에러
    await manager.send_error("hearing", f"unknown message type: {msg_type}")


"""
- 농인 message handler
- 구조는 청인 message handler 와 동일
"""
async def handle_signer_message(app: FastAPI, data: dict) -> None:
    msg_type = data.get("type")

    if msg_type == "ping":
        websocket = manager.signer
        if websocket is not None:
            await websocket.send_json({"type": "pong"})
        return

    # 실제 sign-to-speech 파이프라인 진입
    if msg_type == "signer_keypoints":
        await handle_signer_keypoints(app, data)
        return

    # 미지원 타입 에러
    await manager.send_error("signer", f"unknown message type: {msg_type}")

"""
- 청인이 text 보냈을 때 실제 업무 처리 함수
"""
async def handle_hearing_text(app: FastAPI, data: dict) -> None:

    # app.state.ai_runtime 객체 꺼냄
    runtime_state = get_ai_runtime_state(app)

    # 입력 text 추출
    korean = data.get("text", "")

    # 유효성 검사
    error = validate_hearing_text_payload(korean)

    # 잘못된 payload 일 경우 즉시 종료
    if error is not None:
        logger.warning("Rejected hearing_text payload: %s", error)
        await manager.send_error("hearing", error)
        return

    # 공백 정리
    korean = korean.strip()

    # logging
    logger.info("Received hearing_text payload")

    # client 에게 speech to sign 처리중이라고 알림
    await manager.send_processing("hearing", "speech_to_sign")

    try:
        _ = runtime_state.speech_to_sign
        result = await run_speech_to_sign_text(app, korean)
    except Exception:
        # 파이프라인 실패시 hearing 쪽 에러 전송
        logger.exception("speech_to_sign pipeline failed")
        await manager.send_error("hearing", "speech_to_sign pipeline failed")
        return

    try:
        # 결과를 정규화 한 뒤 peer 에게 보내는 단계
        delivered = await send_speech_to_sign_result(result)
    except ValueError as exc:
        logger.warning("Rejected speech_to_sign result payload: %s", exc)
        await manager.send_error("hearing", INVALID_SPEECH_TO_SIGN_RESULT_MESSAGE)
        return

    # signer 가 연결 안되어 있으면 peer 전달 실패 로그만 남김
    if not delivered:
        logger.info("speech_to_sign result not delivered because signer peer is unavailable")

"""
- 청인이 음성 보냈을 때 실제 업무 처리 함수
"""
async def handle_hearing_audio(app: FastAPI, data: dict) -> None:
    runtime_state = get_ai_runtime_state(app)

    # 오디오 데이터 추출
    audio_base64 = data.get("audio_base64", "")
    
    # 포멧 추출
    audio_format = data.get("format")
    
    # 유효성 검사
    error = validate_hearing_audio_payload(audio_base64, audio_format)
    if error is not None:
        logger.warning("Rejected hearing_audio payload: %s", error)
        await manager.send_error("hearing", error)
        return

    # format normalize
    audio_format = audio_format.strip().lower()
    logger.info("Received hearing_audio payload with format=%s", audio_format)

    # 처리 중 알림
    await manager.send_processing("hearing", "speech_to_sign")

    try:
        _ = runtime_state.speech_to_sign
        result = await run_speech_to_sign_audio(app, audio_base64, audio_format)
    except Exception:
        logger.exception("speech_to_sign pipeline failed")
        await manager.send_error("hearing", "speech_to_sign pipeline failed")
        return

    try:
        delivered = await send_speech_to_sign_result(result)
    except ValueError as exc:
        logger.warning("Rejected speech_to_sign result payload: %s", exc)
        await manager.send_error("hearing", INVALID_SPEECH_TO_SIGN_RESULT_MESSAGE)
        return

    if not delivered:
        logger.info("speech_to_sign result not delivered because signer peer is unavailable")

"""
- 농인 keypoint 처리 
"""
async def handle_signer_keypoints(app: FastAPI, data: dict) -> None:
    runtime_state = get_ai_runtime_state(app)

    # frame 목록 읽기
    frames = data.get("frames", [])

    # 농인 데이터 전체 검증
    error = validate_signer_frames(frames)
    if error is not None:
        logger.warning("Rejected signer_keypoints payload: %s", error)
        await manager.send_error("signer", error)
        return

    # loggin + 처리중 알림
    logger.info("Received signer_keypoints payload with %d frame(s)", len(frames))
    await manager.send_processing("signer", "sign_to_speech")

    try:
        _ = runtime_state.sign_to_speech
        result = await run_sign_to_speech(app, frames)
    except Exception:
        logger.exception("sign_to_speech pipeline failed")
        await manager.send_error("signer", "sign_to_speech pipeline failed")
        return

    try:
        delivered = await send_sign_to_speech_result(result)
    except ValueError as exc:
        logger.warning("Rejected sign_to_speech result payload: %s", exc)
        await manager.send_error("signer", INVALID_SIGN_TO_SPEECH_RESULT_MESSAGE)
        return

    if not delivered:
        logger.info("sign_to_speech result not delivered because hearing peer is unavailable")

"""
- speech2sign 결과를 농인에게 보내는 함수
"""
async def send_speech_to_sign_result(result: dict) -> bool:
    payload = normalize_speech_to_sign_result(result)
    return await manager.send_to_peer(
        "hearing",
        {
            "type": "speech_to_sign_result",
            "source": "hearing",
            **payload,
        },
    )

"""
- sign2speech 결과를 청인에게 보내는 함수
"""
async def send_sign_to_speech_result(result: dict) -> bool:
    payload = normalize_sign_to_speech_result(result)
    return await manager.send_to_peer(
        "signer",
        {
            "type": "sign_to_speech_result",
            "source": "signer",
            "glosses": payload["glosses"],
            "korean": payload["korean"],
            "audio_url": payload["audio_url"],
            "audio": {
                "format": "mp3",
                "content_type": "audio/mpeg",
                "url": payload["audio_url"],
            },
        },
    )


def normalize_speech_to_sign_result(result: object) -> dict:
    if not isinstance(result, dict):
        raise ValueError("speech_to_sign result must be an object")

    for key in SPEECH_TO_SIGN_RESULT_KEYS:
        if key not in result:
            raise ValueError(f"speech_to_sign result is missing '{key}'")

    korean = result["korean"]
    if not isinstance(korean, str) or not korean.strip():
        raise ValueError("'korean' must be a non-empty string")

    glosses = result["glosses"]
    if not isinstance(glosses, list) or not glosses:
        raise ValueError("'glosses' must be a non-empty list")
    if not all(isinstance(gloss, str) and gloss.strip() for gloss in glosses):
        raise ValueError("'glosses' must contain non-empty strings")

    gloss_str = result["gloss_str"]
    if not isinstance(gloss_str, str) or not gloss_str.strip():
        raise ValueError("'gloss_str' must be a non-empty string")

    keypoint_url = result["keypoint_url"]
    if keypoint_url is not None and (not isinstance(keypoint_url, str) or not keypoint_url.strip()):
        raise ValueError("'keypoint_url' must be a non-empty string when provided")

    keypoint_path = result["keypoint_path"]
    if keypoint_path is not None and (not isinstance(keypoint_path, str) or not keypoint_path.strip()):
        raise ValueError("'keypoint_path' must be a non-empty string when provided")

    keypoint_payload = result["keypoint_payload"]
    if not isinstance(keypoint_payload, dict):
        raise ValueError("'keypoint_payload' must be an object")

    resolved_glosses = result["resolved_glosses"]
    if not isinstance(resolved_glosses, list):
        raise ValueError("'resolved_glosses' must be a list")
    if not all(isinstance(gloss, str) for gloss in resolved_glosses):
        raise ValueError("'resolved_glosses' must contain strings")

    missing_glosses = result["missing_glosses"]
    if not isinstance(missing_glosses, list):
        raise ValueError("'missing_glosses' must be a list")
    if not all(isinstance(gloss, str) for gloss in missing_glosses):
        raise ValueError("'missing_glosses' must contain strings")

    coverage = result["coverage"]
    if not isinstance(coverage, (int, float)):
        raise ValueError("'coverage' must be numeric")

    timings = result["timings"]
    if not isinstance(timings, dict):
        raise ValueError("'timings' must be an object")

    return {
        "korean": korean.strip(),
        "glosses": [gloss.strip() for gloss in glosses],
        "gloss_str": gloss_str.strip(),
        "keypoint_url": keypoint_url.strip() if isinstance(keypoint_url, str) else None,
        "keypoint_path": keypoint_path.strip() if isinstance(keypoint_path, str) else None,
        "keypoint_payload": keypoint_payload,
        "resolved_glosses": [gloss.strip() for gloss in resolved_glosses],
        "missing_glosses": [gloss.strip() for gloss in missing_glosses],
        "coverage": float(coverage),
        "timings": {str(key): float(value) for key, value in timings.items()},
    }


def normalize_sign_to_speech_result(result: object) -> dict:
    if not isinstance(result, dict):
        raise ValueError("sign_to_speech result must be an object")

    for key in SIGN_TO_SPEECH_RESULT_KEYS:
        if key not in result:
            raise ValueError(f"sign_to_speech result is missing '{key}'")

    glosses = result["glosses"]
    if not isinstance(glosses, list) or not glosses:
        raise ValueError("'glosses' must be a non-empty list")
    if not all(isinstance(gloss, str) and gloss.strip() for gloss in glosses):
        raise ValueError("'glosses' must contain non-empty strings")

    korean = result["korean"]
    if not isinstance(korean, str) or not korean.strip():
        raise ValueError("'korean' must be a non-empty string")

    audio_url = result["audio_url"]
    if audio_url is not None and (not isinstance(audio_url, str) or not audio_url.strip()):
        raise ValueError("'audio_url' must be a non-empty string when provided")

    return {
        "glosses": [gloss.strip() for gloss in glosses],
        "korean": korean.strip(),
        "audio_url": audio_url.strip() if isinstance(audio_url, str) else None,
    }


def validate_signer_frames(frames: object) -> str | None:
    if not isinstance(frames, list):
        return "'frames' must be a list"
    if not frames:
        return "'frames' must include at least one frame"

    for index, frame in enumerate(frames):
        error = validate_signer_frame(frame, index)
        if error is not None:
            return error
    return None


def validate_hearing_text_payload(text: object) -> str | None:
    if not isinstance(text, str) or not text.strip():
        return "'text' must be a non-empty string"
    return None


def validate_hearing_audio_payload(audio_base64: object, audio_format: object) -> str | None:
    if not isinstance(audio_base64, str) or not audio_base64.strip():
        return "'audio_base64' must be a non-empty string"

    if not isinstance(audio_format, str) or not audio_format.strip():
        return "'format' must be provided"

    normalized_format = audio_format.strip().lower()
    if normalized_format not in SUPPORTED_HEARING_AUDIO_FORMATS:
        allowed_formats = ", ".join(sorted(SUPPORTED_HEARING_AUDIO_FORMATS))
        return f"'format' must be one of: {allowed_formats}"

    return None


def validate_keypoint_sequence_frame(frame: object, index: int) -> str | None:
    if not isinstance(frame, dict):
        return f"keypoint_sequence[{index}] must be an object"

    required_keys = ("frame_index", "pose", "left_hand", "right_hand")
    for key in required_keys:
        if key not in frame:
            return f"keypoint_sequence[{index}] is missing '{key}'"

    if not isinstance(frame["frame_index"], int) or frame["frame_index"] < 0:
        return f"keypoint_sequence[{index}].frame_index must be a non-negative integer"

    for key in ("pose", "left_hand", "right_hand"):
        if not isinstance(frame[key], list):
            return f"keypoint_sequence[{index}].{key} must be a list"
        error = validate_xyz_points(frame[key], index, key)
        if error is not None:
            return error

    return None


def validate_xyz_points(points: list[object], frame_index: int, field_name: str) -> str | None:
    for point_index, point in enumerate(points):
        if not isinstance(point, dict):
            return f"keypoint_sequence[{frame_index}].{field_name}[{point_index}] must be an object"

        for key in ("x", "y", "z"):
            if key not in point:
                return f"keypoint_sequence[{frame_index}].{field_name}[{point_index}] is missing '{key}'"
            if not isinstance(point[key], (int, float)):
                return f"keypoint_sequence[{frame_index}].{field_name}[{point_index}].{key} must be numeric"

    return None


def validate_signer_frame(frame: object, index: int) -> str | None:
    if not isinstance(frame, dict):
        return f"frame[{index}] must be an object"

    for key in FRAME_REQUIRED_KEYS:
        if key not in frame:
            return f"frame[{index}] is missing '{key}'"

    for key in ("poseLandmarks", "leftHandLandmarks", "rightHandLandmarks", "faceLandmarks"):
        if not isinstance(frame[key], list):
            return f"frame[{index}].{key} must be a list"

    if not isinstance(frame["videoWidth"], int) or frame["videoWidth"] <= 0:
        return f"frame[{index}].videoWidth must be a positive integer"
    if not isinstance(frame["videoHeight"], int) or frame["videoHeight"] <= 0:
        return f"frame[{index}].videoHeight must be a positive integer"

    for key in ("poseLandmarks", "leftHandLandmarks", "rightHandLandmarks", "faceLandmarks"):
        error = validate_landmarks(frame[key], index, key)
        if error is not None:
            return error
    return None


def validate_landmarks(landmarks: list[object], frame_index: int, field_name: str) -> str | None:
    for landmark_index, landmark in enumerate(landmarks):
        if not isinstance(landmark, dict):
            return f"frame[{frame_index}].{field_name}[{landmark_index}] must be an object"

        for key in LANDMARK_REQUIRED_KEYS:
            if key not in landmark:
                return f"frame[{frame_index}].{field_name}[{landmark_index}] is missing '{key}'"
            if not isinstance(landmark[key], (int, float)):
                return f"frame[{frame_index}].{field_name}[{landmark_index}].{key} must be numeric"
    return None
