import re
import signal
import time
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

import httpx
from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from .akademik import generate_ics_calendar, handle_message_intent
from .config import settings
from .db import check_db_ready, get_group_settings, get_jadwal_for_kelas, pool
from .metrics import SHION_ERRORS_TOTAL, SHION_REQUEST_DURATION, SHION_REQUESTS_TOTAL
from .scheduler import create_scheduler

scheduler = create_scheduler()
_shutting_down = False


def _handle_shutdown_signal(signum, _frame) -> None:
    global _shutting_down
    print(f"[shion-api] Received signal {signum}. Initiating graceful shutdown...")
    _shutting_down = True


signal.signal(signal.SIGTERM, _handle_shutdown_signal)
signal.signal(signal.SIGINT, _handle_shutdown_signal)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await pool.open()
    scheduler.start()
    print("[shion-api] PostgreSQL pool opened & APScheduler started.")
    yield
    global _shutting_down
    _shutting_down = True
    scheduler.shutdown(wait=False)
    await pool.close()
    print("[shion-api] APScheduler stopped & PostgreSQL pool closed.")


app = FastAPI(title="SHION Akademik v2 API", version="2.0.0", lifespan=lifespan)


class WebhookMessageRequest(BaseModel):
    chat_id: str = Field(..., min_length=1)
    is_group: bool = False
    group_name: Optional[str] = None
    sender_jid: Optional[str] = None
    sender_number: Optional[str] = ""
    push_name: Optional[str] = ""
    text: str = Field(..., min_length=1, max_length=4000)
    is_tagged: bool = False
    is_reply_to_bot: bool = False
    mentioned_ids: List[str] = []
    source: str = "wa-gateway"


def _fallback_intent(text: str) -> str:
    low = text.lower()
    if any(k in low for k in ("tambah tugas", "catat tugas", "buat tugas", "tambah pr")):
        return "tambah_tugas"
    if any(k in low for k in ("jadwal", "jam berapa", "ruang mana", "kelas apa")):
        return "tanya_jadwal"
    if any(k in low for k in ("ckai", "jelasin", "ajarin", "bantu paham", "scaffolding", "evaluasi")):
        return "minta_bantuan_belajar"
    return "obrolan_lain"


async def classify_intent(text: str) -> Dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                f"{settings.INTENT_SERVICE_URL}/predict",
                json={"text": text},
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:
        SHION_ERRORS_TOTAL.labels(stage="intent_classify", error_type=type(exc).__name__).inc()
        return {"intent": _fallback_intent(text), "confidence": 0.5, "fallback": True}


@app.get("/healthz")
async def healthz():
    if _shutting_down:
        raise HTTPException(status_code=503, detail="shutting_down")
    return {"status": "ok", "service": "shion-api"}


@app.get("/readyz")
async def readyz():
    if _shutting_down:
        raise HTTPException(status_code=503, detail="shutting_down")
    try:
        db_ok = await check_db_ready()
        if not db_ok:
            raise HTTPException(status_code=503, detail="db_not_ready")
        return {"status": "ready", "db_connected": True}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"db_error: {exc}") from exc


@app.post("/webhook/message")
async def webhook_message(req: WebhookMessageRequest):
    start = time.perf_counter()
    clean = re.sub(r"^[.!/#]\s*", "", req.text.lower()).strip()

    # Di grup WA, hanya merespons jika di-tag, di-reply, pakai prefix, atau perintah khusus
    if req.is_group and req.source == "wa-gateway":
        has_prefix = bool(re.match(r"^[!./#]", req.text.strip()))
        is_special = clean.startswith(("set kelas", "unset kelas", "tagall", "totag"))
        if not (req.is_tagged or req.is_reply_to_bot or has_prefix or is_special):
            return {"ignored": True, "reason": "group_filter"}

    try:
        intent_res = await classify_intent(req.text)
        intent = intent_res.get("intent", "obrolan_lain")

        result = await handle_message_intent(req.model_dump(), intent)
        elapsed = time.perf_counter() - start

        SHION_REQUEST_DURATION.observe(elapsed)
        SHION_REQUESTS_TOTAL.labels(intent=intent, source=req.source, status="200").inc()

        return {
            "ok": True,
            "intent": intent,
            "confidence": intent_res.get("confidence"),
            **result,
        }
    except Exception as exc:
        SHION_ERRORS_TOTAL.labels(stage="webhook_message", error_type=type(exc).__name__).inc()
        SHION_REQUESTS_TOTAL.labels(intent="unknown", source=req.source, status="500").inc()
        raise HTTPException(status_code=500, detail=f"Processing error: {exc}") from exc


@app.get("/calendar/all.ics")
async def export_all_calendar_ics():
    rows = await get_jadwal_for_kelas()
    ics_text = generate_ics_calendar(rows, label="Semua-Kelas")
    return Response(
        content=ics_text,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="jadwal_shion_all.ics"'},
    )


@app.get("/calendar/{kelas_id}.ics")
async def export_kelas_calendar_ics(kelas_id: str):
    rows = await get_jadwal_for_kelas(kelas_id=kelas_id)
    label = rows[0]["nama_kelas"] if rows and rows[0].get("nama_kelas") else kelas_id
    ics_text = generate_ics_calendar(rows, label=label)
    return Response(
        content=ics_text,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="jadwal_{label}.ics"'},
    )


@app.get("/metrics")
async def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
