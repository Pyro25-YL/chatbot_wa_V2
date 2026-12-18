import os
import re
import signal
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

SHION_API_URL = os.getenv("SHION_API_URL", "http://shion-api:8000").rstrip("/")
HTML_PATH = Path(__file__).resolve().parent / "static" / "index.html"
_shutting_down = False


def _handle_signal(signum, _frame):
    global _shutting_down
    _shutting_down = True


signal.signal(signal.SIGTERM, _handle_signal)
signal.signal(signal.SIGINT, _handle_signal)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    global _shutting_down
    _shutting_down = True


app = FastAPI(title="SHION Chat Simulator", version="2.0.0", lifespan=lifespan)


class SimChatRequest(BaseModel):
    sender_number: str = Field(default="6281234567890")
    chat_id: str = Field(default="sim-session-1")
    text: str = Field(..., min_length=1, max_length=4000)


@app.get("/healthz")
def healthz():
    if _shutting_down:
        raise HTTPException(status_code=503, detail="shutting_down")
    return {"status": "ok", "service": "chat-simulator"}


@app.get("/readyz")
async def readyz():
    if _shutting_down:
        raise HTTPException(status_code=503, detail="shutting_down")
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{SHION_API_URL}/healthz")
            if r.status_code == 200:
                return {"status": "ready", "shion_api": "reachable"}
    except Exception:
        pass
    raise HTTPException(status_code=503, detail="shion_api_unreachable")


@app.get("/", response_class=HTMLResponse)
def index():
    return HTML_PATH.read_text(encoding="utf-8")


@app.post("/api/chat")
async def proxy_chat(req: SimChatRequest):
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{SHION_API_URL}/webhook/message",
                json={
                    "chat_id": req.chat_id,
                    "is_group": False,
                    "sender_number": req.sender_number,
                    "text": req.text,
                    "source": "chat-simulator",
                },
            )
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"shion-api error: {exc}") from exc

    latency_ms = round((time.perf_counter() - start) * 1000, 1)
    reply_text = data.get("reply") or (
        f"📎 File dikirim: {data['document'].get('file_name', 'rekap.xlsx')}"
        if data.get("document")
        else "(tidak ada balasan)"
    )
    ckai_match = re.search(r"CKAI\s*Index\s*[:\-]?\s*(\d+(?:\.\d+)?\s*/\s*10)", reply_text, re.IGNORECASE)

    return {
        "reply": reply_text,
        "intent": data.get("intent", "-"),
        "confidence": data.get("confidence"),
        "ckai_score": ckai_match.group(1) if ckai_match else None,
        "latency_ms": latency_ms,
    }


@app.get("/api/calendar")
async def proxy_calendar():
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(f"{SHION_API_URL}/calendar/all.ics")
        return Response(
            content=resp.text,
            media_type="text/calendar; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="jadwal_shion_all.ics"'},
        )
