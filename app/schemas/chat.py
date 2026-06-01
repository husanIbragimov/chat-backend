import uuid
from datetime import datetime

from pydantic import BaseModel


class ChatRoomCreate(BaseModel):
    name: str
    is_group: bool = False
    member_ids: list[uuid.UUID] = []


class ChatRoomResponse(BaseModel):
    id: uuid.UUID
    name: str
    is_group: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class MessageResponse(BaseModel):
    id: uuid.UUID
    room_id: uuid.UUID
    sender_id: uuid.UUID
    content: str
    created_at: datetime

    model_config = {"from_attributes": True}


class WSMessage(BaseModel):
    content: str
