"""Düzeltildi akışı testi (cozum.py, #19/#20): küme kapatma, SMS listesi, yakında düzeltilmiş küme.

İlçe dışında (ENLEM, BOYLAM) çalışır; test kendi eklediği satırları siler.
"""
from cozum import ZatenKapali, kumeyi_coz, sms_gonderildi, yakin_cozulen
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
    kontrol("telefon_var / telefon_sayisi", [i["telefon_var"] for i in detay["ihbarlar"]] == [True, False, False]
            and detay["telefon_sayisi"] == 1, (detay["telefon_sayisi"], [i["telefon_var"] for i in detay["ihbarlar"]]))

    # Henüz kimse düzeltmedi: soru sorulmaz
    kontrol("Açık kümede yakin_cozulen None", yakin_cozulen("cukur_orta", ENLEM, BOYLAM) is None)

    # Düzeltildi
    c = kumeyi_coz(kume_id, "TEST: asfalt yamandı")
    kontrol("Küme kapandı", c is not None and c["kume_id"] == kume_id, c)
    kontrol("SMS listesinde yalnız izinli ihbar",
            c and [b["telefon"] for b in c["telefonlar"]] == [TELEFON], c and c["telefonlar"])
    kontrol("Açık listeden çıktı", all(k["id"] != kume_id for k in kumeleri_listele()))
    d = kume_detay(kume_id)
    kontrol("Detayda durum/çözüm notu", (d["durum"], d["cozum_notu"]) == ("kapali", "TEST: asfalt yamandı"),
            (d["durum"], d["cozum_notu"]))

    kontrol("Kapalı listede en üstte", kumeleri_listele(durum="kapali")[0]["id"] == kume_id)

    # SMS kuyruğa alınınca numara silinir (KVKK)
    sms_gonderildi([b["ihbar_id"] for b in c["telefonlar"]])
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM ihbarlar WHERE kume_id = %s AND telefon IS NOT NULL", (kume_id,))
        kalan = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM ihbarlar WHERE kume_id = %s AND bildirim_gonderildi IS NOT NULL", (kume_id,))
        gonderilen = cur.fetchone()[0]
    conn.close()
    kontrol("SMS sonrası numara silindi", (kalan, gonderilen) == (0, 1), (kalan, gonderilen))

    # İkinci kapatma: ZatenKapali; çözülme zamanı ve not korunur
    try:
        kumeyi_coz(kume_id)
        kontrol("2. kapatma ZatenKapali", False, "hata yok")
    except ZatenKapali:
        kontrol("2. kapatma ZatenKapali", True)
    d2 = kume_detay(kume_id)
    kontrol("Çözülme zamanı ve not korunuyor",
            d2["cozulme_zamani"] == d["cozulme_zamani"] and d2["cozum_notu"] == "TEST: asfalt yamandı")

    # Yakında düzeltilmiş: 10 m içinde aynı kategori bulunur; 100 m ötede ve başka kategoride bulunmaz
    y = yakin_cozulen("cukur_yuzeysel", ENLEM + 10 * METRE_ENLEM, BOYLAM)
    kontrol("10 m içinde düzeltilmiş çukur bulunuyor", y and y["kume_id"] == kume_id, y)
    kontrol("100 m ötede None", yakin_cozulen("cukur_orta", ENLEM + 100 * METRE_ENLEM, BOYLAM) is None)
    kontrol("Başka kategori (su) None", yakin_cozulen("su_arizasi", ENLEM, BOYLAM) is None)
    kontrol("Bilinmeyen sınıf None", yakin_cozulen("yangin", ENLEM, BOYLAM) is None)

    # 14 günden eski çözüm sayılmaz
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("UPDATE kumeler SET cozulme_zamani = now() - interval '15 days' WHERE id = %s", (kume_id,))
    conn.close()
    kontrol("15 gün önce düzeltilen None", yakin_cozulen("cukur_orta", ENLEM, BOYLAM) is None)
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("UPDATE kumeler SET cozulme_zamani = now() WHERE id = %s", (kume_id,))
    conn.close()

    # Yeniden bozulma: aynı noktaya yeni ihbar yeni küme açar ve öncekine bağlanır
    yeni = kaydet_ve_kumele(ihbar(onceki_kume_id=kume_id))
    kume_idler.append(yeni["kume_id"])
    kontrol("Kapalı kümeye eklenmez, yeni küme açılır", yeni["yeni_mi"] and yeni["kume_id"] != kume_id,
            (yeni["yeni_mi"], yeni["kume_id"]))
    yd = kume_detay(yeni["kume_id"])
    kontrol("Yeni küme öncekine bağlı", yd["onceki_kume_id"] == kume_id and yd["onceki_cozulme_zamani"] == kume_detay(kume_id)["cozulme_zamani"],
            (yd["onceki_kume_id"], yd["onceki_cozulme_zamani"]))
    kontrol("Açık küme varken soru sorulmaz", yakin_cozulen("cukur_orta", ENLEM, BOYLAM) is None)
finally:
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM ihbarlar WHERE kume_id = ANY(%s)", (kume_idler,))
        cur.execute("DELETE FROM kumeler WHERE id = ANY(%s)", (kume_idler,))
    conn.close()

print("\nTÜM TESTLER GEÇTİ" if hata == 0 else f"\n{hata} TEST BAŞARISIZ")
raise SystemExit(1 if hata else 0)  # CI başarısızlığı görsün
