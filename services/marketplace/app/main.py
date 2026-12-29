"""Application assembly and lifespan management."""

from contextlib import asynccontextmanager

import socketio
from fastapi import FastAPI

from app.api.routes.assets import router as assets_router
from app.api.routes.auth import router as auth_router
from app.api.routes.conversations import router as conversations_router
from app.api.routes.health import router as health_router
from app.api.routes.listings import router as listings_router
from app.api.routes.proposals import router as proposals_router
from app.api.routes.regions import router as regions_router
from app.api.routes.reports import router as reports_router
from app.api.routes.users import router as users_router
from app.db.session import create_database_engine, create_session_factory
from app.request_logging import RequestLatencyMiddleware
from app.socket_server import sio


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = create_database_engine()
    app.state.sessions = create_session_factory(engine)
    try:
        yield
    finally:
        await engine.dispose()


app = FastAPI(
    title="Marketplace API",
    description="The backend service for all Marketplace API endpoints.",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(RequestLatencyMiddleware)
app.include_router(health_router)
# The sign-in router owns /users/me, so it comes before /users/{user_id}.
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(assets_router)
app.include_router(listings_router)
app.include_router(regions_router)
app.include_router(reports_router)
app.include_router(proposals_router)
app.include_router(conversations_router)

# chatroom-websocket
socket_app = socketio.ASGIApp(sio, socketio_path=None)
app.mount("/conversations/socket.io", socket_app)
