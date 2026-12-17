from fastapi import APIRouter

from app.api.v1 import alerts, analytics, auth, transactions, ws

api_router = APIRouter()
for module in (auth, transactions, alerts, analytics, ws):
    api_router.include_router(module.router)
