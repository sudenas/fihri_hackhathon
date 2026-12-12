-- #20 Düzeltildi akışı: kümenin çözülme bilgisi, yeniden bozulma bağlantısı ve vatandaşa geri bildirim.
-- Sıfırdan kurulumda 01_tablolar.sql zaten içerir; bu dosya iki durumda da güvenle çalışır.
-- Backend açılırken bu dosyayı kendiliğinden uygular (#10).
ALTER TABLE kumeler  ADD COLUMN IF NOT EXISTS cozulme_zamani TIMESTAMPTZ;
ALTER TABLE kumeler  ADD COLUMN IF NOT EXISTS cozum_notu TEXT;
ALTER TABLE kumeler  ADD COLUMN IF NOT EXISTS onceki_kume_id INTEGER REFERENCES kumeler(id) ON DELETE SET NULL;
ALTER TABLE ihbarlar ADD COLUMN IF NOT EXISTS telefon TEXT;  -- +905XXXXXXXXX, SMS sonrası NULL
ALTER TABLE ihbarlar ADD COLUMN IF NOT EXISTS bildirim_izni BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE ihbarlar ADD COLUMN IF NOT EXISTS bildirim_gonderildi TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS idx_kumeler_cozulme ON kumeler (cozulme_zamani) WHERE durum = 'kapali';
