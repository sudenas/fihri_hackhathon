"""Adım 8 + 9 testi: demo verisi senaryosu ve API sorgu fonksiyonları.

DİKKAT: demo verisini yeniden yükler (ihbarlar ve kumeler tablolarını boşaltır).
Test bittiğinde veritabanında demo verisi kalır, yani panel için hazır durumdadır.
"""
import json

import demo_verisi
from sorgular import kume_detay, kumeleri_listele
from yogun_bolgeler import yogun_bolgeler

hata = 0


def kontrol(ad, kosul, detay=""):
    global hata
    hata += not kosul
    print(f"{'OK  ' if kosul else 'HATA'} {ad:42s} {detay}")


# --- Adım 8: demo senaryosu
sonuclar = demo_verisi.yukle()
kontrol("25-40 ihbar", 25 <= len(sonuclar) <= 40, len(sonuclar))
liste = kumeleri_listele()
kontrol("Kümeleme görünüyor (küme < ihbar)", len(liste) < len(sonuclar), f"{len(liste)} küme")
kontrol("Üç birim de var", len({k["birim"] for k in liste}) == 3, sorted({k["birim"] for k in liste}))
kontrol("En az bir P1", any(k["oncelik_seviyesi"] == "P1" for k in liste))
kontrol("Kök neden uyarısı görünüyor", any(k["kok_neden_uyarilari"] for k in liste))
kontrol("En az bir yoğun bölge", len(yogun_bolgeler()["features"]) >= 1)

# --- Adım 9: sorgular
skorlar = [k["oncelik_skoru"] for k in liste]
kontrol("Liste skora göre azalan", skorlar == sorted(skorlar, reverse=True), skorlar[:5])
fen = kumeleri_listele("Fen İşleri Müdürlüğü")
kontrol("Birim filtresi", fen and all(k["birim"] == "Fen İşleri Müdürlüğü" for k in fen), f"{len(fen)} küme")
kontrol("Bilinmeyen birim -> boş liste", kumeleri_listele("Yok Birimi") == [])

ilk = kume_detay(liste[0]["id"])
kontrol("Detayda ihbar sayısı = bildirim_sayisi", len(ilk["ihbarlar"]) == ilk["bildirim_sayisi"],
        f"{len(ilk['ihbarlar'])} / {ilk['bildirim_sayisi']}")
kontrol("En öncelikli küme hastane yakını", (ilk["en_yakin_kritik_nokta"] or {}).get("tur") == "hastane",
        ilk["en_yakin_kritik_nokta"])
kontrol("Olmayan küme -> None", kume_detay(999_999) is None)
try:
    json.dumps([liste, ilk, yogun_bolgeler()], ensure_ascii=False)
    kontrol("Çıktılar JSON'a çevrilebiliyor", True)
except TypeError as e:
    kontrol("Çıktılar JSON'a çevrilebiliyor", False, e)

print("\nTÜM TESTLER GEÇTİ" if hata == 0 else f"\n{hata} TEST BAŞARISIZ")
raise SystemExit(1 if hata else 0)  # CI başarısızlığı görsün
