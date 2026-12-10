-- Seed Admin Utama dari v1 (create_admin_table.sql)
INSERT INTO public.admin (nama, no_hp) VALUES
('Yoga Candra Putra (Admin Utama & Teknisi)', '6282258756166'),
('BIBIKA FIRMANSYAH', '62895633142418'),
('SAIFUR ROFI''I', '6285713814925'),
('DIKA AHMAD SAPUTRA', '6281234205845'),
('Mutia Alma Sovia', '6285196293827'),
('Muhammad Ibnu Reza', '6289698926555')
ON CONFLICT (no_hp) DO NOTHING;
