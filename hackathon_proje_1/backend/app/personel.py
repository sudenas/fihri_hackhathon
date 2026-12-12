"""Belediye personeli hesabı ekler ya da şifresini günceller.

Tek hesap (şifre ortam değişkeninden, komut satırında görünmesin diye):
    $env:PERSONEL_SIFRE="..."; python -m backend.app.personel fen.isleri "Fen İşleri" --birim "Fen İşleri Müdürlüğü"
Demo hesapları (yonetici, fen.isleri, su.idaresi, elektrik); ortak şifre .env'deki DEMO_PERSONEL_SIFRESI,
yoksa üretilip .env'e yazılır (ekrana basılmaz):
    python -m backend.app.personel --demo
"""
import argparse
import os
import secrets
from pathlib import Path

from . import hesaplar

DEMO = [("yonetici", "Belediye Yönetimi", None, "yonetici"),
        ("fen.isleri", "Fen İşleri Müdürlüğü", "Fen İşleri Müdürlüğü", "birim"),
        ("su.idaresi", "Su ve Kanalizasyon İdaresi", "Su ve Kanalizasyon İdaresi", "birim"),
        ("elektrik", "Elektrik / Aydınlatma Birimi", "Elektrik / Aydınlatma Birimi", "birim")]
ENV = Path(__file__).resolve().parents[2] / ".env"


def _demo_sifresi():
    for satir in ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []:
        if satir.startswith("DEMO_PERSONEL_SIFRESI=") and satir.split("=", 1)[1].strip():
            return satir.split("=", 1)[1].strip()
    sifre = secrets.token_urlsafe(9)
    with ENV.open("a", encoding="utf-8") as f:
        f.write(f"\n# Demo personel hesaplarının ortak şifresi (python -m backend.app.personel --demo)\nDEMO_PERSONEL_SIFRESI={sifre}\n")
    return sifre


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("kullanici", nargs="?")
    p.add_argument("ad", nargs="?")
    p.add_argument("--birim", default=None, help="Boşsa tüm birimleri görür")
    p.add_argument("--rol", default="birim", choices=["birim", "yonetici"])
    p.add_argument("--demo", action="store_true")
    a = p.parse_args()
    if a.demo:
        sifre = _demo_sifresi()
        for k, ad, birim, rol in DEMO:
            hesaplar.personel_ekle(k, ad, sifre, birim, rol)
        print("Demo personel hesapları hazır:", ", ".join(k for k, *_ in DEMO), "(şifre: .env > DEMO_PERSONEL_SIFRESI)")
    else:
        if not (a.kullanici and a.ad and os.getenv("PERSONEL_SIFRE")):
            p.error("kullanici, ad ve PERSONEL_SIFRE ortam değişkeni gerekli")
        hesaplar.personel_ekle(a.kullanici, a.ad, os.environ["PERSONEL_SIFRE"], a.birim, a.rol)
        print(f"{a.kullanici} hazır.")
