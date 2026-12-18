import json
import re
from typing import Any, Dict, List, Optional
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from .config import settings

pool = AsyncConnectionPool(
    conninfo=settings.DATABASE_URL,
    min_size=1,
    max_size=10,
    open=False,
    kwargs={"row_factory": dict_row},
)


def normalize_phone(phone: Optional[str]) -> str:
    if not phone:
        return ""
    digits = re.sub(r"\D", "", str(phone))
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    return digits


def phone_matches(a: Optional[str], b: Optional[str]) -> bool:
    na, nb = normalize_phone(a), normalize_phone(b)
    if not na or not nb:
        return False
    return na == nb or na.endswith(nb[-10:]) or nb.endswith(na[-10:])


async def check_db_ready() -> bool:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT 1 AS ok")
            row = await cur.fetchone()
            return bool(row and row.get("ok") == 1)


# --- ROLE & ADMIN HELPERS (dari v1 lib/admin.js) ---
async def get_daftar_admin() -> List[Dict[str, Any]]:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT nama, no_hp FROM public.admin ORDER BY id ASC")
            return await cur.fetchall()


async def is_admin_user(phone: str) -> bool:
    admins = await get_daftar_admin()
    return any(phone_matches(phone, a["no_hp"]) for a in admins)


async def is_dosen_user(phone: str) -> bool:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT nama, no_hp FROM public.dosen")
            rows = await cur.fetchall()
            return any(phone_matches(phone, r["no_hp"]) for r in rows if r.get("no_hp"))


async def get_admin_angkatan_user(phone: str) -> Optional[Dict[str, Any]]:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT nama, no_hp, angkatan, max_grup FROM public.admin_angkatan")
            rows = await cur.fetchall()
            for r in rows:
                if phone_matches(phone, r["no_hp"]):
                    return r
            return None


async def is_pj_user(phone: str) -> bool:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT nama, wa FROM public.pj")
            rows = await cur.fetchall()
            return any(phone_matches(phone, r["wa"]) for r in rows if r.get("wa") and r["wa"] != "-")


async def get_admin_list_text() -> str:
    admins = await get_daftar_admin()
    if not admins:
        return "⚠️ Belum ada data admin di tabel database."
    lines = ["👥 *DAFTAR ADMIN BOT WA* 👥\n"]
    for adm in admins:
        clean = normalize_phone(adm["no_hp"])
        fmt08 = re.sub(r"^62", "0", clean)
        lines.append(f"- {adm['nama']}: Wa.me/{clean} ({fmt08})")
    return "\n".join(lines)


async def get_admin_prompt_text() -> str:
    admins = await get_daftar_admin()
    if not admins:
        return "- Hubungi Admin Utama"
    return "\n".join(f"- {a['nama']}: Wa.me/{normalize_phone(a['no_hp'])}" for a in admins)


# --- GROUP & KELAS ---
async def get_group_settings(chat_id: str) -> Optional[Dict[str, Any]]:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT * FROM public.kelas WHERE group_id_wa = %s LIMIT 1", (chat_id,))
            return await cur.fetchone()


async def set_group_kelas(chat_id: str, nama_kelas: str, admin_hp: Optional[str], angkatan: Optional[str]) -> Dict[str, Any]:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT * FROM public.kelas WHERE LOWER(nama_kelas) = LOWER(%s) LIMIT 1", (nama_kelas,))
            existing = await cur.fetchone()
            if existing:
                await cur.execute(
                    """UPDATE public.kelas
                       SET group_id_wa = %s,
                           onboarding_done = TRUE,
                           admin_angkatan_hp = COALESCE(%s, admin_angkatan_hp),
                           angkatan = COALESCE(%s, angkatan)
                       WHERE id = %s
                       RETURNING *""",
                    (chat_id, admin_hp, angkatan, existing["id"]),
                )
                return {"action": "updated", "kelas": await cur.fetchone()}
            await cur.execute(
                """INSERT INTO public.kelas (id, nama_kelas, group_id_wa, onboarding_done, admin_angkatan_hp, angkatan)
                   VALUES (gen_random_uuid(), %s, %s, TRUE, %s, %s)
                   RETURNING *""",
                (nama_kelas, chat_id, admin_hp, angkatan),
            )
            return {"action": "created", "kelas": await cur.fetchone()}


async def unset_group_kelas(chat_id: str) -> Optional[Dict[str, Any]]:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """UPDATE public.kelas
                   SET group_id_wa = NULL, onboarding_done = FALSE
                   WHERE group_id_wa = %s
                   RETURNING *""",
                (chat_id,),
            )
            return await cur.fetchone()


