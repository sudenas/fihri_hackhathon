"""Adım 3 testi: 15 m tekilleştirmesi doğru çalışıyor mu?

Senaryo (Karabük merkezi civarı):
  1) Çukur ihbarı                       -> yeni küme
  2) İlkinden ~5 m uzakta çukur ihbarı   -> aynı kümeye eklenmeli (sayaç 2)
  3) İlkinden ~5 m uzakta SU arızası     -> farklı kategori, yeni küme
  4) İlkinden ~100 m uzakta çukur ihbarı -> uzak, yeni küme
Test bitince kendi eklediği satırları siler.
"""
from kumeleme import kaydet_ve_kumele
from veritabani import baglan

ENLEM, BOYLAM = 41.20610, 32.62040
METRE_ENLEM = 1 / 111_320  # 1 metre kaç derece enlem eder (yaklaşık)

testler = [
    ("Çukur",            dict(sinif="cukur_orta", enlem=ENLEM, boylam=BOYLAM, hasar_siddeti_puani=25), True, 1),
    ("5 m yakında çukur", dict(sinif="cukur_derin_cokme", enlem=ENLEM + 5 * METRE_ENLEM, boylam=BOYLAM,
                               hasar_siddeti_puani=38, tadilat_talimati="Zemin Etüdü / Altyapı Kontrolü + Sıcak Asfalt"), False, 2),
    ("5 m yakında su",    dict(sinif="su_arizasi", enlem=ENLEM + 5 * METRE_ENLEM, boylam=BOYLAM, hasar_siddeti_puani=30), True, 1),
    ("100 m uzakta çukur", dict(sinif="cukur_yuzeysel", enlem=ENLEM + 100 * METRE_ENLEM, boylam=BOYLAM, hasar_siddeti_puani=10), True, 1),
]

kume_idler = []
hata = 0
for ad, ihbar, beklenen_yeni, beklenen_sayi in testler:
    sonuc = kaydet_ve_kumele(dict(ihbar, aciklama=f"TEST: {ad}"))
    kume_idler.append(sonuc["kume_id"])
    tamam = sonuc["yeni_mi"] == beklenen_yeni and sonuc["bildirim_sayisi"] == beklenen_sayi
    hata += not tamam
    print(f"{'OK  ' if tamam else 'HATA'} {ad:20s} kume_id={sonuc['kume_id']:<4} "
          f"yeni_mi={sonuc['yeni_mi']!s:5s} bildirim_sayisi={sonuc['bildirim_sayisi']}  birim={sonuc['birim']}")

# 2. ihbar daha ağır olduğu için kümenin sınıfı cukur_derin_cokme olmalı
with baglan() as conn, conn.cursor() as cur:
    cur.execute("SELECT sinif, hasar_siddeti_puani FROM kumeler WHERE id = %s", (kume_idler[0],))
    sinif, hasar = cur.fetchone()
    tamam = sinif == "cukur_derin_cokme" and hasar == 38
    hata += not tamam
    print(f"{'OK  ' if tamam else 'HATA'} Kümenin en ağır sınıfı: {sinif} (hasar {hasar})")

    # Temizlik: testin eklediği satırları sil
    cur.execute("DELETE FROM ihbarlar WHERE aciklama LIKE 'TEST:%%'")
    cur.execute("DELETE FROM kumeler WHERE id = ANY(%s)", (list(set(kume_idler)),))
conn.close()

print("\nTÜM TESTLER GEÇTİ" if hata == 0 else f"\n{hata} TEST BAŞARISIZ")
raise SystemExit(1 if hata else 0)  # CI başarısızlığı görsün
