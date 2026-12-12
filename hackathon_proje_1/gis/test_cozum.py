"""Düzeltildi akışı testi (cozum.py, #19): küme kapatma, SMS listesi, yakında düzeltilmiş küme.

İlçe dışında (ENLEM, BOYLAM) çalışır; test kendi eklediği satırları siler.
"""
from cozum import bildirim_gonderildi_isaretle, kumeyi_coz, yakinda_duzeltilmis
from kumeleme import kaydet_ve_kumele
from sorgular import kume_detay, kumeleri_listele
from veritabani import baglan

ENLEM, BOYLAM = 41.43, 32.93
METRE_ENLEM = 1 / 111_320
TELEFON = "+905550000000"
hata = 0
kume_idler = []


def kontrol(ad, kosul, detay=""):
    global hata
    hata += not kosul
    print(f"{'OK  ' if kosul else 'HATA'} {ad:46s} {detay}")


def ihbar(**ek):
    return {"sinif": "cukur_orta", "enlem": ENLEM, "boylam": BOYLAM, "hasar_siddeti_puani": 25,
            "aciliyet_puani": 5, "aciklama": "TEST: cozum", **ek}


try:
    # Olmayan küme: hata değil None (backend 404 döner)
    try:
        sonuc = kumeyi_coz(999_999_999)
        kontrol("Olmayan küme -> None", sonuc is None, sonuc)
    except Exception as e:  # noqa: BLE001
        kontrol("Olmayan küme -> None", False, f"{type(e).__name__}: {e}")

    # 3 ihbar: izinli+telefon, telefonlu ama izinsiz, telefonsuz
    a = kaydet_ve_kumele(ihbar(telefon=TELEFON, bildirim_izni=True))
    kume_id = a["kume_id"]
    kume_idler.append(kume_id)
    kaydet_ve_kumele(ihbar(telefon="+905551111111", bildirim_izni=False))
    kaydet_ve_kumele(ihbar())

    with baglan() as conn, conn.cursor() as cur:
        cur.execute("SELECT telefon, bildirim_izni FROM ihbarlar WHERE kume_id = %s ORDER BY id", (kume_id,))
        satirlar = cur.fetchall()
    conn.close()
    kontrol("Telefon yalnızca izinle saklanıyor",
            satirlar == [(TELEFON, True), (None, False), (None, False)], satirlar)

    detay = kume_detay(kume_id)
    kontrol("Panel detayında telefon yok",
            all("telefon" not in i for i in detay["ihbarlar"]), list(detay["ihbarlar"][0]))

    # Henüz kimse düzeltmedi: soru sorulmaz
    kontrol("Açık kümede yakinda_duzeltilmis None", yakinda_duzeltilmis("cukur_orta", ENLEM, BOYLAM) is None)

    # Düzeltildi
    c = kumeyi_coz(kume_id, "TEST: asfalt yamandı")
    kontrol("Küme kapandı, zaten_kapaliydi False", c and c["zaten_kapaliydi"] is False, c and c["zaten_kapaliydi"])
    kontrol("Bildirilecek yalnız izinli ihbar",
            c and [b["telefon"] for b in c["bildirilecekler"]] == [TELEFON], c and c["bildirilecekler"])
    kontrol("Açık listeden çıktı", all(k["id"] != kume_id for k in kumeleri_listele()))
    d = kume_detay(kume_id)
    kontrol("Detayda durum/çözüm notu", (d["durum"], d["cozum_notu"]) == ("kapali", "TEST: asfalt yamandı"),
            (d["durum"], d["cozum_notu"]))

    # SMS gönderildi işaretlenince ikinci kapatmada tekrar listelenmez; çözülme zamanı korunur
    bildirim_gonderildi_isaretle([b["ihbar_id"] for b in c["bildirilecekler"]])
    c2 = kumeyi_coz(kume_id)
    kontrol("2. kapatma: zaten kapalı, SMS listesi boş",
            c2["zaten_kapaliydi"] and c2["bildirilecekler"] == [], (c2["zaten_kapaliydi"], c2["bildirilecekler"]))
    kontrol("Çözülme zamanı ve not korunuyor",
            c2["cozulme_zamani"] == c["cozulme_zamani"] and kume_detay(kume_id)["cozum_notu"] == "TEST: asfalt yamandı")

    # Yakında düzeltilmiş: 10 m içinde aynı kategori bulunur; 100 m ötede ve başka kategoride bulunmaz
    y = yakinda_duzeltilmis("cukur_yuzeysel", ENLEM + 10 * METRE_ENLEM, BOYLAM)
    kontrol("10 m içinde düzeltilmiş çukur bulunuyor", y and y["kume_id"] == kume_id, y)
    kontrol("100 m ötede None", yakinda_duzeltilmis("cukur_orta", ENLEM + 100 * METRE_ENLEM, BOYLAM) is None)
    kontrol("Başka kategori (su) None", yakinda_duzeltilmis("su_arizasi", ENLEM, BOYLAM) is None)
    kontrol("Bilinmeyen sınıf None", yakinda_duzeltilmis("yangin", ENLEM, BOYLAM) is None)

    # 14 günden eski çözüm sayılmaz
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("UPDATE kumeler SET cozulme_zamani = now() - interval '15 days' WHERE id = %s", (kume_id,))
    conn.close()
    kontrol("15 gün önce düzeltilen None", yakinda_duzeltilmis("cukur_orta", ENLEM, BOYLAM) is None)
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("UPDATE kumeler SET cozulme_zamani = now() WHERE id = %s", (kume_id,))
    conn.close()

    # Yeniden bozulma: aynı noktaya yeni ihbar yeni küme açar ve öncekine bağlanır
    yeni = kaydet_ve_kumele(ihbar(onceki_kume_id=kume_id))
    kume_idler.append(yeni["kume_id"])
    kontrol("Kapalı kümeye eklenmez, yeni küme açılır", yeni["yeni_mi"] and yeni["kume_id"] != kume_id,
            (yeni["yeni_mi"], yeni["kume_id"]))
    kontrol("Yeni küme öncekine bağlı", kume_detay(yeni["kume_id"])["onceki_kume_id"] == kume_id)
    kontrol("Açık küme varken soru sorulmaz", yakinda_duzeltilmis("cukur_orta", ENLEM, BOYLAM) is None)
finally:
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM ihbarlar WHERE kume_id = ANY(%s)", (kume_idler,))
        cur.execute("DELETE FROM kumeler WHERE id = ANY(%s)", (kume_idler,))
    conn.close()

print("\nTÜM TESTLER GEÇTİ" if hata == 0 else f"\n{hata} TEST BAŞARISIZ")
raise SystemExit(1 if hata else 0)  # CI başarısızlığı görsün
