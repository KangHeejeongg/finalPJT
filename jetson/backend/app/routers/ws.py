from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.websocket.handlers import handle_hearing_message, handle_signer_message
from app.websocket.manager import manager

router = APIRouter()

"""청인 client 입구"""
@router.websocket("/hearing")
async def hearing_socket(websocket: WebSocket) -> None:
    await manager.connect("hearing", websocket)
    try:
        while True:
            data = await websocket.receive_json()
            await handle_hearing_message(data)
    except WebSocketDisconnect:
        await manager.disconnect("hearing", websocket)


"""수어 사용자 client 입구"""
@router.websocket("/signer")
async def signer_socket(websocket: WebSocket) -> None:
    await manager.connect("signer", websocket)
    try:
        while True:
            data = await websocket.receive_json()
            await handle_signer_message(data)
    except WebSocketDisconnect:
        await manager.disconnect("signer", websocket)
