import os

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import catalogue, locations, product_pages, search, stock

app = FastAPI(title="Cave Inventory", version="1")

cors_origins = [o for o in os.getenv("CORS_ORIGINS", "").split(",") if o]
if cors_origins:
    app.add_middleware(
        CORSMiddleware, allow_origins=cors_origins, allow_methods=["*"], allow_headers=["*"]
    )

api = APIRouter(prefix="/api/v1")


@api.get("/health")
def health():
    return {"status": "ok"}


for module in (catalogue, locations, stock, search, product_pages):
    api.include_router(module.router)

app.include_router(api)
