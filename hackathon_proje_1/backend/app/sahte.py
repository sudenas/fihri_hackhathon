"""SAHTE (mock) modüller. Kişi 2 ve Kişi 3'ün gerçek kodu gelene kadar akışı ayakta tutar.

Gerçek sürümler gelince moduller.py onları otomatik kullanır; bu dosyaya dokunmaya gerek yok.
"""
import math
from datetime import datetime, timedelta, timezone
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
_ANA_KATEGORI = {"cukur_yuzeysel": "cukur", "cukur_orta": "cukur", "cukur_derin_cokme": "cukur",
                 "su_arizasi": "su", "elektrik_arizasi": "elektrik", "kaldirim_tabela_hasari": "kaldirim_tabela"}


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
                 "onceki_kume_id": ihbar.get("onceki_kume_id"), "cozulme_zamani": None, "cozum_notu": None,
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
    d["telefon_sayisi"] = sum(1 for i in k["ihbarlar"]
                              if i.get("telefon") and i.get("bildirim_izni") and not i.get("bildirim_gonderildi"))
    d["kamera_ihbar_sayisi"] = sum(1 for i in k["ihbarlar"] if i.get("kaynak", "vatandas") != "vatandas")
    d["kaynaklar"] = sorted({i.get("kaynak", "vatandas") for i in k["ihbarlar"]})
    onceki = _kumeler.get(k.get("onceki_kume_id"))
    d["onceki_cozulme_zamani"] = onceki.get("cozulme_zamani") if onceki else None
    n = sum(1 for i in k["ihbarlar"] if i.get("celiski"))
    d["celiskili_ihbar_sayisi"], d["inceleme_gerekli"] = n, n > 0
    return d


def kumeleri_listele(birim=None, durum="acik"):
    with _kilit:
        ks = [k for k in _kumeler.values() if birim in (None, "", k["birim"]) and durum in (None, k["durum"])]
        if durum == "kapali":
            ks = sorted(ks, key=lambda k: k.get("cozulme_zamani") or "", reverse=True)
        else:
            ks = sorted(ks, key=lambda k: -k["oncelik_skoru"])
        return [_ozet(k) for k in ks]


def kume_getir(kume_id):
    with _kilit:
        k = _kumeler.get(kume_id)
        if k is None:
            return None
        # telefon panele hiç gitmez (KVKK): yalnızca telefon_var
        return {**_ozet(k), "ihbarlar": [{**{a: v for a, v in i.items() if a != "telefon"},
                                          "telefon_var": bool(i.get("telefon") and i.get("bildirim_izni"))}
                                         for i in k["ihbarlar"]]}


class ZatenKapali(Exception):
    """Küme daha önce düzeltildi olarak işaretlenmiş."""


def kumeyi_coz(kume_id, notu=None):
    with _kilit:
        k = _kumeler.get(kume_id)
        if k is None:
            return None
        if k["durum"] == "kapali":
            raise ZatenKapali(kume_id)
        k.update(durum="kapali", cozulme_zamani=datetime.now(timezone.utc).isoformat(), cozum_notu=notu or None)
        tel = [{"ihbar_id": i.get("ihbar_id"), "telefon": i["telefon"]} for i in k["ihbarlar"]
               if i.get("bildirim_izni") and i.get("telefon") and not i.get("bildirim_gonderildi")]
        return {"kume_id": kume_id, "cozulme_zamani": k["cozulme_zamani"], "sinif": k["sinif"],
                "birim": k["birim"], "telefonlar": tel}


def sms_gonderildi(ihbar_idleri):
    simdi = datetime.now(timezone.utc).isoformat()
    with _kilit:
        for k in _kumeler.values():
            for i in k["ihbarlar"]:
                if i.get("ihbar_id") in ihbar_idleri:
                    i.update(telefon=None, bildirim_gonderildi=simdi)


def eski_telefonlari_sil(gun=30):
    return 0  # sahte kayıtlar bellekte; sunucu kapanınca zaten silinir


def yakin_cozulen(sinif, enlem, boylam, gun=14, yaricap_m=YARICAP_M):
    kat = _ANA_KATEGORI.get(sinif)
    sinir = datetime.now(timezone.utc) - timedelta(days=gun)
    with _kilit:
        aday = [k for k in _kumeler.values() if k["durum"] == "kapali" and k.get("cozulme_zamani")
                and _ANA_KATEGORI.get(k["sinif"]) == kat
                and datetime.fromisoformat(k["cozulme_zamani"]) >= sinir
                and _mesafe(k["enlem"], k["boylam"], enlem, boylam) <= yaricap_m]
        acik_var = any(k["durum"] == "acik" and _ANA_KATEGORI.get(k["sinif"]) == kat
                       and _mesafe(k["enlem"], k["boylam"], enlem, boylam) <= yaricap_m for k in _kumeler.values())
        if not aday or acik_var:
            return None
        k = max(aday, key=lambda k: k["cozulme_zamani"])
        return {"kume_id": k["kume_id"], "cozulme_zamani": k["cozulme_zamani"], "sinif": k["sinif"],
                "mesafe_m": round(_mesafe(k["enlem"], k["boylam"], enlem, boylam))}


def ayni_kaynak_yakinda_var(kaynak_id, sinif, enlem, boylam, gun=7, yaricap_m=YARICAP_M):
    kat = _ANA_KATEGORI.get(sinif)
    sinir = (datetime.now(timezone.utc) - timedelta(days=gun)).isoformat()
    with _kilit:
        return any(k["durum"] == "acik" and _ANA_KATEGORI.get(k["sinif"]) == kat
                   and _mesafe(k["enlem"], k["boylam"], enlem, boylam) <= yaricap_m
                   and any(i.get("kaynak_id") == kaynak_id and (i.get("zaman") or "") >= sinir for i in k["ihbarlar"])
                   for k in _kumeler.values())


def yogun_bolgeler(birim=None):
    return {"type": "FeatureCollection", "features": []}


def kritik_noktalar(yollar_dahil=False):
    return {"type": "FeatureCollection", "features": []}
