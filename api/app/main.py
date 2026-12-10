from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1 import auth, connectors, creators, feedback, ledger, outliers, scripts, seeds
from app.core.config import settings
from app.core.db import async_session_factory
from app.core.seed import seed_initial_data
from app.routers import heygen, pipeline, segments, styles


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with async_session_factory() as db:
        await seed_initial_data(db)
    yield


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_host_list)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(auth.router)
api_v1.include_router(creators.router)
api_v1.include_router(ledger.router)
api_v1.include_router(connectors.router)
api_v1.include_router(seeds.router)
api_v1.include_router(outliers.router)
api_v1.include_router(scripts.router)
api_v1.include_router(feedback.router)
api_v1.include_router(pipeline.router)
api_v1.include_router(styles.router)
api_v1.include_router(segments.router)
api_v1.include_router(heygen.router)
app.include_router(api_v1)
