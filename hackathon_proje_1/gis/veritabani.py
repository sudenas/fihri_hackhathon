"""PostGIS bağlantısı. Ayarlar ortam değişkenlerinden okunur, yoksa docker-compose değerleri kullanılır."""
import os
from pathlib import Path

import psycopg2

DB_AYARLARI = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "dbname": os.getenv("DB_NAME", "kentgozu"),
    "user": os.getenv("DB_USER", "kentgozu"),
    "password": os.getenv("DB_PASSWORD", "kentgozu"),
}


# init/ betikleri yalnızca BOŞ veritabanında kendiliğinden çalışır. Sonradan eklenen sütun betikleri
# (02_ ve sonrası, hepsi "IF NOT EXISTS") eski bir veritabanında da ilk bağlantıda bir kez çalıştırılır;
# böylece elle çalıştırmayı unutan birinde ihbar kaydı hata vermez.
_GUNCELLEME_BETIKLERI = sorted((Path(__file__).parent / "init").glob("0[2-9]_*.sql"))
_sema_guncel = False


def baglan():
    """Yeni bir veritabanı bağlantısı döndürür."""
    global _sema_guncel
    conn = psycopg2.connect(**DB_AYARLARI)
    if not _sema_guncel:
        with conn.cursor() as cur:
            for betik in _GUNCELLEME_BETIKLERI:
                cur.execute(betik.read_text(encoding="utf-8"))
        conn.commit()
        _sema_guncel = True
    return conn
