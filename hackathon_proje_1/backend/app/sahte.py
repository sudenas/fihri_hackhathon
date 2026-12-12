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
                   "tikali_mazgal": ["mazgal", "ızgara", "rögar", "logar", "tıkan", "su birik", "göllen"],
                   "cukur": ["çukur", "asfalt", "yol çöktü", "göçük"],
                   "kaldirim_tabela_hasari": ["kaldırım", "tabela", "levha", "bordür"]}


def aciliyet(aciklama, yolo_sinif):
    m = (aciklama or "").lower()
    bulunan = [k for k in _RISK if k in m]
    puan = min(15, sum(_RISK[k] for k in bulunan))
    ana = "cukur" if (yolo_sinif or "").startswith("cukur") else yolo_sinif
    metin_kat = {k for k, ip in _KATEGORI_IPUCU.items() if any(i in m for i in ip)}
    # Tıkalı mazgal vatandaşın seçimi; metin su/mazgal diyorsa uyumludur
    uyumlu = {ana, "su_arizasi"} if ana == "tikali_mazgal" else {ana}
    celiski = bool(metin_kat) and ana is not None and not (metin_kat & uyumlu)
    return {"aciliyet_puani": puan, "risk_ifadeleri": bulunan, "celiski": celiski,
            "celiski_aciklama": (f"Açıklama {', '.join(sorted(metin_kat))} diyor, fotoğraf {ana} gösteriyor; inceleme gerekli."
                                 if celiski else ""),
            "kaynak": "sahte"}


# ---------------- Kişi 3 yerine: kayıt + kümeleme ----------------
_kumeler = {}
_kilit = threading.Lock()
YARICAP_M, KOK_NEDEN_M = 15, 20
_ANA_KATEGORI = {"cukur_yuzeysel": "cukur", "cukur_orta": "cukur", "cukur_derin_cokme": "cukur",
                 "su_arizasi": "su", "elektrik_arizasi": "elektrik", "kaldirim_tabela_hasari": "kaldirim_tabela",
                 "tikali_mazgal": "mazgal"}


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


def _seviye(s, aninda=False):
    """gis/kumeleme.py > oncelik_seviyesi ile aynı: anında bildirim giden sınıflar en az P2 (#20)."""
    seviye = "P1" if s >= 75 else ("P2" if s >= 50 else "P3")
    return "P2" if seviye == "P3" and aninda else seviye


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
        k["oncelik_seviyesi"] = _seviye(k["oncelik_skoru"], bool(k.get("aninda_bildirim")))
        k["bildirim_gonder"] = k["oncelik_skoru"] >= 75 or bool(k.get("aninda_bildirim"))
        return {**_ozet(k), "yeni_mi": yeni, "kaynak": "sahte"}


