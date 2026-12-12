"""Adım 5 testi: kök neden uyarısı (çukurun 20 m yakınında açık su arızası).

Senaryo (kritik noktalardan uzak, ilçe dışı bir test noktası):
  1) Çukur                                 -> uyarı yok
  2) Çukurun ~12 m doğusunda su arızası    -> çukur kümesine uyarı yazılmalı (sonradan gelen su)
  3) Su arızasının ~3 m yanında yeni çukur -> 15 m kuralıyla 1. kümeye katılır, uyarı dönmeli
  4) Su arızasından ~40 m uzakta çukur     -> uyarı yok
Test kendi eklediği satırları siler.
"""
import math

from kumeleme import kaydet_ve_kumele
from veritabani import baglan

ENLEM, BOYLAM = 41.40, 32.90
METRE_ENLEM = 1 / 111_320
METRE_BOYLAM = 1 / (111_320 * math.cos(math.radians(ENLEM)))

kume_idler = []
hata = 0


def kontrol(ad, kosul, detay):
    global hata
    hata += not kosul
    print(f"{'OK  ' if kosul else 'HATA'} {ad:32s} {detay}")


s1 = kaydet_ve_kumele(dict(sinif="cukur_orta", enlem=ENLEM, boylam=BOYLAM, aciklama="TEST: çukur"))
kume_idler.append(s1["kume_id"])
kontrol("Çukur tek başına", s1["kok_neden_uyarilari"] == [], s1["kok_neden_uyarilari"])

s2 = kaydet_ve_kumele(dict(sinif="su_arizasi", enlem=ENLEM, boylam=BOYLAM + 12 * METRE_BOYLAM,
                           aciklama="TEST: su"))
kume_idler.append(s2["kume_id"])
with baglan() as conn, conn.cursor() as cur:
    cur.execute("SELECT kok_neden_uyarilari FROM kumeler WHERE id = %s", (s1["kume_id"],))
    db_uyari = cur.fetchone()[0]
conn.close()
kontrol("Sonradan gelen su -> çukura yazıldı", db_uyari == ["Önce SKİ kontrolü: 12 m yakında açık su arızası"], db_uyari)
kontrol("Su kümesinin kendisinde uyarı yok", s2["kok_neden_uyarilari"] == [], s2["kok_neden_uyarilari"])

s3 = kaydet_ve_kumele(dict(sinif="cukur_derin_cokme", enlem=ENLEM, boylam=BOYLAM + 9 * METRE_BOYLAM,
                           aciklama="TEST: çukur 2"))
kume_idler.append(s3["kume_id"])
kontrol("Yakın çukur aynı kümede + uyarı", s3["kume_id"] == s1["kume_id"] and len(s3["kok_neden_uyarilari"]) == 1,
        s3["kok_neden_uyarilari"])

s4 = kaydet_ve_kumele(dict(sinif="cukur_yuzeysel", enlem=ENLEM + 40 * METRE_ENLEM,
                           boylam=BOYLAM + 12 * METRE_BOYLAM, aciklama="TEST: uzak çukur"))
kume_idler.append(s4["kume_id"])
kontrol("40 m uzak çukur: uyarı yok", s4["kok_neden_uyarilari"] == [], s4["kok_neden_uyarilari"])

with baglan() as conn, conn.cursor() as cur:
    cur.execute("DELETE FROM ihbarlar WHERE aciklama LIKE 'TEST:%%'")
    cur.execute("DELETE FROM kumeler WHERE id = ANY(%s)", (list(set(kume_idler)),))
conn.close()

print("\nTÜM TESTLER GEÇTİ" if hata == 0 else f"\n{hata} TEST BAŞARISIZ")
raise SystemExit(1 if hata else 0)  # CI başarısızlığı görsün
