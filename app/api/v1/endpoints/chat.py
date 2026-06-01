import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.security import decode_token
from app.db.session import async_session, get_db
from app.models.chat import ChatRoom, ChatRoomMember, Message
from app.models.user import User
from app.schemas.chat import ChatRoomCreate, ChatRoomResponse, MessageResponse
from app.services.cache import cache_delete, cache_get, cache_set
from app.services.chat import manager

router = APIRouter(prefix="/chat", tags=["chat"])


async def _assert_membership(db: AsyncSession, room_id: uuid.UUID, user_id: uuid.UUID) -> None:
    result = await db.execute(
        select(ChatRoomMember).where(ChatRoomMember.room_id == room_id, ChatRoomMember.user_id == user_id)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member of this room")


@router.post("/rooms", response_model=ChatRoomResponse, status_code=status.HTTP_201_CREATED)
async def create_room(
    body: ChatRoomCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    room = ChatRoom(name=body.name, is_group=body.is_group)
    db.add(room)
    await db.flush()

    db.add(ChatRoomMember(room_id=room.id, user_id=current_user.id, role="admin"))
    for uid in body.member_ids:
        if uid != current_user.id:
            db.add(ChatRoomMember(room_id=room.id, user_id=uid))

    await db.commit()
    await db.refresh(room)
    await cache_delete(f"rooms:{current_user.id}")
    return room


@router.get("/rooms", response_model=list[ChatRoomResponse])
async def list_rooms(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cache_key = f"rooms:{current_user.id}"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    result = await db.execute(
        select(ChatRoom)
        .join(ChatRoomMember)
        .where(ChatRoomMember.user_id == current_user.id)
    )
    rooms = result.scalars().all()
    data = [ChatRoomResponse.model_validate(r).model_dump() for r in rooms]
    await cache_set(cache_key, data)
    return data


@router.get("/rooms/{room_id}/messages", response_model=list[MessageResponse])
async def get_messages(
    room_id: uuid.UUID,
    limit: int = Query(50, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await _assert_membership(db, room_id, current_user.id)

    cache_key = f"messages:{room_id}:{limit}:{offset}"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    result = await db.execute(
        select(Message)
        .where(Message.room_id == room_id)
        .order_by(Message.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    messages = result.scalars().all()
    data = [MessageResponse.model_validate(m).model_dump() for m in messages]
    await cache_set(cache_key, data, ttl=60)
    return data


@router.websocket("/ws/{room_id}")
async def websocket_chat(websocket: WebSocket, room_id: uuid.UUID):
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001)
        return
    payload = decode_token(token)
    if payload is None or payload.get("type") != "access":
        await websocket.close(code=4001)
        return

    user_id = uuid.UUID(payload["sub"])

    async with async_session() as db:
        result = await db.execute(
            select(ChatRoomMember).where(ChatRoomMember.room_id == room_id, ChatRoomMember.user_id == user_id)
        )
        if result.scalar_one_or_none() is None:
            await websocket.close(code=4003)
            return

    await manager.connect(room_id, websocket)
    try:
        while True:
            data = await websocket.receive_json()
            content = data.get("content", "").strip()
            if not content:
                continue

            async with async_session() as db:
                msg = Message(room_id=room_id, sender_id=user_id, content=content)
                db.add(msg)
                await db.commit()
                await db.refresh(msg)

            await manager.broadcast(room_id, {
                "id": str(msg.id),
                "room_id": str(room_id),
                "sender_id": str(user_id),
                "content": content,
                "created_at": msg.created_at.isoformat(),
            })
            await cache_delete(f"messages:{room_id}:50:0")
    except WebSocketDisconnect:
        manager.disconnect(room_id, websocket)
