-- KentGözü veritabanı tabloları (Kişi 3: mekânsal katman)
-- Konumlar geography(Point, 4326) tipinde: enlem/boylam (WGS84).
-- geography tipi sayesinde ST_DWithin ve ST_Distance doğrudan METRE ile çalışır.

CREATE EXTENSION IF NOT EXISTS postgis;

-- Olay kümeleri: aynı arızayı bildiren yakın ihbarlar tek kümede toplanır.
CREATE TABLE IF NOT EXISTS kumeler (
    id                    SERIAL PRIMARY KEY,
    kategori              TEXT NOT NULL,          -- cukur | su | elektrik | kaldirim_tabela
    sinif                 TEXT NOT NULL,          -- kümedeki en ağır YOLO sınıfı
    birim                 TEXT NOT NULL,          -- Fen İşleri / Su ve Kanalizasyon / Elektrik
    merkez                GEOGRAPHY(Point, 4326) NOT NULL,
    bildirim_sayisi       INTEGER NOT NULL DEFAULT 1,
    hasar_siddeti_puani   INTEGER NOT NULL DEFAULT 0,   -- 0-40
    aciliyet_puani        INTEGER NOT NULL DEFAULT 0,   -- 0-15
    kritik_yakinlik_puani INTEGER NOT NULL DEFAULT 0,   -- 0-20
    oncelik_skoru         INTEGER NOT NULL DEFAULT 0,   -- 0-100
    oncelik_seviyesi      TEXT NOT NULL DEFAULT 'P3',   -- P1 | P2 | P3
    tadilat_talimati      TEXT,
    kok_neden_uyarilari   TEXT[] NOT NULL DEFAULT '{}',
    durum                 TEXT NOT NULL DEFAULT 'acik', -- acik | kapali
    cozulme_zamani        TIMESTAMPTZ,                  -- belediye "düzeltildi" dediği an
    cozum_notu            TEXT,
    onceki_kume_id        INTEGER REFERENCES kumeler(id) ON DELETE SET NULL, -- yeniden bozulma: önceki düzeltilmiş küme
    olusturma_zamani      TIMESTAMPTZ NOT NULL DEFAULT now(),
    guncelleme_zamani     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Her vatandaş bildirimi bir satır.
CREATE TABLE IF NOT EXISTS ihbarlar (
    id                  SERIAL PRIMARY KEY,
    kume_id             INTEGER REFERENCES kumeler(id) ON DELETE SET NULL,
    foto_yolu           TEXT,
    aciklama            TEXT,
    sinif               TEXT NOT NULL,
    guven               REAL,
    bbox                JSONB,                  -- [x1, y1, x2, y2]
    alan_orani          REAL,
    tadilat_talimati    TEXT,
    hasar_siddeti_puani INTEGER NOT NULL DEFAULT 0,
    aciliyet_puani      INTEGER NOT NULL DEFAULT 0,
    risk_ifadeleri      TEXT[] NOT NULL DEFAULT '{}',
    celiski             BOOLEAN NOT NULL DEFAULT FALSE,
    celiski_aciklama    TEXT,                   -- Kişi 2: neden inceleme gerekli
    derinlik            JSONB,                  -- Kişi 1: {"goreli","z_skoru","seviye","tahmini_derinlik_cm","alan_m2","malzeme_kg"}
    sahte_kontrol       JSONB,                  -- Kişi 2: {"konum_dogrulama","exif_mesafe_m","foto_tarihi","eski_foto","tekrar_foto","foto_hash"} + "yapay_zeka" (Kişi 1)
    telefon             TEXT,                   -- +905XXXXXXXXX; yalnızca bildirim_izni ile, SMS sonrası NULL; panelde gösterilmez
    eposta              TEXT,                   -- yalnızca bildirim_izni ile, bildirim sonrası NULL; panelde gösterilmez
    bildirim_izni       BOOLEAN NOT NULL DEFAULT FALSE,
    kaynak              TEXT NOT NULL DEFAULT 'vatandas', -- vatandas | kamera_kamyon | kamera_saha
    kaynak_id           TEXT,                   -- ör. "Kamyon 12"
    cekim_zamani        TIMESTAMPTZ,            -- kamera karesinin çekildiği an
    bildirim_gonderildi TIMESTAMPTZ,            -- düzeltildi SMS'i kuyruğa alındığı an (numara o an silinir)
    konum               GEOGRAPHY(Point, 4326) NOT NULL,
    olusturma_zamani    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- OSM'den gelen hastane, okul, itfaiye ve ana yollar (4. adımda doldurulacak).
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

CREATE TABLE IF NOT EXISTS kritik_noktalar (
    id   SERIAL PRIMARY KEY,
    tur  TEXT NOT NULL,                         -- hastane | okul | itfaiye | ana_yol
    ad   TEXT,
    geom GEOGRAPHY(Geometry, 4326) NOT NULL     -- nokta veya çizgi (yol)
);

-- Mekânsal indeksler: 15 m ve mesafe sorgularını hızlandırır.
CREATE INDEX IF NOT EXISTS idx_kumeler_merkez      ON kumeler USING GIST (merkez);
CREATE INDEX IF NOT EXISTS idx_ihbarlar_konum      ON ihbarlar USING GIST (konum);
CREATE INDEX IF NOT EXISTS idx_kritik_noktalar_geom ON kritik_noktalar USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_kumeler_acik        ON kumeler (kategori, durum);
CREATE INDEX IF NOT EXISTS idx_kumelenmeyen_zaman  ON kumelenmeyen_ihbarlar (olusturma_zamani);
