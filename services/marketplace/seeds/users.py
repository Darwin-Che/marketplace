"""Import demo users with `python -m seeds.users`."""

import secrets
import string
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db.session import create_session_factory
from app.models.seed_credential import SeedCredential
from app.models.user import User
from seeds.cli import ImportResult, run_cli
from seeds.fixtures import Fixture, UserFixture, read_fixtures

DEFAULT_SOURCE = Path(__file__).with_name("data") / "users"


def read_users(source: Path) -> list[Fixture[UserFixture]]:
    fixtures = read_fixtures(source, UserFixture)
    names = {}
    for fixture in fixtures:
        if fixture.data.username in names:
            raise ValueError(
                f"{fixture.path}: duplicate username {fixture.data.username!r}, also in {names[fixture.data.username]}."
            )
        names[fixture.data.username] = fixture.path
    return fixtures


async def seed_users(
    engine: AsyncEngine, fixtures: list[Fixture[UserFixture]]
) -> ImportResult:
    result = ImportResult()
    sessions = create_session_factory(engine)
    async with sessions() as session, session.begin():
        existing = (
            await session.scalars(
                select(User).where(
                    or_(
                        User.id.in_([fixture.data.id for fixture in fixtures]),
                        User.username.in_(
                            [fixture.data.username for fixture in fixtures]
                        ),
                    )
                )
            )
        ).all()
        by_id = {user.id: user for user in existing}
        by_name = {user.username: user for user in existing}
        for fixture in fixtures:
            user = fixture.data
            owner = by_name.get(user.username)
            if owner is not None and owner.id != user.id:
                raise ValueError(
                    f"{fixture.path}: username {user.username!r} belongs to another user ID; existing IDs will not be reassigned."
                )
        for fixture in fixtures:
            data = fixture.data
            user = by_id.get(data.id)
            if user is None:
                session.add(User(id=data.id, username=data.username))
                result.inserted += 1
            elif user.username != data.username:
                user.username = data.username
                result.updated += 1
            else:
                result.unchanged += 1
        await session.flush()
        # Rotate every selected user's passcode on each seed run. Do not print
        # passcodes: developers read or edit them through database access.
        if fixtures:
            credentials = insert(SeedCredential).values(
                [
                    {
                        "user_id": fixture.data.id,
                        "passcode": "".join(
                            secrets.choice(string.ascii_lowercase) for _ in range(6)
                        ),
                    }
                    for fixture in fixtures
                ]
            )
            await session.execute(
                credentials.on_conflict_do_update(
                    index_elements=[SeedCredential.user_id],
                    set_={"passcode": credentials.excluded.passcode},
                )
            )
    return result


if __name__ == "__main__":
    run_cli("users", DEFAULT_SOURCE, read_users, seed_users)
