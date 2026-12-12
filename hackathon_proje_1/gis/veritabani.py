"""PostGIS bağlantısı. Ayarlar ortam değişkenlerinden okunur, yoksa docker-compose değerleri kullanılır."""
import os

import psycopg2

DB_AYARLARI = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "dbname": os.getenv("DB_NAME", "kentgozu"),
    "user": os.getenv("DB_USER", "kentgozu"),
    "password": os.getenv("DB_PASSWORD", "kentgozu"),
}


def baglan():
    """Yeni bir veritabanı bağlantısı döndürür."""
    return psycopg2.connect(**DB_AYARLARI)
