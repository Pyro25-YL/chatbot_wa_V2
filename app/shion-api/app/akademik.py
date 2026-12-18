import base64
import io
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from dateutil import parser as dt_parser
from openpyxl import Workbook

from .config import settings
from .db import (
    get_admin_angkatan_user,
    get_admin_list_text,
    get_admin_prompt_text,
    get_chat_history,
    get_group_settings,
    get_jadwal_for_kelas,
    get_or_create_ckai_session,
    insert_tugas,
    is_admin_user,
    is_dosen_user,
    is_pj_user,
    list_tugas,
    pool,
    save_chat_turn,
    set_group_kelas,
    unset_group_kelas,
    update_ckai_session,
)
from .llm_client import (
    extract_academic_json,
    generate_ckai_scaffolding,
    generate_shion_chat,
)

WIB = ZoneInfo("Asia/Jakarta")

DAY_NAME_TO_WEEKDAY = {
    "senin": 0,
    "selasa": 1,
    "rabu": 2,
    "kamis": 3,
    "jumat": 4,
    "sabtu": 5,
    "minggu": 6,
}

DAY_TO_ICS = {
    "senin": "MO",
    "selasa": "TU",
    "rabu": "WE",
    "kamis": "TH",
    "jumat": "FR",
    "sabtu": "SA",
    "minggu": "SU",
}


def parse_indonesian_deadline(tenggat: Optional[str]) -> Optional[datetime]:
    if not tenggat:
        return None
    now = datetime.now(WIB)
    low = tenggat.lower().strip()

    target_date = now.date()
    if "lusa" in low:
        target_date = (now + timedelta(days=2)).date()
    elif "besok" in low:
        target_date = (now + timedelta(days=1)).date()
    else:
        for d_name, wd in DAY_NAME_TO_WEEKDAY.items():
            if d_name in low:
                diff = (wd - now.weekday()) % 7
                if diff == 0:
                    diff = 7
                target_date = (now + timedelta(days=diff)).date()
                break
        else:
            try:
                parsed = dt_parser.parse(low, fuzzy=True, dayfirst=True)
                target_date = parsed.date()
            except Exception:
                target_date = (now + timedelta(days=1)).date()

    hour, minute = 23, 59
    time_match = re.search(r"(\d{1,2})[:.](\d{2})", low)
    if time_match:
        hour = min(23, int(time_match.group(1)))
        minute = min(59, int(time_match.group(2)))
    else:
        jam_match = re.search(r"(?:jam|pukul)\s*(\d{1,2})", low)
        if jam_match:
            hour = min(23, int(jam_match.group(1)))
            minute = 0
            if "sore" in low and hour < 12:
                hour += 12
            elif "malam" in low and hour < 12:
                hour += 12

    return datetime(target_date.year, target_date.month, target_date.day, hour, minute, tzinfo=WIB)


def build_menu_text() -> str:
    return (
        "🤖 *MENU UTAMA SHION AKADEMIK v2*\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "📅 `jadwal` / `jadwal senin` ➜ Lihat jadwal kuliah\n"
        "📝 `tambah tugas [matkul] [judul] [deadline]` ➜ Catat tugas\n"
        "📋 `tugas` ➜ Daftar tugas aktif\n"
        "📊 `rekap absensi` ➜ Export rekap presensi Excel\n"
        "🧠 `ckai` / tanya materi ➜ Asisten belajar & literasi AI (scaffolding)\n"
        "🔗 `set kelas [Nama]` / `unset kelas` ➜ Hubungkan grup WA\n"
        "👥 `admin` ➜ Kontak Admin Bot\n"
    )


