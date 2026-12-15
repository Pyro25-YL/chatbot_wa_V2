-- =======================================================
-- SHION Akademik v2 - Skema PostgreSQL (absensi_KA)
-- Mempertahankan & menyatukan skema v1
-- =======================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Tabel Kelas
CREATE TABLE IF NOT EXISTS public.kelas (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nama_kelas VARCHAR(100) UNIQUE NOT NULL,
    group_id_wa VARCHAR(100) UNIQUE,
    onboarding_done BOOLEAN DEFAULT FALSE,
    admin_angkatan_hp VARCHAR(30),
    angkatan VARCHAR(10),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Tabel Dosen
CREATE TABLE IF NOT EXISTS public.dosen (
    id SERIAL PRIMARY KEY,
    nama VARCHAR(150) NOT NULL,
    no_hp VARCHAR(30),
    chat_id VARCHAR(100),
    matkul VARCHAR(255),
    wa VARCHAR(50),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 3. Tabel Mata Kuliah
CREATE TABLE IF NOT EXISTS public.mata_kuliah (
    id SERIAL PRIMARY KEY,
    kode_mk VARCHAR(30) UNIQUE,
    nama_mk VARCHAR(255) NOT NULL,
    sks INTEGER DEFAULT 3
);

-- 4. Tabel Jadwal Kuliah Reguler
CREATE TABLE IF NOT EXISTS public.jadwal (
    id_jadwal SERIAL PRIMARY KEY,
    kelas_id UUID REFERENCES public.kelas(id) ON DELETE CASCADE,
    mata_kuliah_id INTEGER REFERENCES public.mata_kuliah(id) ON DELETE SET NULL,
    dosen_id INTEGER REFERENCES public.dosen(id) ON DELETE SET NULL,
    chat_id VARCHAR(100),
    hari VARCHAR(30) NOT NULL,
    jam VARCHAR(50),
    jam_mulai TIME,
    jam_selesai TIME,
    matkul VARCHAR(255) NOT NULL,
    dosen VARCHAR(150),
    ruangan VARCHAR(100),
    toleransi_keterlambatan INTEGER DEFAULT 15,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 5. Tabel Jadwal Khusus / Pengganti / Batal
CREATE TABLE IF NOT EXISTS public.jadwal_khusus (
    id_khusus SERIAL PRIMARY KEY,
    id_jadwal INTEGER REFERENCES public.jadwal(id_jadwal) ON DELETE CASCADE,
    kelas_id UUID REFERENCES public.kelas(id) ON DELETE CASCADE,
    tanggal_asli DATE,
    status_perubahan VARCHAR(100),
    tanggal_baru DATE,
    jam_mulai_baru TIME,
    jam_selesai_baru TIME,
    ruangan_baru VARCHAR(100),
    keterangan TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 6. Tabel Mahasiswa (RFID + WA)
CREATE TABLE IF NOT EXISTS public.mahasiswa (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rfid_uid VARCHAR(50) UNIQUE,
    nama VARCHAR(200) NOT NULL,
    nim VARCHAR(30) UNIQUE NOT NULL,
    no_wa VARCHAR(30),
    kelas_id UUID REFERENCES public.kelas(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 7. Tabel Log Absensi RFID
CREATE TABLE IF NOT EXISTS public.log_absensi (
    id SERIAL PRIMARY KEY,
    id_jadwal INTEGER REFERENCES public.jadwal(id_jadwal) ON DELETE CASCADE,
    rfid_uid VARCHAR(50) NOT NULL,
    tanggal DATE NOT NULL,
    waktu TIME NOT NULL,
    status VARCHAR(30) DEFAULT 'Hadir',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_log_absensi_jadwal_tgl ON public.log_absensi (id_jadwal, tanggal);
CREATE INDEX IF NOT EXISTS idx_log_absensi_rfid ON public.log_absensi (rfid_uid);

-- 8. Tabel Tugas & Deadline
CREATE TABLE IF NOT EXISTS public.tugas (
    id SERIAL PRIMARY KEY,
    kelas_id UUID REFERENCES public.kelas(id) ON DELETE CASCADE,
    nama_tugas VARCHAR(255) NOT NULL,
    kode_matkul VARCHAR(100),
    deadline TIMESTAMP WITH TIME ZONE,
    is_done BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 9. Tabel Penanggung Jawab (PJ) Matkul
CREATE TABLE IF NOT EXISTS public.pj (
    id SERIAL PRIMARY KEY,
    kelas_id UUID REFERENCES public.kelas(id) ON DELETE CASCADE,
    id_jadwal INTEGER REFERENCES public.jadwal(id_jadwal) ON DELETE SET NULL,
    nama VARCHAR(255) NOT NULL,
    matkul VARCHAR(255) DEFAULT 'Umum',
    wa VARCHAR(50) DEFAULT '-',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 10. Tabel Admin Utama / Teknisi
CREATE TABLE IF NOT EXISTS public.admin (
    id SERIAL PRIMARY KEY,
    nama VARCHAR(100) NOT NULL,
    no_hp VARCHAR(30) UNIQUE NOT NULL
);

-- 11. Tabel Admin Angkatan
CREATE TABLE IF NOT EXISTS public.admin_angkatan (
    id SERIAL PRIMARY KEY,
    nama VARCHAR(100) NOT NULL,
    no_hp VARCHAR(30) UNIQUE NOT NULL,
    angkatan VARCHAR(10) NOT NULL,
    max_grup INTEGER DEFAULT 3,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 12. Tabel Orang Tua
CREATE TABLE IF NOT EXISTS public.ortu (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nama VARCHAR(100) NOT NULL,
    no_hp VARCHAR(30) NOT NULL,
    mahasiswa_id VARCHAR(50) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 13. Tabel Riwayat Chat AI (Multi-turn)
CREATE TABLE IF NOT EXISTS public.chat_history (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR(120) NOT NULL,
    role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_chat_history_session ON public.chat_history (session_id, created_at DESC);

-- 14. Tabel Sesi CKAI (Literasi Digital Kampus)
CREATE TABLE IF NOT EXISTS public.ckai_sessions (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR(120) UNIQUE NOT NULL,
    status VARCHAR(30) DEFAULT 'idle',
    turn_count INTEGER DEFAULT 0,
    ckai_index NUMERIC(4,2),
    level VARCHAR(50),
    answers_json JSONB DEFAULT '{}'::jsonb,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
