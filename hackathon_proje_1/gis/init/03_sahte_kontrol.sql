-- #12: Var olan veritabanına sahte/tekrar ihbar kontrolü sonucunu ekler.
-- Sıfırdan kurulumda 01_tablolar.sql zaten içerir; bu dosya iki durumda da güvenle çalışır.
-- Backend açılırken bu dosyayı kendiliğinden uygular (#10).
ALTER TABLE ihbarlar ADD COLUMN IF NOT EXISTS sahte_kontrol JSONB;
