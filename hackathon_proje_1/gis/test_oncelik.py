"""Adım 6 testi: öncelik skoru, seviye ve bildirim_gonder.

Kritik noktalardan uzak (ilçe dışı) bir noktada yakınlık 0 olur, skor elle hesaplanabilir.
Test kendi eklediği satırları siler.
"""
from kumeleme import kaydet_ve_kumele, oncelik_seviyesi, tekrar_puani
from veritabani import baglan

ENLEM, BOYLAM = 41.40, 32.90
METRE_ENLEM = 1 / 111_320
hata = 0
kume_idler = []


def kontrol(ad, kosul, detay):
    global hata
    hata += not kosul
    print(f"{'OK  ' if kosul else 'HATA'} {ad:38s} {detay}")


# Saf fonksiyonlar
for n, beklenen in [(1, 0), (2, 5), (4, 15), (6, 25), (50, 25)]:
    kontrol(f"tekrar_puani({n})", tekrar_puani(n) == beklenen, tekrar_puani(n))
for skor, beklenen in [(75, "P1"), (74, "P2"), (50, "P2"), (49, "P3")]:
    kontrol(f"oncelik_seviyesi({skor})", oncelik_seviyesi(skor) == beklenen, oncelik_seviyesi(skor))
# #20: anında bildirim giden sınıflar en az P2
for skor, sinif, beklenen in [(38, "cukur_derin_cokme", "P2"), (40, "elektrik_arizasi", "P2"),
                              (80, "elektrik_arizasi", "P1"), (30, "su_arizasi", "P3")]:
    kontrol(f"oncelik_seviyesi({skor}, {sinif})", oncelik_seviyesi(skor, sinif) == beklenen,
            oncelik_seviyesi(skor, sinif))

# 1) Yüzeysel çukur: 10 + 0 + 0 + 3 = 13 -> P3, bildirim yok
s = kaydet_ve_kumele(dict(sinif="cukur_yuzeysel", enlem=ENLEM, boylam=BOYLAM,
                          hasar_siddeti_puani=10, aciliyet_puani=3, aciklama="TEST: 1"))
kume_idler.append(s["kume_id"])
kontrol("Yüzeysel çukur 13 / P3 / bildirim yok",
        (s["oncelik_skoru"], s["oncelik_seviyesi"], s["bildirim_gonder"]) == (13, "P3", False),
        (s["oncelik_skoru"], s["oncelik_seviyesi"], s["bildirim_gonder"]))

# 2) Aynı yere 4 bildirim daha, biri orta çukur (hasar 30, aciliyet 12): 30 + 20 + 0 + 12 = 62 -> P2
for i in range(4):
    s = kaydet_ve_kumele(dict(sinif="cukur_orta" if i == 3 else "cukur_yuzeysel", enlem=ENLEM, boylam=BOYLAM,
                              hasar_siddeti_puani=30 if i == 3 else 10,
                              aciliyet_puani=12 if i == 3 else 3, aciklama="TEST: 2"))
kontrol("5 bildirimli orta çukur 62 / P2",
        (s["bildirim_sayisi"], s["oncelik_skoru"], s["oncelik_seviyesi"], s["bildirim_gonder"]) == (5, 62, "P2", False),
        (s["bildirim_sayisi"], s["oncelik_skoru"], s["oncelik_seviyesi"], s["bildirim_gonder"]))

# 3) 6. bildirim derin çökme (hasar 38, aciliyet 15): 38 + 25 + 0 + 15 = 78 -> P1, bildirim var
s = kaydet_ve_kumele(dict(sinif="cukur_derin_cokme", enlem=ENLEM, boylam=BOYLAM,
                          hasar_siddeti_puani=38, aciliyet_puani=15, aciklama="TEST: 3"))
kontrol("Derin çökme 78 / P1 / bildirim var",
        (s["oncelik_skoru"], s["oncelik_seviyesi"], s["bildirim_gonder"]) == (78, "P1", True),
        (s["oncelik_skoru"], s["oncelik_seviyesi"], s["bildirim_gonder"]))
with baglan() as conn, conn.cursor() as cur:
    cur.execute("SELECT oncelik_skoru, oncelik_seviyesi FROM kumeler WHERE id = %s", (s["kume_id"],))
    db = cur.fetchone()
conn.close()
kontrol("Skor kümeye yazıldı", db == (78, "P1"), db)

# 4) Düşük skorlu elektrik arızası yine de bildirim gönderir; seviyesi en az P2 (#20)
s = kaydet_ve_kumele(dict(sinif="elektrik_arizasi", enlem=ENLEM + 100 * METRE_ENLEM, boylam=BOYLAM,
                          hasar_siddeti_puani=15, aciliyet_puani=5, aciklama="TEST: 4"))
kume_idler.append(s["kume_id"])
kontrol("Elektrik 20 / P2 (taban) ve bildirim var",
        (s["oncelik_skoru"], s["oncelik_seviyesi"], s["bildirim_gonder"]) == (20, "P2", True),
        (s["oncelik_skoru"], s["oncelik_seviyesi"], s["bildirim_gonder"]))

# Sözleşme anahtarları
beklenen_anahtarlar = {"kume_id", "yeni_mi", "bildirim_sayisi", "kritik_yakinlik_puani", "kok_neden_uyarilari",
                       "oncelik_skoru", "oncelik_seviyesi", "birim", "bildirim_gonder"}
kontrol("Sözleşme anahtarları", set(s) == beklenen_anahtarlar, sorted(set(s) ^ beklenen_anahtarlar))

with baglan() as conn, conn.cursor() as cur:
    cur.execute("DELETE FROM ihbarlar WHERE aciklama LIKE 'TEST:%%'")
    cur.execute("DELETE FROM kumeler WHERE id = ANY(%s)", (list(set(kume_idler)),))
conn.close()

print("\nTÜM TESTLER GEÇTİ" if hata == 0 else f"\n{hata} TEST BAŞARISIZ")
raise SystemExit(1 if hata else 0)  # CI başarısızlığı görsün
