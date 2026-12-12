-- Kamera incelemesi: ihbarın kaynağı (vatandaş / kamyon kamerası / saha kamerası).
-- Sıfırdan kurulumda 01_tablolar.sql zaten içerir; bu dosya iki durumda da güvenle çalışır.
-- Backend açılırken bu dosyayı kendiliğinden uygular (#10).
ALTER TABLE ihbarlar ADD COLUMN IF NOT EXISTS kaynak      TEXT NOT NULL DEFAULT 'vatandas'; -- vatandas | kamera_kamyon | kamera_saha
ALTER TABLE ihbarlar ADD COLUMN IF NOT EXISTS kaynak_id   TEXT;         -- ör. "Kamyon 12", "Bayraklı Tenis Kortu K1"
ALTER TABLE ihbarlar ADD COLUMN IF NOT EXISTS cekim_zamani TIMESTAMPTZ; -- kameranın kareyi çektiği an
CREATE INDEX IF NOT EXISTS idx_ihbarlar_kaynak ON ihbarlar (kaynak, kaynak_id);
