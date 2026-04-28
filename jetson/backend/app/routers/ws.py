from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import logging

from app.websocket.handlers import handle_hearing_message, handle_signer_message
from app.websocket.manager import manager

router = APIRouter()
logger = logging.getLogger(__name__)

"""청인 client 입구"""
@router.websocket("/hearing")
async def hearing_socket(websocket: WebSocket) -> None:
    await manager.connect("hearing", websocket)
    try:
        while True:
            try:
                data = await websocket.receive_json()
            except ValueError:
                await manager.send_error("hearing", "invalid JSON payload")
                continue

            try:
                await handle_hearing_message(data)
            except Exception:
                logger.exception("Unhandled hearing websocket error")
                await manager.send_error("hearing", "unexpected hearing websocket error")
    except WebSocketDisconnect:
        await manager.disconnect("hearing", websocket)


"""수어 사용자 client 입구"""
@router.websocket("/signer")
async def signer_socket(websocket: WebSocket) -> None:
    await manager.connect("signer", websocket)
    try:
        while True:
            try:
                data = await websocket.receive_json()
            except ValueError:
                await manager.send_error("signer", "invalid JSON payload")
                continue

            try:
                await handle_signer_message(data)
            except Exception:
                logger.exception("Unhandled signer websocket error")
                await manager.send_error("signer", "unexpected signer websocket error")
    except WebSocketDisconnect:
        await manager.disconnect("signer", websocket)
