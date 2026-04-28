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
INVALID_SIGN_TO_SPEECH_RESULT_MESSAGE = "invalid sign_to_speech result payload"
SUPPORTED_HEARING_AUDIO_FORMATS = {"webm", "wav"}


async def handle_hearing_message(data: dict) -> None:
    msg_type = data.get("type")

    if msg_type == "ping":
        websocket = manager.hearing
        if websocket is not None:
            await websocket.send_json({"type": "pong"})
        return

    if msg_type == "hearing_text":
        korean = data.get("text", "")
        await manager.send_processing("hearing", "speech_to_sign")
        result = await mock_speech_to_sign(korean)
        await manager.send_to_peer(
            "hearing",
            {
                "type": "speech_to_sign_result",
                "source": "hearing",
                **result,
            },
        )
        return

    if msg_type == "hearing_audio":
        audio_base64 = data.get("audio_base64", "")
        audio_format = data.get("format")
        error = validate_hearing_audio_payload(audio_base64, audio_format)
        if error is not None:
            logger.warning("Rejected hearing_audio payload: %s", error)
            await manager.send_error("hearing", error)
            return
        audio_format = audio_format.strip().lower()
        await manager.send_processing("hearing", "speech_to_sign")
        korean = await mock_audio_to_text(audio_base64, audio_format)
        result = await mock_speech_to_sign(korean)
        await manager.send_to_peer(
            "hearing",
            {
                "type": "speech_to_sign_result",
                "source": "hearing",
                **result,
            },
        )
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
