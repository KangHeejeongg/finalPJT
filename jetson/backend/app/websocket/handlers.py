import base64

from app.services.mock_translation import (
    mock_audio_to_text,
    mock_keypoints_to_speech,
    mock_speech_to_sign,
)
from app.websocket.manager import manager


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
        audio_format = data.get("format", "webm")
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
        frames = data.get("frames", [])
        await manager.send_processing("signer", "sign_to_speech")
        result = await mock_keypoints_to_speech(frames)
        await send_sign_to_speech_result(result)
        return

    await manager.send_error("signer", f"unknown message type: {msg_type}")


async def send_sign_to_speech_result(result: dict) -> None:
    audio_bytes = result["audio_bytes"]
    audio_base64 = base64.b64encode(audio_bytes).decode("ascii")
    await manager.send_to_peer(
        "signer",
        {
            "type": "sign_to_speech_result",
            "source": "signer",
            "gloss": result["gloss"],
            "korean": result["korean"],
            "audio": {
                "format": "mp3",
                "encoding": "base64",
                "content_type": "audio/mpeg",
                "byte_length": len(audio_bytes),
                "data": audio_base64,
            },
        },
    )
