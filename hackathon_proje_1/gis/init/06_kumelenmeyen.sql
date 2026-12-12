-- Kümeye girmeyen ihbarlar: yapay zekâ ile üretildiği için elenen, incelemeye düşen, fotoğrafta arıza bulunamayan.
-- Haftalık analizde "kaç ihbar elendi" sayısı ve panelin "İnceleme bekleyen" listesi buradan gelir
-- (önceden yalnızca sunucu belleğindeydi, yeniden başlatınca kayboluyordu).
-- Backend açılırken bu dosyayı kendiliğinden uygular (#10); tekrar çalıştırılabilir.
CREATE TABLE IF NOT EXISTS kumelenmeyen_ihbarlar (
    id               SERIAL PRIMARY KEY,
    ihbar_no         TEXT UNIQUE NOT NULL,
    neden            TEXT NOT NULL,   -- yapay_zeka | yapay_zeka_suphesi | tespit_yok | kayit_hatasi | cozulen_yer_belirsiz | eski_goruntu
    kaynak           TEXT NOT NULL DEFAULT 'vatandas',
    sinif            TEXT,
    aciklama         TEXT,
    foto_yolu        TEXT,
    yz_kontrol       JSONB,           -- {"karar","kanit","skor","uretici","aciklama"}
    konum            GEOGRAPHY(Point, 4326),
    inceleme_durumu  TEXT NOT NULL DEFAULT 'bekliyor', -- bekliyor | onaylandi | reddedildi | kapandi
    olusturma_zamani TIMESTAMPTZ NOT NULL DEFAULT now(),
    karar_zamani     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_kumelenmeyen_zaman ON kumelenmeyen_ihbarlar (olusturma_zamani);