def _ozet(k):
    d = {a: v for a, v in k.items() if a != "ihbarlar"}
    d["telefon_sayisi"] = sum(1 for i in k["ihbarlar"]
                              if (i.get("telefon") or i.get("eposta")) and i.get("bildirim_izni")
                              and not i.get("bildirim_gonderildi"))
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
        return {**_ozet(k), "ihbarlar": [{**{a: v for a, v in i.items() if a not in ("telefon", "eposta")},
                                          "telefon_var": bool((i.get("telefon") or i.get("eposta"))
                                                              and i.get("bildirim_izni"))}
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
        tel = [{"ihbar_id": i.get("ihbar_id"), "telefon": i.get("telefon"), "eposta": i.get("eposta")}
               for i in k["ihbarlar"]
               if i.get("bildirim_izni") and (i.get("telefon") or i.get("eposta")) and not i.get("bildirim_gonderildi")]
        return {"kume_id": kume_id, "cozulme_zamani": k["cozulme_zamani"], "sinif": k["sinif"],
                "birim": k["birim"], "telefonlar": tel}


def sms_gonderildi(ihbar_idleri):
    simdi = datetime.now(timezone.utc).isoformat()
    with _kilit:
        for k in _kumeler.values():
            for i in k["ihbarlar"]:
                if i.get("ihbar_id") in ihbar_idleri:
                    i.update(telefon=None, eposta=None, bildirim_gonderildi=simdi)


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


# ---------------- kümeye girmeyen ihbarlar ve haftalık analiz (gis/analiz.py'nin bellek içi karşılığı) ----------------
_kumelenmeyen = {}


def kumelenmeyen_kaydet(k):
    with _kilit:
        eski = _kumelenmeyen.get(k["ihbar_no"], {})
        _kumelenmeyen[k["ihbar_no"]] = {
            "inceleme_durumu": "bekliyor", "karar_zamani": None,
            "olusturma_zamani": datetime.now(timezone.utc).isoformat(), **eski,
            **{a: k.get(a) for a in ("ihbar_no", "neden", "sinif", "aciklama", "foto_yolu", "yz_kontrol",
                                    "enlem", "boylam")},
            "kaynak": k.get("kaynak") or "vatandas"}


def kumelenmeyen_listele(durum="bekliyor"):
    with _kilit:
        ks = [dict(k) for k in _kumelenmeyen.values() if durum in (None, k["inceleme_durumu"])]
    return sorted(ks, key=lambda k: k["olusturma_zamani"], reverse=True)


def kumelenmeyen_karar(ihbar_no, durum):
    with _kilit:
        k = _kumelenmeyen.get(ihbar_no)
        if not k or k["inceleme_durumu"] != "bekliyor":
            return False
        k.update(inceleme_durumu=durum, karar_zamani=datetime.now(timezone.utc).isoformat())
        return True


def analiz(gun=7):
    simdi = datetime.now(timezone.utc)
    sinir = (simdi - timedelta(days=gun)).isoformat()
    with _kilit:
        kumeler = list(_kumeler.values())
        ihbarlar = [i for k in kumeler for i in k["ihbarlar"] if (i.get("zaman") or "") >= sinir]
        elenen = [u for u in _kumelenmeyen.values() if u["olusturma_zamani"] >= sinir]
        gelen_disi = [u for u in elenen if u["inceleme_durumu"] != "onaylandi"]  # onaylanan iş olarak sayıldı
    nedenler, kaynaklar = {}, {}
    for u in elenen:
        nedenler[u["neden"]] = nedenler.get(u["neden"], 0) + 1
    for x in ihbarlar + gelen_disi:
        kaynaklar[x.get("kaynak", "vatandas")] = kaynaklar.get(x.get("kaynak", "vatandas"), 0) + 1

    def acilis(k):
        return k["ihbarlar"][0].get("zaman") or ""

    def sure(ks):
        s = [(datetime.fromisoformat(k["cozulme_zamani"]) - datetime.fromisoformat(acilis(k))).total_seconds() / 3600
             for k in ks if acilis(k)]
        return round(sum(s) / len(s), 1) if s else None

    cozulen = [k for k in kumeler if (k.get("cozulme_zamani") or "") >= sinir]
    acik = [k for k in kumeler if k["durum"] == "acik"]
    birimler = []
    for b in sorted({k["birim"] for k in kumeler}):
        bk = [k for k in kumeler if k["birim"] == b]
        birimler.append({"birim": b, "yeni_is": sum(acilis(k) >= sinir for k in bk),
                         "cozulen_is": sum(k in cozulen for k in bk), "acik_is": sum(k in acik for k in bk),
                         "acil_acik": sum(k in acik and k["oncelik_seviyesi"] == "P1" for k in bk),
                         "ortalama_cozum_saat": sure([k for k in bk if k in cozulen])})
    gunluk = []
    tr = timezone(timedelta(hours=3))
    for g in range(gun - 1, -1, -1):
        t = (simdi.astimezone(tr) - timedelta(days=g)).date().isoformat()

        def gunu(z):
            return bool(z) and datetime.fromisoformat(z).astimezone(tr).date().isoformat() == t
        gunluk.append({"tarih": t,
                       "gelen": sum(gunu(i.get("zaman")) for i in ihbarlar) + sum(gunu(u["olusturma_zamani"]) for u in gelen_disi),
                       "cozulen": sum(gunu(k.get("cozulme_zamani")) for k in kumeler),
                       "yapay_zeka": sum(gunu(u["olusturma_zamani"]) and u["neden"].startswith("yapay_zeka")
                                         for u in elenen)})
    oncelik = {p: sum(k["oncelik_seviyesi"] == p for k in acik) for p in ("P1", "P2", "P3")}
    return {"donem": {"gun": gun, "baslangic": sinir, "bitis": simdi.isoformat()},
            "ozet": {"gelen_ihbar": len(ihbarlar) + len(gelen_disi),
                     "vatandas_ihbari": kaynaklar.get("vatandas", 0),
                     "kamera_tespiti": sum(v for a, v in kaynaklar.items() if a != "vatandas"),
                     "ise_donusen_ihbar": len(ihbarlar),
                     "yeni_is": sum(acilis(k) >= sinir for k in kumeler), "cozulen_is": len(cozulen),
                     "acik_is": len(acik), "acik_is_oncelik": oncelik, "ortalama_cozum_saat": sure(cozulen),
                     "yapay_zeka_elenen": nedenler.get("yapay_zeka", 0),
                     "yapay_zeka_suphesi": nedenler.get("yapay_zeka_suphesi", 0),
                     "inceleme_bekleyen": sum(u["inceleme_durumu"] == "bekliyor" for u in _kumelenmeyen.values())},
            "kaynaklar": kaynaklar, "kumelenmeyen_nedenleri": nedenler, "birimler": birimler, "gunluk": gunluk,
            "not": None}


def yogun_bolgeler(birim=None):
    return {"type": "FeatureCollection", "features": []}


def kritik_noktalar(yollar_dahil=False):
    return {"type": "FeatureCollection", "features": []}


# ---------------- Kişi 3 yerine: iklim katmanı (veritabanı yokken) ----------------
class IklimHatasi(Exception):
    """İklim verisi alınamadı."""


def saganak_oncesi_noktalar(limit=20):
    """Veritabanı yokken sel uyarısı listesi boş."""
    return []


def iklim_donem_verisi(gun=7):
    """Veritabanı yokken haftalık iklim analizinin veritabanı kısmı: su ihbarı ve karbon sıfır."""
    return {"su_gunluk": {}, "karbon_kumeleri": []}


def iklim_analizi(gun=7):
    """gis/iklim_katmani.py hiç yüklenemezse."""
    return {"hata": "İklim verisi alınamadı", "ayrinti": "gis/iklim_katmani.py yüklenemedi",
            "karbon": {"cozulen_cukur_co2e_kg": 0.0, "cozulen_cukur_sayisi": 0,
                       "acik_cukur_erken_onarim_kazanci_kg": 0.0, "acik_cukur_sayisi": 0, "not": "Yaklaşık."}}
