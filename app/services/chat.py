import uuid
from collections import defaultdict

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self.active: dict[uuid.UUID, list[WebSocket]] = defaultdict(list)

    async def connect(self, room_id: uuid.UUID, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active[room_id].append(websocket)

    def disconnect(self, room_id: uuid.UUID, websocket: WebSocket) -> None:
        self.active[room_id].remove(websocket)
        if not self.active[room_id]:
            del self.active[room_id]

    async def broadcast(self, room_id: uuid.UUID, data: dict) -> None:
        for ws in self.active.get(room_id, []):
            await ws.send_json(data)


manager = ConnectionManager()
