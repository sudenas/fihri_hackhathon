"""Adım 4 testi: kritik nokta yakınlık puanı (0-20).

Senaryo (koordinatlar kritik_noktalar tablosundan alınır):
  1) Bir hastanenin ~30 m kuzeyi               -> 20
  2) Ana yol üzerinde, okul/hastaneden >500 m  -> 10
  3) İlçe dışında (kritik nokta yok)          -> 0
Ayrıca eşik fonksiyonu sınır değerlerde denenir. Test kendi eklediği satırları siler.
"""
from kumeleme import YAKINLIK_ESIKLERI, _esik_puani, kaydet_ve_kumele
from veritabani import baglan

METRE_ENLEM = 1 / 111_320

with baglan() as conn, conn.cursor() as cur:
    cur.execute("SELECT ST_Y(geom::geometry), ST_X(geom::geometry) FROM kritik_noktalar "
                "WHERE tur = 'hastane' LIMIT 1")
    h_enlem, h_boylam = cur.fetchone()
    # Ana yol köşe noktası: hiçbir hastane/okul/itfaiyeye 500 m'den yakın olmayan
    cur.execute("""
        SELECT ST_Y(p.geom), ST_X(p.geom)
        FROM (SELECT (ST_DumpPoints(geom::geometry)).geom FROM kritik_noktalar WHERE tur = 'ana_yol') p
        WHERE NOT EXISTS (SELECT 1 FROM kritik_noktalar k WHERE k.tur <> 'ana_yol'
                          AND ST_DWithin(k.geom, p.geom::geography, 500))
        LIMIT 1""")
    y_enlem, y_boylam = cur.fetchone()
conn.close()

testler = [
    ("Hastaneye ~30 m", dict(sinif="cukur_orta", enlem=h_enlem + 30 * METRE_ENLEM, boylam=h_boylam), 20),
    ("Ana yol üstünde", dict(sinif="elektrik_arizasi", enlem=y_enlem, boylam=y_boylam), 10),
    ("İlçe dışında", dict(sinif="su_arizasi", enlem=41.40, boylam=32.90), 0),
]

hata = 0
kume_idler = []
for ad, ihbar, beklenen in testler:
    sonuc = kaydet_ve_kumele(dict(ihbar, aciklama=f"TEST: {ad}"))
    kume_idler.append(sonuc["kume_id"])
    tamam = sonuc["kritik_yakinlik_puani"] == beklenen
    hata += not tamam
    print(f"{'OK  ' if tamam else 'HATA'} {ad:18s} puan={sonuc['kritik_yakinlik_puani']} (beklenen {beklenen})")

for mesafe, beklenen in [(50, 20), (50.1, 15), (150, 15), (300, 10), (500, 5), (501, 0)]:
    puan = _esik_puani(mesafe, YAKINLIK_ESIKLERI["nokta"])
    tamam = puan == beklenen
    hata += not tamam
    print(f"{'OK  ' if tamam else 'HATA'} eşik {mesafe:>5} m -> {puan}")

with baglan() as conn, conn.cursor() as cur:
    cur.execute("DELETE FROM ihbarlar WHERE aciklama LIKE 'TEST:%%'")
    cur.execute("DELETE FROM kumeler WHERE id = ANY(%s)", (kume_idler,))
conn.close()

print("\nTÜM TESTLER GEÇTİ" if hata == 0 else f"\n{hata} TEST BAŞARISIZ")
raise SystemExit(1 if hata else 0)  # CI başarısızlığı görsün
