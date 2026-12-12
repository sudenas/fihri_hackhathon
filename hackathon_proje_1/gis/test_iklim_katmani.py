"""İklim görevleri A, B, D testi (iklim_katmani.py). Ağ gerekmez: iklim/risk.py sahtesiyle değiştirilir.

Veritabanı gerekir (sağanak öncesi noktalar, dönem verisi). İlçe dışında (ENLEM, BOYLAM) kendi kümelerini
açar ve siler. Eğitilmiş modeller (models/*.joblib) ve pandas varsa risk.tahmin_et ağsız denenir, yoksa atlanır.
"""
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import iklim_katmani as ik
from cozum import kumeyi_coz
from kumeleme import kaydet_ve_kumele
from sorgular import kume_detay
from veritabani import baglan

ENLEM, BOYLAM = 41.45, 32.95
METRE_ENLEM = 1 / 111_320
hata = 0
kume_idler = []


def kontrol(ad, kosul, detay=""):
    global hata
    hata += not kosul
    print(f"{'OK  ' if kosul else 'HATA'} {ad:52s} {detay}")


# ---------------- saf fonksiyonlar (D) ----------------
BUGUN = date(2026, 12, 12)
hava = [{"gun": (BUGUN - timedelta(days=i)).isoformat(), "precipitation_sum": p, "temperature_2m_min": mn,
         "temperature_2m_max": mx}
        for i, p, mn, mx in [(8, 50.0, 5, 10),     # dönem dışı (7 günden eski)
                             (7, 4.0, -2, 3),      # yağışlı, donma-çözülme
                             (6, 0.0, -1, 2),      # kuru, donma-çözülme
                             (5, 12.5, 1, 8),      # yağışlı, en yağışlı
                             (4, 0.2, 2, 9),       # kuru (< 1 mm)
                             (3, 0.0, -3, -1),     # kuru, donlu ama çözülme yok
                             (2, 1.0, 0, 6),       # yağışlı (tam 1 mm), min 0 -> donma-çözülme değil
                             (1, None, None, 7),   # eksik veri
                             (0, 30.0, 1, 5)]]     # bugün: dönem dışı (yarım gün)
h = ik.hava_ozeti(hava, 7, BUGUN)
kontrol("Hava: 17,7 mm, 2 donma-çözülme, en yağışlı 5 gün önce",
        (h["yagis_mm"], h["donma_cozulme_gunu"], h["en_yagisli_gun"], h["gun_sayisi"])
        == (17.7, 2, (BUGUN - timedelta(days=5)).isoformat(), 7), h)
su = {(BUGUN - timedelta(days=7)).isoformat(): 3, (BUGUN - timedelta(days=5)).isoformat(): 2,
      (BUGUN - timedelta(days=3)).isoformat(): 1, BUGUN.isoformat(): 9}
y = ik.yagis_su_karsilastirmasi(hava, su, 7, BUGUN)
kontrol("Yağışlı 3 gün ort 1,67 / kuru 4 gün ort 0,25 / 6,7 kat",
        (y["yagisli_gun"], y["kuru_gun"], y["yagisli_gun_ort"], y["kuru_gun_ort"], y["kat"]) == (3, 4, 1.67, 0.25, 6.7), y)
kontrol("Kuru gün hiç su arızası yoksa kat None",
        ik.yagis_su_karsilastirmasi(hava, {}, 7, BUGUN)["kat"] is None)
kontrol("Yağışsız dönemde en yağışlı gün None",
        ik.hava_ozeti([{**g, "precipitation_sum": 0.0} for g in hava], 7, BUGUN)["en_yagisli_gun"] is None)


# ---------------- A) önbellek ve hata (iklim/risk.py sahtesiyle) ----------------
class SahteRisk:
    class RiskHatasi(Exception):
        pass

    def __init__(self):
        self.cagri, self.bozuk = 0, False

    def konum_riski(self, senaryo=None):
        self.cagri += 1
        if self.bozuk:
            raise self.RiskHatasi("ağ yok")
        uyari = senaryo == "saganak"
        return {"bozulma": {"bugun": {"tarih": "2026-12-12", "oran": 0.81, "seviye": "orta"}, "gunler": []},
                "sel": {"gunler": [], "uc_gun_icinde_uyari": uyari},
                "senaryo": {"ad": senaryo} if senaryo else None, "hava_kaynagi": "sahte"}


