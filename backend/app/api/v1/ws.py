from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status

from app.core.database import SessionLocal
from app.core.deps import user_from_token
from app.services.ws_manager import manager

router = APIRouter()


@router.websocket("/ws/alerts")
async def alerts_socket(ws: WebSocket, token: str = Query(...)):
    """Live alert feed. Browsers cannot set headers on WebSockets, so the JWT is passed as ?token=."""
    with SessionLocal() as db:
        user = user_from_token(db, token)
    if user is None:
        await ws.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await manager.connect(ws)
    try:
        await ws.send_json({"type": "connected", "user": user.full_name})
        while True:
            await ws.receive_text()  # keep-alive pings from the client
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(ws)
