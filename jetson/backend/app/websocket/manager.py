from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self.hearing: WebSocket | None = None
        self.deaf: WebSocket | None = None

    async def connect(self, role: str, websocket: WebSocket) -> None:
        await websocket.accept()

        previous = self._get(role)
        if previous is not None:
            await self._safe_send(
                previous,
                {
                    "type": "error",
                    "message": f"{role} connection replaced by a new client",
                },
            )
            await self._safe_close(previous)

        self._set(role, websocket)
        await websocket.send_json({"type": "connected", "role": role})

        peer_role = self._peer_role(role)
        peer = self._get(peer_role)
        if peer is not None:
            await websocket.send_json({"type": "peer_connected", "role": peer_role})
            await self._safe_send(peer, {"type": "peer_connected", "role": role})

    async def disconnect(self, role: str, websocket: WebSocket) -> None:
        if self._get(role) is websocket:
            self._set(role, None)
            peer_role = self._peer_role(role)
            peer = self._get(peer_role)
            if peer is not None:
                await self._safe_send(peer, {"type": "peer_disconnected", "role": role})

    async def send_to_peer(self, sender_role: str, message: dict) -> bool:
        peer_role = self._peer_role(sender_role)
        peer = self._get(peer_role)
        sender = self._get(sender_role)

        if peer is None:
            if sender is not None:
                await self._safe_send(
                    sender,
                    {
                        "type": "peer_unavailable",
                        "target": peer_role,
                        "message": f"{peer_role} client is not connected",
                    },
                )
            return False

        await self._safe_send(peer, message)
        return True

    async def send_processing(
        self,
        role: str,
        request_id: str | None,
        pipeline: str,
    ) -> None:
        websocket = self._get(role)
        if websocket is not None:
            await self._safe_send(
                websocket,
                {
                    "type": "processing",
                    "request_id": request_id,
                    "pipeline": pipeline,
                },
            )

    async def send_error(
        self,
        role: str,
        request_id: str | None,
        message: str,
    ) -> None:
        websocket = self._get(role)
        if websocket is not None:
            await self._safe_send(
                websocket,
                {
                    "type": "error",
                    "request_id": request_id,
                    "message": message,
                },
            )

    def _get(self, role: str) -> WebSocket | None:
        if role == "hearing":
            return self.hearing
        if role == "deaf":
            return self.deaf
        raise ValueError(f"unknown role: {role}")

    def _set(self, role: str, websocket: WebSocket | None) -> None:
        if role == "hearing":
            self.hearing = websocket
            return
        if role == "deaf":
            self.deaf = websocket
            return
        raise ValueError(f"unknown role: {role}")

    @staticmethod
    def _peer_role(role: str) -> str:
        return "deaf" if role == "hearing" else "hearing"

    @staticmethod
    async def _safe_send(websocket: WebSocket, message: dict) -> None:
        try:
            await websocket.send_json(message)
        except RuntimeError:
            pass

    @staticmethod
    async def _safe_close(websocket: WebSocket) -> None:
        try:
            await websocket.close(code=1000)
        except RuntimeError:
            pass


manager = ConnectionManager()
