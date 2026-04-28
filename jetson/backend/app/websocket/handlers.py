import base64
import logging

from app.services.mock_translation import (
    mock_audio_to_text,
    mock_keypoints_to_speech,
    mock_speech_to_sign,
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
SIGN_TO_SPEECH_RESULT_KEYS = ("glosses", "korean", "audio_bytes")
SPEECH_TO_SIGN_RESULT_KEYS = ("korean", "glosses", "gloss_str", "keypoint_sequence")
INVALID_SIGN_TO_SPEECH_RESULT_MESSAGE = "invalid sign_to_speech result payload"
INVALID_SPEECH_TO_SIGN_RESULT_MESSAGE = "invalid speech_to_sign result payload"
SUPPORTED_HEARING_AUDIO_FORMATS = {"webm", "wav"}


async def handle_hearing_message(data: dict) -> None:
    msg_type = data.get("type")

    if msg_type == "ping":
        websocket = manager.hearing
        if websocket is not None:
            await websocket.send_json({"type": "pong"})
        return

    if msg_type == "hearing_text":
        await handle_hearing_text(data)
        return

    if msg_type == "hearing_audio":
        await handle_hearing_audio(data)
        return

    await manager.send_error("hearing", f"unknown message type: {msg_type}")


async def handle_signer_message(data: dict) -> None:
    msg_type = data.get("type")

    if msg_type == "ping":
        websocket = manager.signer
        if websocket is not None:
            await websocket.send_json({"type": "pong"})
        return

    if msg_type == "signer_keypoints":
        await handle_signer_keypoints(data)
        return

    await manager.send_error("signer", f"unknown message type: {msg_type}")


async def handle_hearing_text(data: dict) -> None:
    korean = data.get("text", "")
    error = validate_hearing_text_payload(korean)
    if error is not None:
        logger.warning("Rejected hearing_text payload: %s", error)
        await manager.send_error("hearing", error)
        return

    korean = korean.strip()
    logger.info("Received hearing_text payload")
    await manager.send_processing("hearing", "speech_to_sign")

    try:
        result = await mock_speech_to_sign(korean)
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


async def handle_hearing_audio(data: dict) -> None:
    audio_base64 = data.get("audio_base64", "")
    audio_format = data.get("format")
    error = validate_hearing_audio_payload(audio_base64, audio_format)
    if error is not None:
        logger.warning("Rejected hearing_audio payload: %s", error)
        await manager.send_error("hearing", error)
        return

    audio_format = audio_format.strip().lower()
    logger.info("Received hearing_audio payload with format=%s", audio_format)
    await manager.send_processing("hearing", "speech_to_sign")

    try:
        korean = await mock_audio_to_text(audio_base64, audio_format)
        result = await mock_speech_to_sign(korean)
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


async def handle_signer_keypoints(data: dict) -> None:
    frames = data.get("frames", [])
    error = validate_signer_frames(frames)
    if error is not None:
        logger.warning("Rejected signer_keypoints payload: %s", error)
        await manager.send_error("signer", error)
        return

    logger.info("Received signer_keypoints payload with %d frame(s)", len(frames))
    await manager.send_processing("signer", "sign_to_speech")

    try:
        result = await mock_keypoints_to_speech(frames)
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


async def send_sign_to_speech_result(result: dict) -> bool:
    payload = normalize_sign_to_speech_result(result)
    audio_bytes = payload["audio_bytes"]
    audio_base64 = base64.b64encode(audio_bytes).decode("ascii")
    return await manager.send_to_peer(
        "signer",
        {
            "type": "sign_to_speech_result",
            "source": "signer",
            "glosses": payload["glosses"],
            "korean": payload["korean"],
            "audio": {
                "format": "mp3",
                "encoding": "base64",
                "content_type": "audio/mpeg",
                "byte_length": len(audio_bytes),
                "data": audio_base64,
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

    keypoint_sequence = result["keypoint_sequence"]
    if not isinstance(keypoint_sequence, list) or not keypoint_sequence:
        raise ValueError("'keypoint_sequence' must be a non-empty list")

    for index, frame in enumerate(keypoint_sequence):
        error = validate_keypoint_sequence_frame(frame, index)
        if error is not None:
            raise ValueError(error)

    return {
        "korean": korean.strip(),
        "glosses": [gloss.strip() for gloss in glosses],
        "gloss_str": gloss_str.strip(),
        "keypoint_sequence": keypoint_sequence,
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

    audio_bytes = result["audio_bytes"]
    if not isinstance(audio_bytes, bytes) or not audio_bytes:
        raise ValueError("'audio_bytes' must be non-empty bytes")

    return {
        "glosses": [gloss.strip() for gloss in glosses],
        "korean": korean.strip(),
        "audio_bytes": audio_bytes,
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
