import asyncio
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

import test_buyer_proposals as fixtures
from app.models.listing import Listing
from app.models.proposal import Proposal
from app.models.proposal_acceptance import ProposalAcceptance


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1", "Requires local PostgreSQL"
)
class SellerProposalTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.BuyerProposalTests.asyncSetUp
    drop_schema = fixtures.BuyerProposalTests.drop_schema
    auth = fixtures.BuyerProposalTests.auth
    create = fixtures.BuyerProposalTests.create

    async def action(self, id, action="accept", key=None, user=None):
        return await self.client.post(
            f"/proposals/{id}/{action}",
            headers=self.auth(user or self.seller)
            | {"Idempotency-Key": str(key or uuid4())},
        )

    async def offer(self, **kw):
        response = await self.create(**kw)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    async def stock(self):
        async with self.engine.connect() as c:
            return (await c.execute(select(Listing.quantity, Listing.status))).one()

    async def test_accept_rechecks_other_offers_and_sells_at_zero(self):
        first = await self.offer()
        large = await self.offer(user=self.other)
        async with self.engine.begin() as c:
            from sqlalchemy import insert

            from app.models.user import User

            third = await c.scalar(
                insert(User).values(username="third").returning(User.id)
            )
        small = await self.offer(user=third, quantity=1)
        result = await self.action(first)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["status"], "accepted")
        self.assertEqual(await self.stock(), (1, "available"))
        async with self.engine.connect() as c:
            self.assertEqual(
                await c.scalar(select(Proposal.status).where(Proposal.id == large)),
                "outofstock",
            )
            self.assertEqual(
                await c.scalar(select(Proposal.status).where(Proposal.id == small)),
                "pending",
            )
        self.assertEqual((await self.action(small)).status_code, 200)
        self.assertEqual(await self.stock(), (0, "sold"))
        self.assertEqual((await self.create()).status_code, 404)

    async def test_same_key_concurrent_retry_and_different_payload_conflict(self):
        first = await self.offer(quantity=1)
        second = await self.offer(user=self.other, quantity=1)
        key = uuid4()
        a, b = await asyncio.gather(
            self.action(first, key=key), self.action(first, key=key)
        )
        self.assertEqual(a.status_code, 200, a.text)
        self.assertEqual(a.json(), b.json())
        self.assertEqual(await self.stock(), (2, "available"))
        self.assertEqual((await self.action(second, key=key)).status_code, 409)
        self.assertEqual((await self.action(first)).status_code, 409)

    async def test_two_accepts_cannot_oversell(self):
        a = await self.offer()
        b = await self.offer(user=self.other)
        results = await asyncio.gather(self.action(a), self.action(b))
        self.assertEqual(sorted(x.status_code for x in results), [200, 409])
        self.assertEqual(await self.stock(), (1, "available"))

    async def test_reject_is_retryable_without_stock_change(self):
        id = await self.offer()
        a = await self.action(id, "reject")
        b = await self.action(id, "reject")
        self.assertEqual(a.status_code, 200, a.text)
        self.assertEqual(a.json(), b.json())
        self.assertEqual(a.json()["status"], "rejected")
        self.assertEqual(await self.stock(), (3, "available"))
        self.assertEqual((await self.action(id)).status_code, 409)

    async def test_auth_validation_and_terminal_states(self):
        id = await self.offer()
        for action in ("accept", "reject"):
            url = f"/proposals/{id}/{action}"
            self.assertEqual((await self.client.post(url)).status_code, 401)
            self.assertEqual(
                (await self.action(id, action, user=self.buyer)).status_code, 404
            )
            self.assertEqual((await self.action(str(uuid4()), action)).status_code, 404)
        self.assertEqual(
            (
                await self.client.post(
                    f"/proposals/{id}/accept", headers=self.auth(self.seller)
                )
            ).status_code,
            422,
        )
        for status in ("withdrawn", "outofstock", "accepted"):
            async with self.engine.begin() as c:
                await c.execute(update(Proposal).values(status=status))
            for action in ("accept", "reject"):
                self.assertEqual((await self.action(id, action)).status_code, 409)
        self.assertEqual(await self.stock(), (3, "available"))

    async def test_unavailable_listing_and_insufficient_stock_roll_back_receipt(self):
        id = await self.offer()
        key = uuid4()
        for changes in ({"quantity": 1}, {"status": "hidden"}, {"status": "sold"}):
            async with self.engine.begin() as c:
                await c.execute(update(Listing).values(quantity=3, status="available"))
                await c.execute(update(Listing).values(**changes))
            self.assertEqual((await self.action(id, key=key)).status_code, 409)
        async with self.engine.begin() as c:
            self.assertEqual(
                await c.scalar(select(func.count()).select_from(ProposalAcceptance)), 0
            )
            await c.execute(update(Listing).values(status="available"))
        self.assertEqual((await self.action(id, key=key)).status_code, 200)

    async def test_commit_failure_rolls_back_all_changes(self):
        id = await self.offer()
        key = uuid4()
        with patch.object(
            AsyncSession, "commit", side_effect=RuntimeError("injected failure")
        ):
            with self.assertRaises(RuntimeError):
                await self.action(id, key=key)
        self.assertEqual(await self.stock(), (3, "available"))
        async with self.engine.connect() as c:
            self.assertEqual(await c.scalar(select(Proposal.status)), "pending")
            self.assertEqual(
                await c.scalar(select(func.count()).select_from(ProposalAcceptance)), 0
            )
        self.assertEqual((await self.action(id, key=key)).status_code, 200)

    async def test_accept_races_with_creation_and_withdrawal(self):
        id = await self.offer(quantity=3)
        accepted, created = await asyncio.gather(
            self.action(id), self.create(user=self.other)
        )
        self.assertEqual(accepted.status_code, 200, accepted.text)
        self.assertIn(created.status_code, [201, 404])
        if created.status_code == 201:
            async with self.engine.connect() as c:
                self.assertEqual(
                    await c.scalar(
                        select(Proposal.status).where(
                            Proposal.id == created.json()["id"]
                        )
                    ),
                    "outofstock",
                )
        self.assertEqual(await self.stock(), (0, "sold"))

    async def test_accept_withdraw_race_has_one_terminal_winner(self):
        id = await self.offer()
        accept, withdraw = await asyncio.gather(
            self.action(id),
            self.client.post(f"/proposals/{id}/withdraw", headers=self.auth()),
        )
        self.assertEqual(sorted([accept.status_code, withdraw.status_code]), [200, 409])
        async with self.engine.connect() as c:
            status = await c.scalar(select(Proposal.status))
        self.assertEqual(
            await self.stock(),
            (1, "available") if status == "accepted" else (3, "available"),
        )