sahte = SahteRisk()
asil_risk = ik._risk
ik._risk = lambda: sahte
ik.onbellegi_temizle()
try:
    r1 = ik.iklim_riski()
    t0 = time.perf_counter()
    r2 = ik.iklim_riski()
    sure_ms = (time.perf_counter() - t0) * 1000
    kontrol("İkinci istek önbellekten (< 50 ms, 1 çağrı)", sahte.cagri == 1 and sure_ms < 50, f"{sure_ms:.2f} ms")
    r2["sel"]["oncelikli_noktalar"] = ["değişti"]
    kontrol("Dönen sonuç kopya (önbellek bozulmaz)", "oncelikli_noktalar" not in ik.iklim_riski()["sel"])
    s = ik.iklim_riski("saganak")
    kontrol("Senaryo ayrı önbellek anahtarı", sahte.cagri == 2 and s["sel"]["uc_gun_icinde_uyari"], sahte.cagri)

    ik.onbellegi_temizle()
    sahte.bozuk = True
    try:
        ik.iklim_riski()
        kontrol("Ağ yok -> IklimHatasi", False, "hata fırlatılmadı")
    except ik.IklimHatasi as e:
        kontrol("Ağ yok -> IklimHatasi", "ağ yok" in str(e), e)
    try:
        ik.iklim_riski()
    except ik.IklimHatasi:
        pass
    kontrol("Hata 60 sn önbellekte (ağ tekrar beklenmez)", sahte.cagri == 3, sahte.cagri)
finally:
    ik._risk = asil_risk
    ik.onbellegi_temizle()


# ---------------- B) sağanak öncesi noktalar + D) dönem verisi (veritabanı) ----------------
def ihbar(sinif, kuzey_m=0, **ek):
    return {"sinif": sinif, "enlem": ENLEM + kuzey_m * METRE_ENLEM, "boylam": BOYLAM, "hasar_siddeti_puani": 25,
            "aciliyet_puani": 5, "aciklama": "TEST: iklim", **ek}


try:
    su_k = kaydet_ve_kumele(ihbar("su_arizasi"))["kume_id"]
    cukur_k = kaydet_ve_kumele(ihbar("cukur_orta", 10, derinlik={"seviye": "orta", "malzeme_kg": 388}))["kume_id"]
    uzak_k = kaydet_ve_kumele(ihbar("cukur_yuzeysel", 300))["kume_id"]
    mazgal_k = kaydet_ve_kumele(ihbar("tikali_mazgal", 5, guven=None, hasar_siddeti_puani=22))["kume_id"]
    mazgal2 = kaydet_ve_kumele(ihbar("tikali_mazgal", 7, guven=None, hasar_siddeti_puani=22))
    kapali_mazgal = kaydet_ve_kumele(ihbar("tikali_mazgal", 600, guven=None))["kume_id"]
    kume_idler += [su_k, cukur_k, uzak_k, mazgal_k, kapali_mazgal]
    kumeyi_coz(kapali_mazgal, "TEST")

    kontrol("Tıkalı mazgal ayrı küme (su arızasıyla birleşmez)", mazgal_k != su_k)
    kontrol("Yakındaki 2. mazgal ihbarı aynı kümeye", mazgal2["kume_id"] == mazgal_k and mazgal2["bildirim_sayisi"] == 2,
            (mazgal2["kume_id"], mazgal2["bildirim_sayisi"]))
    md = kume_detay(mazgal_k)
    kontrol("Mazgal: Su ve Kanalizasyon İdaresi, kategori mazgal",
            (md["birim"], md["kategori"]) == ("Su ve Kanalizasyon İdaresi", "mazgal"), (md["birim"], md["kategori"]))

    noktalar = {n["kume_id"]: n for n in ik.saganak_oncesi_noktalar(limit=500)}
    kontrol("Açık tıkalı mazgal listede", mazgal_k in noktalar and noktalar[mazgal_k]["neden"].startswith("Tıkalı mazgal"),
            noktalar.get(mazgal_k, {}).get("neden"))
    kontrol("Açık su arızası listede DEĞİL (ayrı iş)", su_k not in noktalar)
    kontrol("Kök neden uyarılı çukur listede DEĞİL", cukur_k not in noktalar and uzak_k not in noktalar)
    kontrol("Kapalı mazgal listede değil", kapali_mazgal not in noktalar)
    kontrol("Listede yalnız tikali_mazgal", all(n["sinif"] == "tikali_mazgal" for n in noktalar.values()),
            sorted({n["sinif"] for n in noktalar.values()}))
    kontrol("Kişisel veri yok", all("telefon" not in n for n in noktalar.values()))

    d = kume_detay(cukur_k)
    kontrol("kume_detay karbonu ölçümden (388 kg)",
            d["karbon"] and d["karbon"]["malzeme_kg"] == 388 and d["karbon"]["olcum"] == "derinlik modeli", d["karbon"])
    kontrol("Su arızasında karbon None", kume_detay(su_k)["karbon"] is None)

    dv = ik.donem_verisi(7)
    bugun = datetime.now(ik.TR).date().isoformat()  # sorgu da Türkiye saatine göre sayar
    kontrol("Dönem: bugün su ihbarı sayıldı", dv["su_gunluk"].get(bugun, 0) >= 2, dv["su_gunluk"])
    benim = [k for k in dv["karbon_kumeleri"] if k["malzeme_kg"] == 388]
    kontrol("Dönem: ölçümlü çukur karbon listesinde", len(benim) >= 1, benim[:1])
    kumeyi_coz(uzak_k, "TEST")
    dv2 = ik.donem_verisi(7)
    kontrol("Dönem: kapatılan çukur donemde_cozuldu",
            sum(k["donemde_cozuldu"] for k in dv2["karbon_kumeleri"]) > sum(k["donemde_cozuldu"] for k in dv["karbon_kumeleri"]))

    # iklim_analizi: hava ve risk sahte, dönem verisi gerçek
    asil_hava, asil_riski = ik._hava_gunleri, ik.iklim_riski
    ik._hava_gunleri = lambda: hava
    ik.iklim_riski = lambda senaryo=None: {"bozulma": {"bugun": {"seviye": "orta", "oran": 0.81}},
                                          "sel": {"uc_gun_icinde_uyari": False}, "hava_kaynagi": "sahte"}
    try:
        a = ik.iklim_analizi(7, bugun=BUGUN)
        kontrol("Analiz: alanlar tam", set(a) >= {"hava", "bozulma_bugun", "sel_uyarisi_3_gun",
                                                  "yagisli_gunlerde_su_arizasi", "karbon"}, sorted(a))
        kontrol("Analiz: bozulma {seviye, oran}", a["bozulma_bugun"] == {"seviye": "orta", "oran": 0.81})
        kontrol("Analiz: karbon toplamı > 0", a["karbon"]["cozulen_cukur_co2e_kg"] > 0
                and a["karbon"]["acik_cukur_erken_onarim_kazanci_kg"] > 0, a["karbon"])

        def ag_yok():
            raise ik.IklimHatasi("ağ yok")
        ik._hava_gunleri = ag_yok
        a = ik.iklim_analizi(7, donem={"su_gunluk": {}, "karbon_kumeleri": []})
        kontrol("Ağ yok: hata + karbon (sıfır), çökme yok",
                a["hata"] == "İklim verisi alınamadı" and a["karbon"]["cozulen_cukur_co2e_kg"] == 0, a)
    finally:
        ik._hava_gunleri, ik.iklim_riski = asil_hava, asil_riski
