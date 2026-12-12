-- #5: Var olan veritabanına derinlik ve çelişki açıklaması sütunlarını ekler.
-- Sıfırdan kurulumda 01_tablolar.sql zaten içerir; bu dosya iki durumda da güvenle çalışır.
-- Backend açılırken ve gis/veritabani.py ilk bağlantıda bunu kendisi çalıştırır; elle çalıştırmak gerekmez.
-- Elle çalıştırmak:  Get-Content .\init\02_derinlik_celiski.sql -Encoding UTF8 | docker exec -i kentgozu_db psql -U kentgozu
ALTER TABLE ihbarlar ADD COLUMN IF NOT EXISTS celiski_aciklama TEXT;
ALTER TABLE ihbarlar ADD COLUMN IF NOT EXISTS derinlik JSONB;
