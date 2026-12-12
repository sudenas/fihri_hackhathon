-- Hesaplar: vatandaş (ihbarlarını takip eder) ve belediye personeli (panele girer).
-- Şifreler scrypt ile tuzlanıp özetlenir; düz şifre hiçbir yerde saklanmaz.
CREATE TABLE IF NOT EXISTS vatandaslar (
    id                SERIAL PRIMARY KEY,
    ad                TEXT NOT NULL,
    kimlik            TEXT UNIQUE NOT NULL,          -- +905XXXXXXXXX ya da küçük harf e-posta
    sifre_hash        TEXT NOT NULL,
    kvkk_onay_zamani  TIMESTAMPTZ NOT NULL DEFAULT now(),
    olusturma_zamani  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS personel (
    id                SERIAL PRIMARY KEY,
    kullanici_adi     TEXT UNIQUE NOT NULL,
    ad                TEXT NOT NULL,
    birim             TEXT,                          -- NULL: tüm birimler (yönetici)
    rol               TEXT NOT NULL DEFAULT 'birim', -- yonetici | birim
    sifre_hash        TEXT NOT NULL,
    olusturma_zamani  TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE ihbarlar ADD COLUMN IF NOT EXISTS vatandas_id INTEGER REFERENCES vatandaslar(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_ihbarlar_vatandas ON ihbarlar (vatandas_id);

DO $$ BEGIN
  IF to_regclass('kumelenmeyen_ihbarlar') IS NOT NULL THEN
    ALTER TABLE kumelenmeyen_ihbarlar ADD COLUMN IF NOT EXISTS vatandas_id INTEGER REFERENCES vatandaslar(id) ON DELETE SET NULL;
  END IF;
END $$;
