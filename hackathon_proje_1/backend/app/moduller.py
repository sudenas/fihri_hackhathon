"""Kişi 2 ve Kişi 3'ün modüllerini bağlar; yoksa sahte sürümleri kullanır.

Beklenen dosyalar (proje kökünde):
  nlp/aciliyet.py     -> aciliyet(aciklama, yolo_sinif) -> dict
  gis/kumeleme.py     -> kaydet_ve_kumele(ihbar), kumeleri_listele(birim, durum), kume_getir(id)
  gis/yogun_bolgeler.py, gis/sorgular.py -> yogun_bolgeler(birim), kritik_noktalar(yollar_dahil)

Panelin beklediği ek alanlar (foto_url, skor_bilesenleri) burada eklenir; böylece
gerçek ve sahte modül aynı JSON'u döndürür.
"""
import logging
import sys

from . import ayarlar, sahte

log = logging.getLogger("moduller")
sys.path.insert(0, str(ayarlar.KOK))

try:
    from nlp.aciliyet import aciliyet  # type: ignore
    ACILIYET_KAYNAK = "nlp/aciliyet.py"
except ImportError as e:
    if "nlp" not in str(e):
        log.warning("nlp/aciliyet.py yüklenemedi, SAHTE kullanılıyor: %s", e)
    aciliyet = sahte.aciliyet
    ACILIYET_KAYNAK = "sahte"

try:
    from gis.kumeleme import kaydet_ve_kumele, kume_getir as _kume_getir, kumeleri_listele as _kumeleri_listele  # type: ignore
    from gis.sorgular import kritik_noktalar  # type: ignore
    from gis.veritabani import baglan  # type: ignore
    from gis.yogun_bolgeler import yogun_bolgeler  # type: ignore
    GIS_KAYNAK = "gis/kumeleme.py"
except ImportError as e:
    log.warning("gis/ yüklenemedi, SAHTE kümeleme kullanılıyor: %s", e)
    kaydet_ve_kumele = sahte.kaydet_ve_kumele
    _kumeleri_listele, _kume_getir = sahte.kumeleri_listele, sahte.kume_getir
    yogun_bolgeler, kritik_noktalar = sahte.yogun_bolgeler, sahte.kritik_noktalar
    baglan = None
    GIS_KAYNAK = "sahte"

log.info("Aciliyet: %s | GIS: %s", ACILIYET_KAYNAK, GIS_KAYNAK)


def _tekrar_puani(n):
    return min(25, max(0, (int(n or 1) - 1) * 5))


def _zenginlestir(k, fotolar, celiskiler):
    """skor_bilesenleri, foto_url ve çelişki bilgisi ekler (panel sözleşmesi)."""
    k.setdefault("kume_id", k.get("id"))
    # Çelişkili ihbarlar gizlenmez; kümede kaç tane olduğu ve inceleme gerektiği işaretlenir.
    if "ihbarlar" in k and baglan is None:
        n = sum(1 for i in k["ihbarlar"] if i.get("celiski"))
    else:
        n = celiskiler.get(k["kume_id"], 0)
    k["celiskili_ihbar_sayisi"] = int(n)
    k["inceleme_gerekli"] = n > 0
    k["skor_bilesenleri"] = {
        "hasar_siddeti": int(k.get("hasar_siddeti_puani") or 0),
        "tekrar": _tekrar_puani(k.get("bildirim_sayisi")),
        "kritik_yakinlik": int(k.get("kritik_yakinlik_puani") or 0),
        "aciliyet": int(k.get("aciliyet_puani") or 0),
    }
    if not k.get("foto_url"):
        k["foto_url"] = fotolar.get(k["kume_id"])
    return k


def _temsilci_fotolar(kume_idleri=None):
    """Her küme için en ağır (eşitse en yeni) ihbarın fotoğrafı. Yalnızca gerçek GIS'te."""
    if baglan is None:
        return {}
    with baglan() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT DISTINCT ON (kume_id) kume_id, foto_yolu FROM ihbarlar
               WHERE foto_yolu IS NOT NULL AND (%(ids)s IS NULL OR kume_id = ANY(%(ids)s))
               ORDER BY kume_id, hasar_siddeti_puani DESC, olusturma_zamani DESC""",
            {"ids": kume_idleri})
        sonuc = dict(cur.fetchall())
    conn.close()
    return sonuc


def _celiski_sayilari(kume_idleri=None):
    """Her kümedeki çelişkili (metin fotoğrafla uyuşmayan) ihbar sayısı."""
    if baglan is None:
        return {}
    with baglan() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT kume_id, COUNT(*) FROM ihbarlar
               WHERE celiski AND (%(ids)s IS NULL OR kume_id = ANY(%(ids)s)) GROUP BY kume_id""",
            {"ids": kume_idleri})
        sonuc = dict(cur.fetchall())
    conn.close()
    return sonuc


def kumeleri_listele(birim=None, durum="acik"):
    if baglan is None:
        ks = _kumeleri_listele(birim)
    else:
        ks = _kumeleri_listele(birim, durum)
    fotolar, celiskiler = _temsilci_fotolar(), _celiski_sayilari()
    return [_zenginlestir(k, fotolar, celiskiler) for k in ks]


def kume_getir(kume_id):
    k = _kume_getir(kume_id)
    if k is None:
        return None
    return _zenginlestir(k, _temsilci_fotolar([kume_id]), _celiski_sayilari([kume_id]))
