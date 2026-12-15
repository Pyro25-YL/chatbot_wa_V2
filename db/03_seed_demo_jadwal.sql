-- =======================================================
-- Seed Data Contoh Kelas, Dosen, Mata Kuliah & Jadwal Demo
-- Aman dijalankan ulang (idempoten)
-- Cara cepat ke container postgres yang sedang berjalan:
--   docker compose exec -T postgres psql -U postgres -d absensi_KA < db/03_seed_demo_jadwal.sql
-- =======================================================

INSERT INTO public.kelas (nama_kelas, onboarding_done, angkatan)
VALUES ('2025A', TRUE, '2025')
ON CONFLICT (nama_kelas) DO NOTHING;

INSERT INTO public.mata_kuliah (kode_mk, nama_mk, sks) VALUES
('KA201', 'Sistem Operasi', 3),
('KA202', 'Kecerdasan Buatan', 3),
('KA203', 'Basis Data', 3),
('KA204', 'Jaringan Komputer', 3),
('KA205', 'Pemrograman Web', 3)
ON CONFLICT (kode_mk) DO NOTHING;

INSERT INTO public.dosen (nama, no_hp, matkul)
SELECT v.nama, v.no_hp, v.matkul
FROM (VALUES
    ('Dr. Andi Pratama, M.Kom.', '6281111111111', 'Sistem Operasi'),
    ('Dr. Budi Santoso, M.T.', '6281111111112', 'Kecerdasan Buatan'),
    ('Siti Rahmawati, M.Kom.', '6281111111113', 'Basis Data'),
    ('Hendra Wijaya, M.T.', '6281111111114', 'Jaringan Komputer'),
    ('Rina Kusuma, M.Kom.', '6281111111115', 'Pemrograman Web')
) AS v(nama, no_hp, matkul)
WHERE NOT EXISTS (
    SELECT 1 FROM public.dosen d WHERE LOWER(d.nama) = LOWER(v.nama)
);

INSERT INTO public.jadwal (kelas_id, mata_kuliah_id, dosen_id, hari, jam, jam_mulai, jam_selesai, matkul, dosen, ruangan, toleransi_keterlambatan)
SELECT
    (SELECT id FROM public.kelas WHERE nama_kelas = '2025A' LIMIT 1),
    (SELECT id FROM public.mata_kuliah WHERE nama_mk = v.matkul LIMIT 1),
    (SELECT id FROM public.dosen WHERE nama = v.dosen LIMIT 1),
    v.hari,
    v.jam,
    v.jam_mulai::time,
    v.jam_selesai::time,
    v.matkul,
    v.dosen,
    v.ruangan,
    15
FROM (VALUES
    ('Senin',  '08:00 - 10:30', '08:00', '10:30', 'Sistem Operasi',    'Dr. Andi Pratama, M.Kom.', 'K2.01'),
    ('Selasa', '09:30 - 12:00', '09:30', '12:00', 'Kecerdasan Buatan', 'Dr. Budi Santoso, M.T.',   'K2.03'),
    ('Rabu',   '13:00 - 15:30', '13:00', '15:30', 'Basis Data',        'Siti Rahmawati, M.Kom.',   'Lab BD'),
    ('Kamis',  '08:00 - 10:30', '08:00', '10:30', 'Jaringan Komputer', 'Hendra Wijaya, M.T.',      'Lab Jar'),
    ('Jumat',  '09:00 - 11:30', '09:00', '11:30', 'Pemrograman Web',   'Rina Kusuma, M.Kom.',      'Lab Web')
) AS v(hari, jam, jam_mulai, jam_selesai, matkul, dosen, ruangan)
WHERE NOT EXISTS (
    SELECT 1 FROM public.jadwal j
    WHERE j.kelas_id = (SELECT id FROM public.kelas WHERE nama_kelas = '2025A' LIMIT 1)
      AND LOWER(j.hari) = LOWER(v.hari)
      AND LOWER(j.matkul) = LOWER(v.matkul)
);
