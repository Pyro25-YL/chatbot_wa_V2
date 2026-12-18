from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from .config import settings
from .db import normalize_phone, pool

WIB = ZoneInfo("Asia/Jakarta")
HARI_ID = ["minggu", "senin", "selasa", "rabu", "kamis", "jumat", "sabtu"]

REMINDER_TIERS = [
    ("3 Hari Lagi", 3 * 24 * 3600),
    ("2 Hari Lagi", 2 * 24 * 3600),
    ("1 Hari Lagi", 24 * 3600),
    ("6 Jam Lagi", 6 * 3600),
    ("3 Jam Lagi", 3 * 3600),
    ("2 Jam Lagi", 2 * 3600),
    ("1 Jam Lagi", 3600),
    ("30 Menit Lagi", 1800),
]


async def send_wa_message(to: str, text: str) -> None:
    if not to or not text:
        return
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{settings.WA_GATEWAY_URL}/send",
                json={"to": to, "text": text},
            )
    except Exception as exc:
        print(f"[scheduler] Failed sending WA to {to}: {exc}")


async def check_tugas_and_jadwal_job() -> None:
    now = datetime.now(WIB)
    hari_ini = HARI_ID[(now.weekday() + 1) % 7]
    tgl_ini = now.date()

    # 1. Reminder Tugas & Auto-Delete lewat deadline
    try:
        async with pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """SELECT t.*, k.group_id_wa AS chat_id
                       FROM public.tugas t
                       LEFT JOIN public.kelas k ON t.kelas_id = k.id
                       WHERE t.is_done = FALSE"""
                )
                tasks = await cur.fetchall()

                for task in tasks:
                    dl = task.get("deadline")
                    if not dl:
                        continue
                    diff_sec = (dl.astimezone(WIB) - now).total_seconds()
                    if diff_sec < -60:
                        await cur.execute("DELETE FROM public.tugas WHERE id = %s", (task["id"],))
                        continue

                    for label, tier_sec in REMINDER_TIERS:
                        if tier_sec - 60 < diff_sec <= tier_sec:
                            if task.get("chat_id"):
                                dl_str = dl.astimezone(WIB).strftime("%d %b %Y %H:%M WIB")
                                msg = (
                                    f"🚨 *REMINDER TUGAS* 🚨\n\n"
                                    f"📌 *Tugas:* {task['nama_tugas']}\n"
                                    f"⏳ *Status:* {label}\n"
                                    f"📅 *Deadline:* {dl_str}\n\n"
                                    f"_Segera dikerjakan ya guys!_"
                                )
                                await send_wa_message(task["chat_id"], msg)
                            break
    except Exception as exc:
        print(f"[scheduler] Tugas job error: {exc}")

    # 2. Reminder Jadwal Reguler 30 Menit Sebelum Kuliah
    try:
        target_dt = now + timedelta(minutes=30)
        target_hhmm = target_dt.strftime("%H:%M")

        async with pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """SELECT j.*, k.group_id_wa AS chat_id,
                              COALESCE(d.nama, j.dosen) AS nama_dosen, d.no_hp AS wa_dosen
                       FROM public.jadwal j
                       LEFT JOIN public.kelas k ON j.kelas_id = k.id
                       LEFT JOIN public.dosen d ON LOWER(TRIM(j.dosen)) = LOWER(TRIM(d.nama))
                       WHERE LOWER(j.hari) = %s AND j.jam_mulai IS NOT NULL""",
                    (hari_ini,),
                )
                jadwal_rows = await cur.fetchall()

                for j in jadwal_rows:
                    if j["jam_mulai"].strftime("%H:%M") != target_hhmm:
                        continue

                    await cur.execute(
                        """SELECT status_perubahan FROM public.jadwal_khusus
                           WHERE id_jadwal = %s AND tanggal_asli = %s LIMIT 1""",
                        (j["id_jadwal"], tgl_ini),
                    )
                    if await cur.fetchone():
                        continue

                    if j.get("chat_id"):
                        pesan_grup = (
                            f"📢 *PENGINGAT KULIAH (30 menit lagi)*\n\n"
                            f"📚 *Matkul:* {j['matkul']}\n"
                            f"⏰ *Jam:* {j['jam_mulai'].strftime('%H:%M')} WIB\n"
                            f"👨‍🏫 *Dosen:* {j.get('nama_dosen') or '-'}\n"
                            f"📍 *Ruangan:* {j.get('ruangan') or '-'}"
                        )
                        await send_wa_message(j["chat_id"], pesan_grup)

                    if j.get("wa_dosen"):
                        clean_phone = normalize_phone(j["wa_dosen"])
                        if len(clean_phone) >= 9:
                            pesan_dosen = (
                                f"📢 *Friendly Reminder Jadwal Mengajar*\n\n"
                                f"30 menit lagi Bapak/Ibu terjadwal mengajar *{j['matkul']}* "
                                f"pukul {j['jam_mulai'].strftime('%H:%M')} WIB di ruang {j.get('ruangan') or '-'}."
                            )
                            await send_wa_message(f"{clean_phone}@s.whatsapp.net", pesan_dosen)
    except Exception as exc:
        print(f"[scheduler] Jadwal job error: {exc}")


async def run_dosen_morning_reminder() -> None:
    now = datetime.now(WIB)
    hari_ini = HARI_ID[(now.weekday() + 1) % 7]
    try:
        async with pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """SELECT j.matkul, j.jam_mulai, j.ruangan, d.nama AS nama_dosen, d.no_hp AS wa_dosen
                       FROM public.jadwal j
                       JOIN public.dosen d ON LOWER(TRIM(j.dosen)) = LOWER(TRIM(d.nama))
                       WHERE LOWER(j.hari) = %s AND d.no_hp IS NOT NULL""",
                    (hari_ini,),
                )
                rows = await cur.fetchall()
                for r in rows:
                    phone = normalize_phone(r["wa_dosen"])
                    if len(phone) < 9:
                        continue
                    jam_str = r["jam_mulai"].strftime("%H:%M") if r.get("jam_mulai") else "08:00"
                    msg = (
                        f"Selamat pagi Bapak/Ibu *{r['nama_dosen']}*.\n"
                        f"Mohon konfirmasi perkuliahan hari ini:\n"
                        f"📚 *{r['matkul']}* | ⏰ {jam_str} WIB | 📍 {r.get('ruangan') or '-'}\n\n"
                        f"Balas *Ya* jika hadir, atau *Tidak* jika berhalangan/pindah jadwal."
                    )
                    await send_wa_message(f"{phone}@s.whatsapp.net", msg)
    except Exception as exc:
        print(f"[scheduler] Morning dosen reminder error: {exc}")


def create_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=WIB)
    scheduler.add_job(check_tugas_and_jadwal_job, "interval", minutes=1, id="tugas_jadwal_check")
    scheduler.add_job(run_dosen_morning_reminder, "cron", hour=6, minute=30, id="dosen_morning_0630")
    return scheduler
