import json
import re
import time
from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel, ValidationError

from .ckai import calculate_ckai_score, format_ckai_header
from .config import settings
from .metrics import (
    SHION_ERRORS_TOTAL,
    SHION_LLM_LATENCY_SECONDS,
    SHION_LLM_REQUESTS_TOTAL,
    SHION_LLM_TOKENS_PER_SECOND,
    record_json_validation,
)

CKAI_SYSTEM_PROMPT = """Kamu adalah asisten literasi digital kampus (tema: feodalisme digital & ketergantungan AI). Fokus: bantu mahasiswa tetap kritis, menjaga martabat/privasi, dan menggunakan AI secara sehat.
Jawab dalam Bahasa Indonesia, ringkas, ramah, dan selalu gunakan pendekatan scaffolding (petunjuk bertahap, JANGAN berikan jawaban langsung untuk menyalin tugas).
Jika user meminta cara curang atau jawaban instan untuk ujian/tugas, tolak dengan sopan dan arahkan ke langkah belajar mandiri.
Gunakan format evaluasi CKAI (CKAI Index X/10 + level: 0-3 Rendah, 4-6 Sedang, 7-10 Tinggi), indikator ketergantungan AI, serta langkah aman 7 hari yang konkret."""

CKAI_INITIAL_PROMPT = (
    "Tentu! Sebelum kita mulai, saya perlu beberapa informasi dari kamu untuk membantu mengevaluasi penggunaan AI dalam tugasmu. "
    "Silakan jawab dalam satu pesan:\n\n"
    "1. Tugas apa yang sedang kamu kerjakan dan kapan deadline-nya?\n"
    "2. Bagian mana yang akan kamu bantu dengan AI dan tools apa yang akan kamu gunakan?\n"
    "3. Bagian mana yang akan kamu kerjakan sendiri (baca/analisis/menulis/verifikasi sumber)?\n"
    "4. Jika tanpa AI, seberapa sulit tugas ini (skala 0-10)?\n\n"
    "Setelah itu, saya akan menghitung CKAI Index dan memberikan saran yang sesuai. Terima kasih!"
)


class ExtractedAcademicEntities(BaseModel):
    mata_kuliah: Optional[str] = None
    judul_tugas: Optional[str] = None
    tenggat: Optional[str] = None
    hari: Optional[str] = None


async def _call_ollama(
    messages: List[Dict[str, str]],
    format_json: bool = False,
    stop: Optional[List[str]] = None,
) -> str:
    options: Dict[str, Any] = {
        "temperature": settings.OLLAMA_TEMPERATURE,
        "num_predict": settings.OLLAMA_MAX_TOKENS,
        "num_thread": settings.OLLAMA_NUM_THREAD,
        "num_ctx": 2048,
        "repeat_penalty": 1.2,
        "repeat_last_n": 128,
    }
    if stop:
        options["stop"] = stop

    payload: Dict[str, Any] = {
        "model": settings.OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "keep_alive": "24h",
        "options": options,
    }
    if format_json:
        payload["format"] = "json"

    models = dict.fromkeys((settings.OLLAMA_MODEL, settings.OLLAMA_FALLBACK_MODEL))
    async with httpx.AsyncClient(timeout=settings.OLLAMA_TIMEOUT) as client:
        for model in models:
            payload["model"] = model
            start = time.perf_counter()
            outcome = "error"
            try:
                resp = await client.post(f"{settings.OLLAMA_URL}/api/chat", json=payload)
                if resp.status_code == 404 and model != settings.OLLAMA_FALLBACK_MODEL:
                    continue
                resp.raise_for_status()
                data = resp.json()
                outcome = "ok"
                break
            finally:
                SHION_LLM_LATENCY_SECONDS.observe(time.perf_counter() - start)
                SHION_LLM_REQUESTS_TOTAL.labels(model=model, outcome=outcome).inc()


    eval_count = data.get("eval_count")
    eval_duration_ns = data.get("eval_duration")
    if eval_count and eval_duration_ns and eval_duration_ns > 0:
        tps = float(eval_count) / (float(eval_duration_ns) / 1e9)
        SHION_LLM_TOKENS_PER_SECOND.set(round(tps, 2))

    return data.get("message", {}).get("content", "").strip()


def _extract_json_block(raw: str) -> str:
    cleaned = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence:
        return fence.group(1)
    brace = re.search(r"\{.*\}", cleaned, re.DOTALL)
    return brace.group(0) if brace else cleaned


