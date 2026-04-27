from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.websocket.handlers import handle_deaf_message, handle_hearing_message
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


"""농인 client 입구"""
@router.websocket("/deaf")
async def deaf_socket(websocket: WebSocket) -> None:
    await manager.connect("deaf", websocket)
    try:
        while True:
            data = await websocket.receive_json()
            await handle_deaf_message(data)
    except WebSocketDisconnect:
        await manager.disconnect("deaf", websocket)
