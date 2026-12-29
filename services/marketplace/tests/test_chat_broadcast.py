from datetime import datetime, timezone
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.schemas.conversation import MessageResponse
from app.socket_server import broadcast_message, sio


class ChatBroadcastTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.a, self.b = sorted([uuid4(), uuid4()])
        self.message = MessageResponse(
            id=uuid4(),
            conversation_id=uuid4(),
            client_idem_id=uuid4(),
            sender_id=self.a,
            seq=1,
            body="Hello",
            sent_at=datetime.now(timezone.utc),
        )
        # Exercise the actual SQL predicate without touching development accounts.
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        self.db = self.enterContext(Session(engine))
        self.db.execute(text("CREATE TABLE users (id TEXT PRIMARY KEY, status TEXT)"))
        self.db.execute(
            text("INSERT INTO users VALUES (:id, 'active')"),
            [{"id": uid.hex} for uid in (self.a, self.b)],
        )
        self.session = AsyncMock()
        self.session.scalars.side_effect = self.db.scalars
        self.emit = self.enterContext(patch.object(sio, "emit", new_callable=AsyncMock))

    async def check_rooms(self, *expected):
        self.emit.reset_mock()
        self.session.scalars.reset_mock()
        await broadcast_message(self.a, self.b, self.message, session=self.session)
        self.session.scalars.assert_awaited_once()
        self.assertEqual(
            [c.kwargs["room"] for c in self.emit.await_args_list],
            [f"conversation:{uid}" for uid in expected],
        )

    async def test_ban_and_restore_without_reconnecting(self):
        await self.check_rooms(self.a, self.b)
        self.db.execute(
            text("UPDATE users SET status='banned' WHERE id=:id"), {"id": self.b.hex}
        )
        await self.check_rooms(self.a)
        self.db.execute(text("UPDATE users SET status='active'"))
        await self.check_rooms(self.a, self.b)

    async def test_banned_sender_and_missing_recipient(self):
        self.db.execute(
            text("UPDATE users SET status='banned' WHERE id=:id"), {"id": self.a.hex}
        )
        await self.check_rooms(self.b)
        self.db.execute(text("DELETE FROM users WHERE id=:id"), {"id": self.b.hex})
        await self.check_rooms()

    async def test_failed_lookup_never_broadcasts(self):
        self.session.scalars.side_effect = RuntimeError("lookup failed")
        with self.assertRaises(RuntimeError):
            await broadcast_message(self.a, self.b, self.message, session=self.session)
        self.emit.assert_not_awaited()