async def build_rekap_excel_base64(kelas_id: str, nama_kelas: str) -> Optional[Dict[str, Any]]:
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT nim, nama, rfid_uid FROM public.mahasiswa WHERE kelas_id = %s ORDER BY nama ASC",
                (kelas_id,),
            )
            mhs_list = await cur.fetchall()
            await cur.execute(
                """SELECT l.rfid_uid, l.tanggal, l.status
                   FROM public.log_absensi l
                   JOIN public.jadwal j ON l.id_jadwal = j.id_jadwal
                   WHERE j.kelas_id = %s
                   ORDER BY l.tanggal ASC""",
                (kelas_id,),
            )
            logs = await cur.fetchall()

    if not mhs_list and not logs:
        return None

    dates = sorted({str(r["tanggal"]) for r in logs})
    log_map = {(r["rfid_uid"], str(r["tanggal"])): r["status"] for r in logs}

    wb = Workbook()
    ws = wb.active
    ws.title = (nama_kelas or "Presensi")[:30]
    headers = ["No", "NIM", "Nama Mahasiswa"] + [f"P{i+1} ({d})" for i, d in enumerate(dates)] + ["Hadir", "Terlambat", "Alpha"]
    ws.append(headers)

    for idx, m in enumerate(mhs_list, start=1):
        row = [idx, m["nim"], m["nama"]]
        h = t = a = 0
        for d in dates:
            st = (log_map.get((m["rfid_uid"], d)) or "").lower()
            if st == "terlambat":
                row.append("T")
                t += 1
            elif st:
                row.append("H")
                h += 1
            else:
                row.append("A")
                a += 1
        row.extend([h, t, a])
        ws.append(row)

    buf = io.BytesIO()
    wb.save(buf)
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    safe_kelas = re.sub(r"[^a-zA-Z0-9_-]", "_", nama_kelas or "Kelas")
    return {
        "base64": encoded,
        "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "file_name": f"Rekap_Presensi_{safe_kelas}.xlsx",
        "caption": f"📊 Rekap Presensi Kelas *{nama_kelas}* ({len(mhs_list)} mahasiswa, {len(dates)} pertemuan).",
    }


def generate_ics_calendar(jadwal_rows: List[Dict[str, Any]], label: str = "SHION-Akademik") -> str:
    now = datetime.now(WIB)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SHION Akademik v2//UNESA KA//ID",
        f"X-WR-CALNAME:Jadwal {label}",
        "X-WR-TIMEZONE:Asia/Jakarta",
    ]

    for j in jadwal_rows:
        hari = (j.get("hari") or "").lower().strip()
        wd = DAY_NAME_TO_WEEKDAY.get(hari)
        if wd is None:
            continue
        diff = (wd - now.weekday()) % 7
        first_day = (now + timedelta(days=diff)).date()

        jam_mulai = j.get("jam_mulai")
        jam_selesai = j.get("jam_selesai")
        start_h, start_m = (jam_mulai.hour, jam_mulai.minute) if jam_mulai else (8, 0)
        end_h, end_m = (jam_selesai.hour, jam_selesai.minute) if jam_selesai else (start_h + 2, start_m)

        dt_start = datetime(first_day.year, first_day.month, first_day.day, start_h, start_m)
        dt_end = datetime(first_day.year, first_day.month, first_day.day, end_h, end_m)
        byday = DAY_TO_ICS.get(hari, "MO")

        lines.extend([
            "BEGIN:VEVENT",
            f"UID:jadwal-{j.get('id_jadwal')}@shion-akademik.local",
            f"DTSTAMP:{now.strftime('%Y%m%dT%H%M%SZ')}",
            f"DTSTART;TZID=Asia/Jakarta:{dt_start.strftime('%Y%m%dT%H%M%S')}",
            f"DTEND;TZID=Asia/Jakarta:{dt_end.strftime('%Y%m%dT%H%M%S')}",
            f"RRULE:FREQ=WEEKLY;BYDAY={byday}",
            f"SUMMARY:{j.get('matkul', 'Kuliah')}",
            f"LOCATION:{j.get('ruangan') or '-'}",
            f"DESCRIPTION:Dosen: {j.get('nama_dosen') or j.get('dosen') or '-'} | Kelas: {j.get('nama_kelas') or '-'}",
            "END:VEVENT",
        ])

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


