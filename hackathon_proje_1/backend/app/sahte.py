"""SAHTE (mock) modüller. Kişi 2 ve Kişi 3'ün gerçek kodu gelene kadar akışı ayakta tutar.

Gerçek sürümler gelince moduller.py onları otomatik kullanır; bu dosyaya dokunmaya gerek yok.
"""
import math
import threading

# ---------------- Kişi 2 yerine: aciliyet ----------------
_RISK = {"kıvılcım": 6, "açık kablo": 6, "kablo sark": 5, "elektrik çarp": 6, "yangın": 6,
         "su fışkır": 5, "patla": 4, "taşkın": 4, "su bastı": 4,
         "araç battı": 5, "kaza": 5, "düştü": 4, "yaralı": 6,
         "okul": 3, "hastane": 3, "çocuk": 3, "yaşlı": 3, "gece": 2, "acil": 2}
_KATEGORI_IPUCU = {"elektrik_arizasi": ["kıvılcım", "kablo", "direk", "elektrik", "trafo", "lamba"],
                   "su_arizasi": ["su", "boru", "mazgal", "kanalizasyon", "taşkın"],
                   "cukur": ["çukur", "asfalt", "yol çöktü", "göçük"],
                   "kaldirim_tabela_hasari": ["kaldırım", "tabela", "levha", "bordür"]}


def aciliyet(aciklama, yolo_sinif):
    m = (aciklama or "").lower()
    bulunan = [k for k in _RISK if k in m]
    puan = min(15, sum(_RISK[k] for k in bulunan))
    ana = "cukur" if (yolo_sinif or "").startswith("cukur") else yolo_sinif
    metin_kat = {k for k, ip in _KATEGORI_IPUCU.items() if any(i in m for i in ip)}
    celiski = bool(metin_kat) and ana is not None and ana not in metin_kat
    return {"aciliyet_puani": puan, "risk_ifadeleri": bulunan, "celiski": celiski,
            "celiski_aciklama": (f"Açıklama {', '.join(sorted(metin_kat))} diyor, fotoğraf {ana} gösteriyor; inceleme gerekli."
                                 if celiski else ""),
            "kaynak": "sahte"}


# ---------------- Kişi 3 yerine: kayıt + kümeleme ----------------
_kumeler = {}
_kilit = threading.Lock()
YARICAP_M, KOK_NEDEN_M = 15, 20


def _mesafe(a1, b1, a2, b2):
    R = 6371000
    p1, p2 = math.radians(a1), math.radians(a2)
    dp, dl = p2 - p1, math.radians(b2 - b1)
    x = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(x))


def _skor(k):
    tekrar = min(25, (k["bildirim_sayisi"] - 1) * 5)
    s = k["hasar_siddeti_puani"] + tekrar + k["kritik_yakinlik_puani"] + k["aciliyet_puani"]
    return min(100, s)


def _seviye(s):
    return "P1" if s >= 75 else ("P2" if s >= 50 else "P3")


def kaydet_ve_kumele(ihbar):
    with _kilit:
        yakin = [k for k in _kumeler.values() if k["ana_kategori"] == ihbar["ana_kategori"] and k["durum"] == "acik"
                 and _mesafe(k["enlem"], k["boylam"], ihbar["enlem"], ihbar["boylam"]) <= YARICAP_M]
        if yakin:
            k = min(yakin, key=lambda k: _mesafe(k["enlem"], k["boylam"], ihbar["enlem"], ihbar["boylam"]))
            n = k["bildirim_sayisi"]
            k["enlem"] = (k["enlem"] * n + ihbar["enlem"]) / (n + 1)
            k["boylam"] = (k["boylam"] * n + ihbar["boylam"]) / (n + 1)
            k["bildirim_sayisi"] = n + 1
            k["ihbarlar"].append(ihbar)
            if ihbar["hasar_siddeti_puani"] > k["hasar_siddeti_puani"]:
                for a in ("sinif", "hasar_siddeti_puani", "tadilat_talimati", "derinlik", "foto_url",
                          "aninda_bildirim"):
                    k[a] = ihbar.get(a)
            k["aciliyet_puani"] = max(k["aciliyet_puani"], ihbar["aciliyet_puani"])
            yeni = False
        else:
            kid = len(_kumeler) + 1
            k = {"kume_id": kid, "durum": "acik", "bildirim_sayisi": 1, "kritik_yakinlik_puani": 0,
                 "ihbarlar": [ihbar], **{a: ihbar.get(a) for a in (
                     "enlem", "boylam", "sinif", "ana_kategori", "birim", "hasar_siddeti_puani",
                     "aciliyet_puani", "tadilat_talimati", "derinlik", "foto_url", "aninda_bildirim")}}
            _kumeler[kid] = k
            yeni = True

        # Kök neden: çukurun 20 m yakınında açık su arızası
        uyari = []
        if k["ana_kategori"] == "cukur":
            for s in _kumeler.values():
                if s["ana_kategori"] == "su_arizasi" and s["durum"] == "acik":
                    d = _mesafe(k["enlem"], k["boylam"], s["enlem"], s["boylam"])
                    if d <= KOK_NEDEN_M:
                        uyari.append(f"Önce SKİ kontrolü: {d:.0f} m yakında açık su arızası (küme {s['kume_id']})")
        k["kok_neden_uyarilari"] = uyari
        k["oncelik_skoru"] = _skor(k)
        k["oncelik_seviyesi"] = _seviye(k["oncelik_skoru"])
        k["bildirim_gonder"] = k["oncelik_skoru"] >= 75 or bool(k.get("aninda_bildirim"))
        return {**_ozet(k), "yeni_mi": yeni, "kaynak": "sahte"}


def _ozet(k):
    d = {a: v for a, v in k.items() if a != "ihbarlar"}
    n = sum(1 for i in k["ihbarlar"] if i.get("celiski"))
    d["celiskili_ihbar_sayisi"], d["inceleme_gerekli"] = n, n > 0
    return d


def kumeleri_listele(birim=None):
    with _kilit:
        ks = [k for k in _kumeler.values() if birim in (None, "", k["birim"])]
        return [_ozet(k) for k in sorted(ks, key=lambda k: -k["oncelik_skoru"])]


def kume_getir(kume_id):
    with _kilit:
        k = _kumeler.get(kume_id)
        return None if k is None else {**_ozet(k), "ihbarlar": list(k["ihbarlar"])}


def yogun_bolgeler(birim=None):
    return {"type": "FeatureCollection", "features": []}


def kritik_noktalar(yollar_dahil=False):
    return {"type": "FeatureCollection", "features": []}
