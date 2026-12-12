"""Adım 7 testi: DBSCAN yoğun arıza bölgeleri.

Senaryo (ilçe dışı test noktası):
  - 4 çukur, aralarında ~30 m (15 m'den uzak -> 4 ayrı küme) + bunların yanında 1 su arızası
      -> 5 arızalı tek bölge
  - İlk çukura 2 tekrar bildirim -> bölgenin bildirim_sayisi 7, arıza_sayisi yine 5
  - 600 m uzakta 2 çukur -> 3'ten az, bölge oluşturmaz (gürültü)
  - birim="Su ve Kanalizasyon İdaresi" filtresiyle tek su arızası bölge oluşturmaz
Test kendi eklediği satırları siler.
"""
import math

from kumeleme import kaydet_ve_kumele
from veritabani import baglan
from yogun_bolgeler import yogun_bolgeler

ENLEM, BOYLAM = 41.40, 32.90
METRE_ENLEM = 1 / 111_320
METRE_BOYLAM = 1 / (111_320 * math.cos(math.radians(ENLEM)))
hata = 0
kume_idler = set()


def ekle(sinif, dx_m, dy_m):
    s = kaydet_ve_kumele(dict(sinif=sinif, enlem=ENLEM + dy_m * METRE_ENLEM, boylam=BOYLAM + dx_m * METRE_BOYLAM,
                              hasar_siddeti_puani=20, aciklama="TEST: yoğun"))
    kume_idler.add(s["kume_id"])


def kontrol(ad, kosul, detay):
    global hata
    hata += not kosul
    print(f"{'OK  ' if kosul else 'HATA'} {ad:34s} {detay}")


def test_bolgeleri(**kw):
    return [f for f in yogun_bolgeler(**kw)["features"] if set(f["properties"]["kume_idler"]) <= kume_idler]


for i in range(4):
    ekle("cukur_orta", i * 30, 0)
ekle("su_arizasi", 45, 25)
ekle("cukur_orta", 0, 2)   # tekrar bildirimler (aynı kümeye)
ekle("cukur_orta", 2, 0)
ekle("cukur_orta", 600, 600)
ekle("cukur_orta", 630, 600)

bolgeler = test_bolgeleri()
kontrol("Tek bölge oluştu", len(bolgeler) == 1, len(bolgeler))
if bolgeler:
    p = bolgeler[0]["properties"]
    kontrol("Bölgede 5 farklı arıza", p["ariza_sayisi"] == 5, p["ariza_sayisi"])
    kontrol("Bölgede 7 bildirim", p["bildirim_sayisi"] == 7, p["bildirim_sayisi"])
    kontrol("Kategoriler", p["kategoriler"] == {"cukur": 4, "su": 1}, p["kategoriler"])
    kontrol("Geometri Polygon", bolgeler[0]["geometry"]["type"] == "Polygon", bolgeler[0]["geometry"]["type"])

kontrol("Su birimi filtresi: bölge yok", test_bolgeleri(birim="Su ve Kanalizasyon İdaresi") == [], "")

with baglan() as conn, conn.cursor() as cur:
    cur.execute("DELETE FROM ihbarlar WHERE aciklama LIKE 'TEST:%%'")
    cur.execute("DELETE FROM kumeler WHERE id = ANY(%s)", (list(kume_idler),))
conn.close()

print("\nTÜM TESTLER GEÇTİ" if hata == 0 else f"\n{hata} TEST BAŞARISIZ")
raise SystemExit(1 if hata else 0)  # CI başarısızlığı görsün