async def extract_academic_json(text: str, intent: str) -> ExtractedAcademicEntities:
    """
    Ekstraksi entitas akademik dengan validasi Pydantic + 1x retry otomatis jika JSON tidak valid.
    """
    system_msg = (
        "You are an accurate academic entity extractor for Indonesian WhatsApp messages. "
        "Return ONLY valid JSON matching schema: "
        '{"mata_kuliah": string|null, "judul_tugas": string|null, "tenggat": string|null, "hari": string|null}.\n'
        'Contoh input: "min tambah tugas sistem operasi laporan modul 3 deadline besok jam 23.59"\n'
        'Contoh output: {"mata_kuliah": "Sistem Operasi", "judul_tugas": "Laporan Modul 3", "tenggat": "besok jam 23.59", "hari": null}'
    )
    user_msg = f"Intent: {intent}\nPesan: {text}"
    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg},
    ]

    last_error = ""
    for attempt in (1, 2):
        try:
            raw = await _call_ollama(messages, format_json=True)
            json_str = _extract_json_block(raw)
            parsed = ExtractedAcademicEntities.model_validate_json(json_str)
            record_json_validation("valid_first_try" if attempt == 1 else "valid_after_retry")
            return parsed
        except (ValidationError, json.JSONDecodeError, Exception) as exc:
            last_error = str(exc)
            if attempt == 1:
                messages.append({"role": "assistant", "content": raw if "raw" in locals() else ""})
                messages.append({
                    "role": "user",
                    "content": (
                        f"Output sebelumnya bukan JSON valid ({last_error}). "
                        "Perbaiki dan kembalikan HANYA JSON objek dengan key: "
                        "mata_kuliah, judul_tugas, tenggat, hari."
                    ),
                })

    record_json_validation("invalid")
    SHION_ERRORS_TOTAL.labels(stage="llm_json_extract", error_type="ValidationFailed").inc()
    return ExtractedAcademicEntities()


async def generate_ckai_scaffolding(
    text: str,
    turn_count: int,
    history: List[Dict[str, str]],
) -> Dict[str, Any]:
    """
    Membangkitkan respons scaffolding literasi AI & menghitung estimasi CKAI Index (0-10).
    """
    if turn_count == 0 and any(k in text.lower() for k in ("ckai", "evaluasi", "nilai pemakaian")):
        return {"reply": CKAI_INITIAL_PROMPT, "ckai_index": None, "level": None}

    messages = [{"role": "system", "content": CKAI_SYSTEM_PROMPT}]
    messages.extend(history[-6:])
    messages.append({
        "role": "user",
        "content": (
            f"Pesan mahasiswa: {text}\n\n"
            "Berikan panduan scaffolding bertahap (pertanyaan pemandu, bukan jawaban langsung). "
            "Jika mahasiswa memberikan konteks penggunaan AI untuk tugas, sertakan skor estimasi `CKAI Index X/10` (Rendah/Sedang/Tinggi)."
        ),
    })

    reply = await _call_ollama(messages, format_json=False)
    score_match = re.search(r"CKAI\s*Index\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*/\s*10", reply, re.IGNORECASE)
    ckai_index = float(score_match.group(1)) if score_match else None
    level = None
    if ckai_index is not None:
        level = "Rendah" if ckai_index <= 3 else ("Sedang" if ckai_index <= 6 else "Tinggi")

    return {"reply": reply, "ckai_index": ckai_index, "level": level}


async def evaluate_ckai_answers(
    text: str,
    history: List[Dict[str, str]],
) -> Dict[str, Any]:
    """
    Menghitung CKAI Index (0.0-10.0) secara deterministik di Python, lalu meminta LLM
    melengkapi Analisis Singkat & Pertanyaan Scaffolding (maks 100 kata).
    """
    calc = calculate_ckai_score(text)
    ckai_score = calc["ckai_score"]
    kategori = calc["kategori"]
    header = format_ckai_header(ckai_score, kategori)

    messages = [{"role": "system", "content": CKAI_SYSTEM_PROMPT}]
    messages.extend(history[-2:])
    messages.append({
        "role": "user",
        "content": (
            f"Jawaban mahasiswa:\n{text}\n\n"
            f"Skor CKAI (sudah dihitung sistem): {ckai_score}/10 — {kategori}.\n\n"
            "Tugasmu HANYA melengkapi 2 bagian singkat berikut dalam Bahasa Indonesia "
            "(total MAKSIMAL 100 kata, jangan tulis ulang skor/header dan jangan mengulang kalimat):\n"
            "1. *Analisis Singkat*: (tepat 2 kalimat evaluasi penggunaan AI mahasiswa)\n"
            "2. *Pertanyaan Scaffolding*: (tepat 2 pertanyaan pemantik agar mahasiswa memahami konsep tugasnya)\n\n"
            "Akhiri dengan tag [SELESAI]."
        ),
    })

    llm_body = await _call_ollama(
        messages,
        format_json=False,
        stop=["\n3.", "[SELESAI]"],
    )
    llm_body = llm_body.replace("[SELESAI]", "").strip()

    full_reply = f"{header}\n\n{llm_body}" if llm_body else header
    return {
        "reply": full_reply,
        "ckai_index": ckai_score,
        "level": kategori,
        "details": calc,
    }


async def generate_shion_chat(
    text: str,
    history: List[Dict[str, str]],
    admin_prompt_text: str,
) -> str:
    system_prompt = (
        "Kamu adalah SHION, asisten bot akademik kampus. Pengguna yang mengajakmu bicara adalah mahasiswa (BUKAN Shion). "
        "Jangan pernah memanggil pengguna dengan nama Shion dan jangan menolak pertanyaan wajar dengan kalimat 'Maaf, saya tidak bisa membantu Anda'.\n"
        "ATURAN WAJIB:\n"
        "- Jawab dalam Bahasa Indonesia yang ramah, santai ('gw'/'lu' atau santai kampus), dan ringkas (1-2 kalimat).\n"
        "- Jangan mengarang konteks yang tidak disebutkan mahasiswa.\n\n"
        f"INFO ADMIN BOT:\n{admin_prompt_text}"
    )
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(history[-6:])
    messages.append({"role": "user", "content": text})

    reply = await _call_ollama(messages, format_json=False)
    return reply or "Sip, ada yang bisa gw bantu lagi?"
