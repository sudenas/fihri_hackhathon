"""Kişi 2 ve Kişi 3'ün modüllerini bağlar; yoksa sahte sürümleri kullanır.

Beklenen dosyalar (proje kökünde):
  nlp/aciliyet.py     -> aciliyet(aciklama, yolo_sinif) -> dict
  gis/kumeleme.py     -> kaydet_ve_kumele(ihbar), kumeleri_listele(birim, durum), kume_getir(id)
  gis/yogun_bolgeler.py, gis/sorgular.py -> yogun_bolgeler(birim), kritik_noktalar(yollar_dahil)
  gis/iklim_katmani.py -> iklim_riski(senaryo), saganak_oncesi_noktalar(), iklim_analizi(gun)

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
    try:  # düzeltildi akışı (gis/cozum.py); yoksa sahte sürüm
        from gis.cozum import ZatenKapali, eski_telefonlari_sil, kumeyi_coz, sms_gonderildi, yakin_cozulen  # type: ignore
    except ImportError as e2:
        log.warning("gis/cozum.py yüklenemedi, düzeltildi akışı SAHTE: %s", e2)
        ZatenKapali, kumeyi_coz, yakin_cozulen = sahte.ZatenKapali, sahte.kumeyi_coz, sahte.yakin_cozulen
        sms_gonderildi, eski_telefonlari_sil = sahte.sms_gonderildi, sahte.eski_telefonlari_sil
    try:  # kamera incelemesi (gis/kamera.py)
        from gis.kamera import ayni_kaynak_yakinda_var  # type: ignore
    except ImportError as e3:
        log.warning("gis/kamera.py yüklenemedi, kamera tekrar kontrolü SAHTE: %s", e3)
        ayni_kaynak_yakinda_var = sahte.ayni_kaynak_yakinda_var
    try:  # haftalık analiz + kümeye girmeyen ihbarlar (gis/analiz.py)
        from gis.analiz import analiz, kumelenmeyen_kaydet, kumelenmeyen_listele, kumelenmeyen_karar  # type: ignore
    except ImportError as e4:
        log.warning("gis/analiz.py yüklenemedi, analiz SAHTE: %s", e4)
        analiz, kumelenmeyen_kaydet = sahte.analiz, sahte.kumelenmeyen_kaydet
        kumelenmeyen_listele, kumelenmeyen_karar = sahte.kumelenmeyen_listele, sahte.kumelenmeyen_karar
except ImportError as e:
    log.warning("gis/ yüklenemedi, SAHTE kümeleme kullanılıyor: %s", e)
    kaydet_ve_kumele = sahte.kaydet_ve_kumele
    _kumeleri_listele, _kume_getir = sahte.kumeleri_listele, sahte.kume_getir
    yogun_bolgeler, kritik_noktalar = sahte.yogun_bolgeler, sahte.kritik_noktalar
    ZatenKapali, kumeyi_coz, yakin_cozulen = sahte.ZatenKapali, sahte.kumeyi_coz, sahte.yakin_cozulen
    sms_gonderildi, eski_telefonlari_sil = sahte.sms_gonderildi, sahte.eski_telefonlari_sil
    ayni_kaynak_yakinda_var = sahte.ayni_kaynak_yakinda_var
    analiz, kumelenmeyen_kaydet = sahte.analiz, sahte.kumelenmeyen_kaydet
    kumelenmeyen_listele, kumelenmeyen_karar = sahte.kumelenmeyen_listele, sahte.kumelenmeyen_karar
    baglan = None
    GIS_KAYNAK = "sahte"

try:  # Kişi 3: iklim katmanı (gis/iklim_katmani.py). İçe aktarılırken yalnızca standart kütüphane yükler;
    # iklim/risk.py (pandas, joblib) ve modeller ilk istekte yüklenir, yoksa IklimHatasi -> 503.
    from gis import iklim_katmani, karbon as _karbon  # type: ignore
    IklimHatasi = iklim_katmani.IklimHatasi
except ImportError as e:
    log.warning("gis/iklim_katmani.py yüklenemedi, iklim katmanı kapalı: %s", e)
    iklim_katmani = _karbon = None
    IklimHatasi = sahte.IklimHatasi

try:  # Kişi 2 (isteğe bağlı): EXIF konum/tarih + tekrar fotoğraf kontrolü (#12)
    from nlp.sahte_ihbar import kontrol as sahte_ihbar_kontrol  # type: ignore
except ImportError:
    sahte_ihbar_kontrol = None

log.info("Aciliyet: %s | GIS: %s", ACILIYET_KAYNAK, GIS_KAYNAK)


# ---------------- veritabanı sağlığı ve geçişler (#10) ----------------
def veritabani_var():
    """Gerçek GIS'te PostGIS'e SELECT 1 dener. Sahte modda None."""
    if baglan is None:
        return None
    try:
        conn = baglan()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        finally:
            conn.close()
        return True
    except Exception as e:
        log.warning("Veritabanına ulaşılamıyor: %s", str(e).strip().splitlines()[0])
        return False


def gecisleri_uygula():
    """gis/init/02_*.sql, 03_*.sql ... dosyalarını (ALTER ... IF NOT EXISTS) var olan veritabanına uygular.

    Postgres init klasörünü yalnızca boş volume'de çalıştırır; bu yüzden yeni sütunlar
    eski veritabanlarına kendiliğinden eklenmez. Dosyalar tekrar çalıştırılabilir olmalıdır.
    """
    if baglan is None:
        return []
    dosyalar = sorted(p for p in (ayarlar.KOK / "gis" / "init").glob("[0-9][0-9]_*.sql")
                      if p.name[:2] not in ("00", "01"))
    uygulanan = []
    conn = baglan()
    try:
        with conn, conn.cursor() as cur:
            for p in dosyalar:
                cur.execute(p.read_text(encoding="utf-8"))
                uygulanan.append(p.name)
    finally:
        conn.close()
    return uygulanan


def sahteye_gec(neden):
    """Veritabanı yoksa demo durmasın: kümeleme sahte modüle geçer."""
    global kaydet_ve_kumele, _kumeleri_listele, _kume_getir, yogun_bolgeler, kritik_noktalar, baglan, GIS_KAYNAK
    global ZatenKapali, kumeyi_coz, yakin_cozulen, sms_gonderildi, eski_telefonlari_sil, ayni_kaynak_yakinda_var
    global analiz, kumelenmeyen_kaydet, kumelenmeyen_listele, kumelenmeyen_karar
    kaydet_ve_kumele = sahte.kaydet_ve_kumele
    _kumeleri_listele, _kume_getir = sahte.kumeleri_listele, sahte.kume_getir
    yogun_bolgeler, kritik_noktalar = sahte.yogun_bolgeler, sahte.kritik_noktalar
    ZatenKapali, kumeyi_coz, yakin_cozulen = sahte.ZatenKapali, sahte.kumeyi_coz, sahte.yakin_cozulen
    sms_gonderildi, eski_telefonlari_sil = sahte.sms_gonderildi, sahte.eski_telefonlari_sil
    ayni_kaynak_yakinda_var = sahte.ayni_kaynak_yakinda_var
    analiz, kumelenmeyen_kaydet = sahte.analiz, sahte.kumelenmeyen_kaydet
    kumelenmeyen_listele, kumelenmeyen_karar = sahte.kumelenmeyen_listele, sahte.kumelenmeyen_karar
    baglan = None
    GIS_KAYNAK = f"sahte ({neden})"
    log.warning("Kümeleme SAHTE modüle geçti: %s", neden)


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


def kumeleri_listele(birim=None, durum="acik", kaynak=None):
    """kaynak: None (hepsi) | "kamera" (kamera incelemesiyle bulunan) | "vatandas" (yalnızca vatandaş)."""
    ks = _kumeleri_listele(birim, durum)
    if kaynak == "kamera":
        ks = [k for k in ks if k.get("kamera_ihbar_sayisi")]
    elif kaynak == "vatandas":
        ks = [k for k in ks if k.get("bildirim_sayisi", 0) > (k.get("kamera_ihbar_sayisi") or 0)]
    fotolar, celiskiler = _temsilci_fotolar(), _celiski_sayilari()
    return [_zenginlestir(k, fotolar, celiskiler) for k in ks]


def kume_getir(kume_id):
    k = _kume_getir(kume_id)
    if k is None:
        return None
    k = _zenginlestir(k, _temsilci_fotolar([kume_id]), _celiski_sayilari([kume_id]))
    if "karbon" not in k and _karbon is not None:  # sahte modda da aynı alan (ölçümsüz, varsayılan alan)
        k["karbon"] = _karbon.kume_karbonu(k.get("sinif"))
    return k


# ---------------- iklim katmanı (Kişi 3, gis/iklim_katmani.py) ----------------
def iklim_riski(senaryo=None):
    """Bozulma + sel riski. Ağ/model yoksa IklimHatasi."""
    if iklim_katmani is None:
        raise IklimHatasi("İklim katmanı (gis/iklim_katmani.py) yüklenemedi.")
    return iklim_katmani.iklim_riski(senaryo)


def saganak_oncesi_noktalar(limit=20):
    if iklim_katmani is None or baglan is None:
        return sahte.saganak_oncesi_noktalar(limit)
    return iklim_katmani.saganak_oncesi_noktalar(limit)


def iklim_analizi(gun=7):
    """Haftalık analizin "iklim" bölümü; veritabanı yoksa su ihbarı ve karbon sıfır, hava yine gelir."""
    if iklim_katmani is None:
        return sahte.iklim_analizi(gun)
    donem = None if baglan is not None else sahte.iklim_donem_verisi(gun)
    return iklim_katmani.iklim_analizi(gun, donem)
