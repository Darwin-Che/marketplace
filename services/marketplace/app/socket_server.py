from http.cookies import SimpleCookie
from uuid import UUID

import socketio
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import current_user, get_auth_settings
from app.auth_tokens import SESSION_COOKIE
from app.models.user import User
from app.schemas.conversation import MessageResponse

sio = socketio.AsyncServer(async_mode="asgi")


@sio.event
async def connect(sid, environment, auth):
    cookies = SimpleCookie()  # cookies = { }

    cookies.load(
        environment.get("HTTP_COOKIE", "")
    )  # cookies = {   "mp_session": "abc123", "theme": "dark" ... }

    session_cookie = cookies.get(SESSION_COOKIE)  # get "mp_session"

    if not session_cookie:
        return False

    token = session_cookie.value
    app = environment["asgi.scope"]["app"]

    try:
        async with app.state.sessions() as session:
            user = await current_user(
                settings=get_auth_settings(),
                session=session,
                credentials=None,
                session_cookie=token,
            )
    except HTTPException:
        return False

    user_id = str(user.id)
    room = f"conversation:{user_id}"
    await sio.enter_room(sid, room)

    print(f"[SOCKET] Client connected to {sid}")
    print(f"[SOCKET] Authed user: {user_id}")
    print(f"[SOCKET] Client {sid} joined room {room}")


@sio.event
async def disconnect(sid, reason):
    print("[SOCKET] Client disconnected.")


async def broadcast_message(
    user_low_id: UUID,
    user_high_id: UUID,
    message: MessageResponse,
    *,
    session: AsyncSession,
):
    # Room membership can outlive a ban. Read both current statuses in one query.
    participants = (user_low_id, user_high_id)
    active_ids = set(
        await session.scalars(
            select(User.id).where(User.id.in_(participants), User.status == "active")
        )
    )
    payload = message.model_dump(mode="json")

    for user_id in participants:
        if user_id not in active_ids:
            continue
        await sio.emit(
            "message.created",
            payload,
            room=f"conversation:{user_id}",
        )