# --- JADWAL & TUGAS ---
async def get_jadwal_for_kelas(
    kelas_id: Optional[str] = None,
    hari: Optional[str] = None,
    matkul: Optional[str] = None,
) -> List[Dict[str, Any]]:
    clauses = []
    params: List[Any] = []
    if kelas_id:
        clauses.append("j.kelas_id = %s")
        params.append(kelas_id)
    if hari:
        clauses.append("LOWER(j.hari) = LOWER(%s)")
        params.append(hari)
    if matkul:
        clauses.append("LOWER(j.matkul) LIKE LOWER(%s)")
        params.append(f"%{matkul}%")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT j.*, k.nama_kelas, COALESCE(d.nama, j.dosen) AS nama_dosen
        FROM public.jadwal j
        LEFT JOIN public.kelas k ON j.kelas_id = k.id
        LEFT JOIN public.dosen d ON LOWER(TRIM(j.dosen)) = LOWER(TRIM(d.nama))
        {where_sql}
        ORDER BY j.hari ASC, j.jam_mulai ASC NULLS LAST
    """
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, params)
            return await cur.fetchall()


async def insert_tugas(kelas_id: Optional[str], nama_tugas: str, kode_matkul: Optional[str], deadline_dt) -> Dict[str, Any]:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """INSERT INTO public.tugas (kelas_id, nama_tugas, kode_matkul, deadline, is_done)
                   VALUES (%s, %s, %s, %s, FALSE)
                   RETURNING *""",
                (kelas_id, nama_tugas, kode_matkul, deadline_dt),
            )
            return await cur.fetchone()


async def list_tugas(kelas_id: Optional[str] = None) -> List[Dict[str, Any]]:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            if kelas_id:
                await cur.execute(
                    "SELECT * FROM public.tugas WHERE kelas_id = %s AND is_done = FALSE ORDER BY deadline ASC NULLS LAST",
                    (kelas_id,),
                )
            else:
                await cur.execute(
                    "SELECT * FROM public.tugas WHERE is_done = FALSE ORDER BY deadline ASC NULLS LAST"
                )
            return await cur.fetchall()


# --- CHAT HISTORY & CKAI ---
async def get_chat_history(session_id: str, limit: int = 10) -> List[Dict[str, str]]:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """SELECT role, content FROM (
                       SELECT role, content, created_at FROM public.chat_history
                       WHERE session_id = %s
                       ORDER BY created_at DESC LIMIT %s
                   ) sub ORDER BY created_at ASC""",
                (session_id, limit),
            )
            return await cur.fetchall()


async def save_chat_turn(session_id: str, role: str, content: str) -> None:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "INSERT INTO public.chat_history (session_id, role, content) VALUES (%s, %s, %s)",
                (session_id, role, content),
            )


async def ensure_ckai_schema() -> None:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "ALTER TABLE public.ckai_sessions ADD COLUMN IF NOT EXISTS status VARCHAR(30) DEFAULT 'idle'"
            )
            await cur.execute(
                "ALTER TABLE public.ckai_sessions ALTER COLUMN level TYPE VARCHAR(50)"
            )


async def get_active_ckai_session(session_id: str, ttl_minutes: int = 15) -> Optional[Dict[str, Any]]:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """SELECT * FROM public.ckai_sessions
                   WHERE session_id = %s
                     AND status = 'awaiting_answers'
                     AND updated_at > NOW() - (%s * INTERVAL '1 minute')
                   LIMIT 1""",
                (session_id, ttl_minutes),
            )
            return await cur.fetchone()


async def set_ckai_session_state(
    session_id: str,
    status: str,
    turn_count: int = 0,
    ckai_index: Optional[float] = None,
    level: Optional[str] = None,
    answers: Optional[Dict[str, Any]] = None,
) -> None:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """INSERT INTO public.ckai_sessions (session_id, status, turn_count, ckai_index, level, answers_json, updated_at)
                   VALUES (%s, %s, %s, %s, %s, COALESCE(%s::jsonb, '{}'::jsonb), CURRENT_TIMESTAMP)
                   ON CONFLICT (session_id) DO UPDATE SET
                       status = EXCLUDED.status,
                       turn_count = EXCLUDED.turn_count,
                       ckai_index = COALESCE(EXCLUDED.ckai_index, public.ckai_sessions.ckai_index),
                       level = COALESCE(EXCLUDED.level, public.ckai_sessions.level),
                       answers_json = COALESCE(%s::jsonb, public.ckai_sessions.answers_json),
                       updated_at = CURRENT_TIMESTAMP""",
                (
                    session_id,
                    status,
                    turn_count,
                    ckai_index,
                    level,
                    json.dumps(answers) if answers is not None else None,
                    json.dumps(answers) if answers is not None else None,
                ),
            )


async def get_or_create_ckai_session(session_id: str) -> Dict[str, Any]:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT * FROM public.ckai_sessions WHERE session_id = %s", (session_id,))
            row = await cur.fetchone()
            if row:
                return row
            await cur.execute(
                """INSERT INTO public.ckai_sessions (session_id, turn_count, answers_json)
                   VALUES (%s, 0, '{}'::jsonb) RETURNING *""",
                (session_id,),
            )
            return await cur.fetchone()


async def update_ckai_session(
    session_id: str,
    turn_count: int,
    ckai_index: Optional[float] = None,
    level: Optional[str] = None,
    answers: Optional[Dict[str, Any]] = None,
) -> None:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """UPDATE public.ckai_sessions
                   SET turn_count = %s,
                       ckai_index = COALESCE(%s, ckai_index),
                       level = COALESCE(%s, level),
                       answers_json = COALESCE(%s::jsonb, answers_json),
                       updated_at = CURRENT_TIMESTAMP
                   WHERE session_id = %s""",
                (turn_count, ckai_index, level, json.dumps(answers) if answers is not None else None, session_id),
            )
