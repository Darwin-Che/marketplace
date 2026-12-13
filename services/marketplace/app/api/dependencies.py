"""Request-scoped database sessions and database error handling."""

import logging
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def get_session(request: Request):
    try:
        async with request.app.state.sessions() as session:
            yield session
    except SQLAlchemyError:
        logger.exception("Listing database request failed")
        raise HTTPException(status_code=503, detail="Database unavailable") from None


Session = Annotated[AsyncSession, Depends(get_session)]