finally:
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM ihbarlar WHERE kume_id = ANY(%s)", (kume_idler,))
        cur.execute("DELETE FROM kumeler WHERE id = ANY(%s)", (kume_idler,))
    conn.close()


# ---------------- gerçek modeller (varsa): risk.tahmin_et ağsız ----------------
modeller = Path(__file__).resolve().parent.parent / "models"
if not all((modeller / f"{m}.joblib").exists() for m in ("bozulma_risk", "sel_risk")):
    print("ATLANDI risk.tahmin_et: models/bozulma_risk.joblib ve sel_risk.joblib yok (Colab'da eğitilir)")
else:
    try:
        import pandas as pd
        risk = ik._risk()
    except (ImportError, ik.IklimHatasi) as e:
        print("ATLANDI risk.tahmin_et:", e)
    else:
        gunler = pd.date_range(pd.Timestamp.today().normalize() - pd.Timedelta(days=92), periods=108)
        gunluk = pd.DataFrame({"gun": gunler.strftime("%Y-%m-%d"), "temperature_2m_max": 4.0, "temperature_2m_min": -2.0,
                               "temperature_2m_mean": 1.0, "precipitation_sum": 2.0, "rain_sum": 2.0,
                               "snowfall_sum": 0.0})
        saatler = pd.date_range(gunler[0], periods=108 * 24, freq="h")
        saatlik = pd.DataFrame({"zaman": saatler.strftime("%Y-%m-%dT%H:%M"), "precipitation": 2.0 / 24})
        try:
            t = risk.tahmin_et(gunluk, saatlik)
            seviyeler = {"dusuk", "orta", "yuksek"}
            kontrol("risk.tahmin_et: bozulma ve sel seviyeleri",
                    t["bozulma"]["bugun"]["seviye"] in seviyeler and all(g["seviye"] in seviyeler for g in t["sel"]["gunler"])
                    and isinstance(t["sel"]["uc_gun_icinde_uyari"], bool), t["bozulma"]["bugun"])
            g, s = risk.senaryo_uygula(gunluk, saatlik, "saganak")
            kontrol("Sağanak senaryosu 3 gün içinde uyarı verir", risk.tahmin_et(g, s)["sel"]["uc_gun_icinde_uyari"])
        except risk.RiskHatasi as e:
            print("ATLANDI risk.tahmin_et:", e)

print("\nTÜM TESTLER GEÇTİ" if hata == 0 else f"\n{hata} TEST BAŞARISIZ")
raise SystemExit(1 if hata else 0)  # CI başarısızlığı görsün