async def handle_message_intent(payload: Dict[str, Any], predicted_intent: str) -> Dict[str, Any]:
    chat_id = payload["chat_id"]
    sender_number = payload.get("sender_number") or ""
    is_group = bool(payload.get("is_group", False))
    raw_text = (payload.get("text") or "").strip()
    clean_text = re.sub(r"^[.!/#]\s*", "", raw_text.lower()).strip()

    is_admin = await is_admin_user(sender_number)
    is_dosen = await is_dosen_user(sender_number)
    admin_angkatan = await get_admin_angkatan_user(sender_number)
    is_pj = await is_pj_user(sender_number)
    is_authorized = is_admin or is_dosen or (is_group and (bool(admin_angkatan) or is_pj))

    group_settings = await get_group_settings(chat_id) if is_group else None
    kelas_id = str(group_settings["id"]) if group_settings else None

    # --- Perintah Cepat Langsung ---
    if clean_text in ("menu", "help", "bantuan"):
        return {"reply": build_menu_text()}

    if clean_text in ("admin", "list admin", "siapa adminnya?"):
        return {"reply": await get_admin_list_text()}

    if clean_text.startswith("set kelas"):
        if not is_group:
            return {"reply": "❌ Perintah ini hanya bisa dijalankan di dalam grup WhatsApp!"}
        if not (is_admin or is_dosen or admin_angkatan):
            return {"reply": "⛔ Akses ditolak. Hanya Admin, Dosen, atau Admin Angkatan yang bisa mengatur kelas."}
        nama_kelas = re.sub(r"^set kelas\s*", "", raw_text, flags=re.IGNORECASE).strip()
        if not nama_kelas:
            return {"reply": "⚠️ Contoh penggunaan: `set kelas 2025A`"}
        angkatan = admin_angkatan["angkatan"] if admin_angkatan else (re.search(r"202\d", nama_kelas).group(0) if re.search(r"202\d", nama_kelas) else "Umum")
        res = await set_group_kelas(chat_id, nama_kelas, sender_number if admin_angkatan else None, angkatan)
        return {"reply": f"✅ Grup ini berhasil dihubungkan ke kelas *{res['kelas']['nama_kelas']}* ({res['action']})."}

    if clean_text in ("unset kelas", "reset kelas", "lepas kelas"):
        if not is_group:
            return {"reply": "❌ Perintah ini hanya bisa dijalankan di dalam grup WhatsApp!"}
        if not (is_admin or is_dosen or admin_angkatan):
            return {"reply": "⛔ Akses ditolak."}
        removed = await unset_group_kelas(chat_id)
        if not removed:
            return {"reply": "ℹ️ Grup ini belum terhubung ke kelas manapun."}
        return {"reply": f"🔌 Hubungan grup dengan kelas *{removed['nama_kelas']}* telah dilepas."}

    if "rekap absensi" in clean_text or clean_text in ("absensi", "absen"):
        if not kelas_id:
            return {"reply": "⚠️ Grup ini belum terhubung ke kelas. Jalankan `set kelas <nama>` terlebih dahulu."}
        doc = await build_rekap_excel_base64(kelas_id, group_settings["nama_kelas"])
        if not doc:
            return {"reply": "📭 Belum ada data mahasiswa atau log presensi untuk kelas ini."}
        return {"document": doc}

    is_list_tugas_query = (
        clean_text in ("tugas", "list tugas", "daftar tugas", "info tugas", "cek tugas")
        or (
            bool(re.search(r"\b(info|lihat|cek|list|daftar|spill|tampil\w*|ada)\s+(?:daftar\s+)?(?:tugas|pr)\b", clean_text))
            and not bool(re.search(r"\b(tambah\w*|catat|catet|buat|bikin|masukin)\b", clean_text))
        )
    )
    if is_list_tugas_query:
        rows = await list_tugas(kelas_id)
        if not rows:
            return {"reply": "🎉 Tidak ada tugas aktif saat ini!"}
        lines = ["📝 *DAFTAR TUGAS AKTIF*"]
        for idx, t in enumerate(rows, start=1):
            dl = t["deadline"].astimezone(WIB).strftime("%d/%m/%Y %H:%M WIB") if t.get("deadline") else "-"
            lines.append(f"{idx}. *{t['nama_tugas']}* ({t.get('kode_matkul') or 'Umum'}) — Deadline: {dl}")
        return {"reply": "\n".join(lines)}

    # --- Routing Berdasarkan Intent Classifier ---
    if predicted_intent == "tambah_tugas":
        if is_group and not is_authorized:
            return {"reply": "🔒 Fitur tambah tugas di grup khusus Admin, Dosen, atau PJ Matkul."}
        entities = await extract_academic_json(raw_text, predicted_intent)
        judul = entities.judul_tugas or re.sub(r"^(tambah|catat|buat)\s+tugas\s*", "", raw_text, flags=re.IGNORECASE).strip() or "Tugas Kuliah"
        matkul = entities.mata_kuliah or "Umum"
        dl_dt = parse_indonesian_deadline(entities.tenggat or raw_text)
        saved = await insert_tugas(kelas_id, judul, matkul, dl_dt)
        dl_str = saved["deadline"].astimezone(WIB).strftime("%d/%m/%Y %H:%M WIB") if saved.get("deadline") else "-"
        return {
            "reply": (
                f"✅ *Tugas Berhasil Disimpan!*\n"
                f"📚 Matkul: *{matkul}*\n"
                f"📌 Judul: *{judul}*\n"
                f"⏳ Deadline: {dl_str}"
            )
        }

    if predicted_intent == "tanya_jadwal":
        entities = await extract_academic_json(raw_text, predicted_intent)
        rows = await get_jadwal_for_kelas(kelas_id=kelas_id, hari=entities.hari, matkul=entities.mata_kuliah)
        if not rows:
            return {"reply": "📭 Tidak ditemukan jadwal kuliah yang cocok di database."}
        lines = ["📅 *JADWAL KULIAH*"]
        for j in rows[:15]:
            jm = j["jam_mulai"].strftime("%H:%M") if j.get("jam_mulai") else "-"
            js = j["jam_selesai"].strftime("%H:%M") if j.get("jam_selesai") else "-"
            lines.append(f"• *{j['hari']}* ({jm}-{js}) — *{j['matkul']}* | {j.get('nama_dosen') or '-'} | Ruang {j.get('ruangan') or '-'}")
        cal_path = f"/calendar/{kelas_id}.ics" if kelas_id else "/calendar/all.ics"
        lines.append(f"\n📆 Sinkronisasi kalender (.ics): {settings.PUBLIC_BASE_URL}{cal_path}")
        return {"reply": "\n".join(lines)}

    if predicted_intent == "minta_bantuan_belajar":
        session_id = sender_number or chat_id
        ckai_sess = await get_or_create_ckai_session(session_id)
        history = await get_chat_history(session_id, limit=settings.MAX_HISTORY_TURNS)
        res_ckai = await generate_ckai_scaffolding(raw_text, ckai_sess["turn_count"], history)

        await save_chat_turn(session_id, "user", raw_text)
        await save_chat_turn(session_id, "assistant", res_ckai["reply"])
        await update_ckai_session(
            session_id=session_id,
            turn_count=ckai_sess["turn_count"] + 1,
            ckai_index=res_ckai["ckai_index"],
            level=res_ckai["level"],
            answers={"last_prompt": raw_text},
        )
        return {"reply": res_ckai["reply"]}

    # obrolan_lain / fallback chat Shion
    session_id = chat_id
    history = await get_chat_history(session_id, limit=settings.MAX_HISTORY_TURNS)
    admin_prompt = await get_admin_prompt_text()
    reply = await generate_shion_chat(raw_text, history, admin_prompt)
    await save_chat_turn(session_id, "user", raw_text)
    await save_chat_turn(session_id, "assistant", reply)
    return {"reply": reply}
