"""Altyapı Arıza İhbar API'si (Kişi 1).

İki taraf var:
  Vatandaş  -> POST /ihbar               (korumasız; kısa onay döner, iç ayrıntı vermez)
  Belediye  -> /panel/...                (X-Panel-Anahtari başlığı ister)

Çalıştırma (proje kökünden):
  .venv\\Scripts\\python -m uvicorn backend.app.main:app --reload --port 8000
Belgeler: http://localhost:8000/docs  (panel uçları için sağ üstte "Authorize")
"""
import logging
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Security, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

from . import ayarlar, bildirim, derinlik, goruntu, moduller, sahte

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("api")

@asynccontextmanager
async def omur(_app):
    """Modeller sunucu açılırken BİR KEZ yüklenir; ilk ihbar beklemez."""
    try:
        goruntu.model()
        log.info("YOLO modeli yüklendi: %s", ayarlar.MODEL_YOLU)
    except FileNotFoundError as e:
        log.error("%s", e)
    if ayarlar.DERINLIK_AKTIF and derinlik._model() is not None:
        log.info("Derinlik modeli yüklendi: %s", ayarlar.DERINLIK_MODELI)
    try:  # aciliyet modülü (BERTurk varsa) ilk çağrıda yüklenir; burada ısıtılır
        kaynak = moduller.aciliyet("ısınma", None).get("kaynak", moduller.ACILIYET_KAYNAK)
        log.info("Aciliyet modülü hazır: %s (%s)", moduller.ACILIYET_KAYNAK, kaynak)
    except Exception:
        log.exception("Aciliyet modülü ısıtılamadı")
    # Veritabanı (#10): ulaşılamıyorsa demo durmasın, sahte kümelemeye geç; ulaşılıyorsa geçişleri uygula
    db = moduller.veritabani_var()
    if db is False:
        moduller.sahteye_gec("veritabanı yok")
    elif db:
        try:
            uygulanan = moduller.gecisleri_uygula()
            if uygulanan:
                log.info("Veritabanı geçişleri uygulandı: %s", ", ".join(uygulanan))
        except Exception:
            log.exception("Veritabanı geçişleri uygulanamadı")
    try:  # #20 KVKK: iş kapanmasa da telefon numaraları 30 gün sonra silinir
        n = moduller.eski_telefonlari_sil()
        if n:
            log.info("%d eski telefon numarası silindi", n)
    except Exception:
        log.exception("Eski telefon numaraları silinemedi")
    yield


app = FastAPI(title="Altyapı Arıza İhbar API", version="0.3.0", lifespan=omur)
app.add_middleware(CORSMiddleware, allow_origins=ayarlar.CORS_ADRESLERI,
                   allow_methods=["GET", "POST"], allow_headers=["*"])

IZINLI_TURLER = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
MAKS_BOYUT = 15 * 1024 * 1024
KATEGORI_ADI = {"cukur": "Yol çukuru", "su_arizasi": "Su arızası",
                "elektrik_arizasi": "Elektrik / aydınlatma arızası",
                "kaldirim_tabela_hasari": "Kaldırım / tabela hasarı"}

# Vatandaşın gönderdiği tam analiz sonuçları (panel ayrıntısı ve inceleme listesi için). Bellekte tutulur.
_analizler = {}
# "Bu yer yakın zamanda düzeltildi" sorusuna onay bekleyen ihbarlar (#20): ihbar_id -> {"ihbar", "cozulen", "zaman"}
_bekleyen = {}
ONAY_SURESI = timedelta(minutes=30)
TR = timezone(timedelta(hours=3))  # Türkiye saati (yaz saati yok)
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
         "Kasım", "Aralık"]
SINIF_ADI = {"cukur_yuzeysel": "yol çukuru", "cukur_orta": "yol çukuru", "cukur_derin_cokme": "yol çökmesi",
             "su_arizasi": "su arızası", "elektrik_arizasi": "elektrik arızası",
             "kaldirim_tabela_hasari": "kaldırım / tabela hasarı"}


def _tarih_yaz(iso):
    d = datetime.fromisoformat(iso).astimezone(TR)
    return f"{d.day} {AYLAR[d.month - 1]}"


def _exif_tarihi(sahte_kontrol):
    """EXIF çekim tarihi (Türkiye saati varsayılır) ya da None."""
    t = (sahte_kontrol or {}).get("foto_tarihi")
    try:
        return datetime.strptime(str(t), "%Y:%m:%d %H:%M:%S").replace(tzinfo=TR) if t else None
    except ValueError:
        return None


def _kaydet(ihbar):
    """Kümeleme; hata olursa ihbar inceleme listesine düşer (#10). Dönüş: (kume, inceleme_nedeni)."""
    try:
        return moduller.kaydet_ve_kumele(ihbar), None
    except Exception:
        log.exception("Kümeleme/kayıt başarısız; ihbar inceleme listesine alındı")
        return None, "kayit_hatasi"


def _iletildi_yaniti(ihbar_id, ana, ek=""):
    return {"ihbar_no": ihbar_id, "durum": "iletildi",
            "kategori": KATEGORI_ADI.get(ana["ana_kategori"], ana["ana_kategori"]),
            "birim": ana["birim"],
            "mesaj": f"İhbarınız alındı ve {ana['birim']}'ne iletildi.{ek} Teşekkür ederiz."}


ESKI_GORUNTU_MESAJI = "Teşekkür ederiz. Bu arıza fotoğrafınızdan sonra giderilmiş görünüyor; yeni bir iş açılmadı."
TEKRAR_KONTROL_SAYISI = 500  # sahte ihbar kontrolünde karşılaştırılan son fotoğraf sayısı


def _veritabani_hatasi_mi(e):
    return type(e).__module__.split(".")[0] == "psycopg2"


@app.exception_handler(Exception)
async def beklenmeyen_hata(request, e):
    """Panel uçlarında veritabanı hatası 500 yerine anlaşılır 503 döner (#10)."""
    if _veritabani_hatasi_mi(e):
        log.error("Veritabanı hatası (%s): %s", request.url.path, str(e).strip().splitlines()[0])
        return JSONResponse({"detail": "Veritabanına şu an ulaşılamıyor."}, status_code=503)
    log.exception("Beklenmeyen hata: %s", request.url.path)
    return JSONResponse({"detail": "Beklenmeyen bir hata oluştu."}, status_code=500)

# ---------------- panel koruması ----------------
_anahtar_basligi = APIKeyHeader(name="X-Panel-Anahtari", auto_error=False)
if not ayarlar.PANEL_ANAHTARI:
    log.warning("PANEL_ANAHTARI ayarlanmamış: panel uçları KORUMASIZ (yalnızca geliştirme için).")


def panel_yetkisi(anahtar: str | None = Security(_anahtar_basligi)):
    if not ayarlar.PANEL_ANAHTARI:
        return
    if not anahtar or not secrets.compare_digest(anahtar, ayarlar.PANEL_ANAHTARI):
        raise HTTPException(401, "Panel anahtarı eksik ya da yanlış.")


# ---------------- ortak ----------------
@app.get("/saglik")
def saglik():
    return {"durum": "ok", "model_var": ayarlar.MODEL_YOLU.exists(),
            "derinlik_aktif": ayarlar.DERINLIK_AKTIF, "panel_korumali": bool(ayarlar.PANEL_ANAHTARI),
            "aciliyet_kaynak": moduller.ACILIYET_KAYNAK, "gis_kaynak": moduller.GIS_KAYNAK,
            "veritabani": moduller.veritabani_var(),
            "sahte_ihbar_kontrolu": moduller.sahte_ihbar_kontrol is not None,
            "inceleme_bekleyen": sum(1 for k in _analizler.values() if k["kume"] is None and k.get("inceleme_nedeni"))}


# ---------------- vatandaş ----------------
@app.post("/ihbar", tags=["vatandaş"])
def ihbar_olustur(foto: UploadFile = File(...),
                  aciklama: str = Form("", max_length=1000),
                  enlem: float = Form(..., ge=-90, le=90),
                  boylam: float = Form(..., ge=-180, le=180),
                  telefon: str = Form("", max_length=20,
                                      description="İsteğe bağlı. Arıza düzeltilince SMS için (05XX XXX XX XX)."),
                  bildirim_izni: bool = Form(False, description="Telefonun yalnızca bu bildirim için kullanılmasına izin")):
    """Vatandaş ihbarı. Yanıt yalnızca onay bilgisidir; skor, küme, derinlik panelde görünür.

    durum: "iletildi" | "inceleme" | "onay_gerekli" | "kapandi".
    "onay_gerekli" ise aynı noktada son 14 günde düzeltilmiş aynı tür arıza var (#20): vatandaş
    POST /ihbar/{ihbar_no}/onay ile {"sonra_mi": true | false | null} yanıtlar.
    """
    tel = None
    if telefon.strip():
        tel = bildirim.telefon_duzelt(telefon)
        if tel is None:
            raise HTTPException(422, "Telefon numarası geçersiz. Örnek: 0532 123 45 67")
    if not bildirim_izni:
        tel = None  # izin yoksa numara hiç saklanmaz
    uzanti = IZINLI_TURLER.get(foto.content_type or "")
    if uzanti is None:
        raise HTTPException(415, "Fotoğraf JPEG, PNG ya da WEBP olmalı.")
    veri = foto.file.read(MAKS_BOYUT + 1)
    if len(veri) > MAKS_BOYUT:
        raise HTTPException(413, "Fotoğraf 15 MB'tan büyük olamaz.")

    ihbar_id = uuid.uuid4().hex[:12]
    yol = ayarlar.YUKLEME_KLASORU / f"{ihbar_id}{uzanti}"
    yol.write_bytes(veri)
    foto_url = f"/panel/foto/{yol.name}"

    try:
        g = goruntu.analiz_goruntu(yol)
    except FileNotFoundError as e:
        log.error("%s", e)
        raise HTTPException(503, "Sistem şu an ihbar alamıyor, lütfen daha sonra deneyin.")
    except Exception:
        log.exception("Görüntü analizi başarısız")
        raise HTTPException(422, "Fotoğraf işlenemedi. Lütfen başka bir fotoğraf deneyin.")

    ana = g["ana_tespit"]
    try:
        a = moduller.aciliyet(aciklama, ana["sinif"] if ana else None)
    except Exception:
        log.exception("Aciliyet analizi başarısız; sahte modülle devam")
        a = sahte.aciliyet(aciklama, ana["sinif"] if ana else None)
    zaman = datetime.now(timezone.utc).isoformat()

    # Sahte / tekrar ihbar kontrolü (#12). Vatandaşa gösterilmez, cezalandırmaz; panelde bilgi olarak durur.
    sahte_kontrol = None
    if moduller.sahte_ihbar_kontrol is not None:
        try:
            onceki = [k["sahte_kontrol"]["foto_hash"] for k in list(_analizler.values())[-TEKRAR_KONTROL_SAYISI:]
                      if k.get("sahte_kontrol")]
            sahte_kontrol = moduller.sahte_ihbar_kontrol(yol, enlem, boylam, onceki)
        except Exception:
            log.exception("Sahte ihbar kontrolü başarısız")

    kume, inceleme_nedeni = None, None
    if ana is None:
        inceleme_nedeni = "tespit_yok"
    else:
        ihbar = {"ihbar_id": ihbar_id, "zaman": zaman, "enlem": enlem, "boylam": boylam,
                 "aciklama": aciklama, "foto_url": foto_url,
                 "sinif": ana["sinif"], "ana_kategori": ana["ana_kategori"], "birim": ana["birim"],
                 "guven": ana["guven"], "bbox": ana["bbox"], "alan_orani": ana["alan_orani"],
                 "goruntu_boyutu": g["boyut"],
                 "hasar_siddeti_puani": ana["hasar_siddeti_puani"],
                 "aninda_bildirim": ana["aninda_bildirim"],
                 "tadilat_talimati": ana.get("tadilat_talimati"), "derinlik": ana.get("derinlik"),
                 "aciliyet_puani": a["aciliyet_puani"], "risk_ifadeleri": a.get("risk_ifadeleri", []),
                 "celiski": a["celiski"],
                 "celiski_aciklama": a.get("celiski_aciklama", ""),
                 "sahte_kontrol": sahte_kontrol,
                 "telefon": tel, "bildirim_izni": tel is not None}

    _analizler[ihbar_id] = {"ihbar_id": ihbar_id, "zaman": zaman, "enlem": enlem, "boylam": boylam,
                            "aciklama": aciklama, "foto_url": foto_url, "goruntu": g,
                            "aciliyet": a, "sahte_kontrol": sahte_kontrol, "kume": None,
                            "inceleme_nedeni": inceleme_nedeni, "sonuc": None,
                            "telefon_var": tel is not None}  # numara panele hiç gitmez (KVKK)

    if ana is not None:
        # #20: aynı noktada aynı tür arıza son 14 günde düzeltildiyse kümelemeden önce vatandaşa sor
        cozulen = None
        try:
            cozulen = moduller.yakin_cozulen(ana["sinif"], enlem, boylam)
        except Exception:
            log.exception("Yakında çözülen küme sorgusu başarısız; normal akışla devam")
        if cozulen:
            _analizler[ihbar_id]["cozulen_kume"] = cozulen
            kategori = KATEGORI_ADI.get(ana["ana_kategori"], ana["ana_kategori"])
            exif = _exif_tarihi(sahte_kontrol)
            if exif and exif < datetime.fromisoformat(cozulen["cozulme_zamani"]):
                # Fotoğraf düzeltmeden önce çekilmiş: sormadan eski görüntü say
                _analizler[ihbar_id]["sonuc"] = "kapandi"
                return {"ihbar_no": ihbar_id, "durum": "kapandi", "mesaj": ESKI_GORUNTU_MESAJI}
            _bekleyen[ihbar_id] = {"ihbar": ihbar, "cozulen": cozulen, "zaman": datetime.now(timezone.utc)}
            _analizler[ihbar_id]["sonuc"] = "onay_bekliyor"
            return {"ihbar_no": ihbar_id, "durum": "onay_gerekli", "kategori": kategori, "birim": ana["birim"],
                    "cozulme_zamani": cozulen["cozulme_zamani"], "mesafe_m": cozulen["mesafe_m"],
                    "mesaj": (f"Bu noktadaki {SINIF_ADI.get(ana['sinif'], 'arıza')} "
                              f"{_tarih_yaz(cozulen['cozulme_zamani'])} tarihinde düzeltildi olarak işaretlendi.")}
        kume, inceleme_nedeni = _kaydet(ihbar)
        _analizler[ihbar_id].update(kume=kume, inceleme_nedeni=inceleme_nedeni)

    if inceleme_nedeni == "kayit_hatasi":
        return {"ihbar_no": ihbar_id, "durum": "inceleme",
                "kategori": KATEGORI_ADI.get(ana["ana_kategori"], ana["ana_kategori"]),
                "birim": ana["birim"],
                "mesaj": "İhbarınız alındı. Ekiplerimiz en kısa sürede inceleyecek. Teşekkür ederiz."}
    if ana is None:
        return {"ihbar_no": ihbar_id, "durum": "inceleme",
                "mesaj": "İhbarınız alındı. Fotoğrafta arıza otomatik tespit edilemedi; ekiplerimiz elle inceleyecek."}
    return _iletildi_yaniti(ihbar_id, ana)


class Onay(BaseModel):
    sonra_mi: bool | None = Field(..., description="true: düzeltmeden sonra çektim, false: önce, null: emin değilim")


@app.post("/ihbar/{ihbar_id}/onay", tags=["vatandaş"])
def ihbar_onay(ihbar_id: str, o: Onay):
    """#20: "Fotoğrafı bu tarihten sonra mı çektiniz?" sorusunun yanıtı (30 dk geçerli).

    true: yeniden bozulmuş, yeni iş açılır (onceki_kume_id ile). false: eski görüntü, iş açılmaz.
    null: emin değil, ihbar "İnceleme bekleyen" listesine düşer.
    """
    b = _bekleyen.pop(ihbar_id, None)
    if b is None or datetime.now(timezone.utc) - b["zaman"] > ONAY_SURESI:
        if b is not None:
            _analizler.get(ihbar_id, {}).update(sonuc=None, inceleme_nedeni="cozulen_yer_belirsiz")
        raise HTTPException(404, "Onay bekleyen böyle bir ihbar yok ya da süresi doldu.")
    kayit = _analizler.get(ihbar_id, {})
    kayit["sonra_mi"] = o.sonra_mi
    ihbar = b["ihbar"]
    if o.sonra_mi is False:
        kayit["sonuc"] = "kapandi"
        return {"ihbar_no": ihbar_id, "durum": "kapandi", "mesaj": ESKI_GORUNTU_MESAJI}
    if o.sonra_mi is None:
        kayit.update(sonuc=None, inceleme_nedeni="cozulen_yer_belirsiz")
        return {"ihbar_no": ihbar_id, "durum": "inceleme",
                "mesaj": "İhbarınız alındı. Ekiplerimiz noktayı kontrol edecek. Teşekkür ederiz."}
    ihbar["onceki_kume_id"] = b["cozulen"]["kume_id"]
    kume, neden = _kaydet(ihbar)
    kayit.update(kume=kume, inceleme_nedeni=neden, sonuc="yeniden_bozuldu" if kume else None)
    if neden:
        return {"ihbar_no": ihbar_id, "durum": "inceleme",
                "mesaj": "İhbarınız alındı. Ekiplerimiz en kısa sürede inceleyecek. Teşekkür ederiz."}
    return _iletildi_yaniti(ihbar_id, {"ana_kategori": ihbar["ana_kategori"], "birim": ihbar["birim"]})


# ---------------- belediye paneli ----------------
@app.get("/panel/kumeler", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def kumeler(birim: str | None = Query(None, description="Örn. 'Fen İşleri Müdürlüğü'. Boşsa tüm birimler."),
            durum: Literal["acik", "kapali"] | None = Query("acik")):
    """Olay kümeleri, öncelik skoruna göre sıralı. Her kümede skor_bilesenleri ve foto_url bulunur."""
    return moduller.kumeleri_listele(birim, durum)


@app.get("/panel/kume/{kume_id}", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def kume(kume_id: int):
    """İş emri kartı: kümenin tüm bilgileri ve bağlı ihbarlar."""
    k = moduller.kume_getir(kume_id)
    if k is None:
        raise HTTPException(404, "Küme bulunamadı.")
    return k


@app.get("/panel/yogun-bolgeler", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def yogun_bolgeler(birim: str | None = None):
    """Yoğun arıza bölgeleri (GeoJSON Polygon), Kişi 3'ün DBSCAN'i."""
    return moduller.yogun_bolgeler(birim)


@app.get("/panel/kritik-noktalar", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def kritik_noktalar(yollar_dahil: bool = False):
    """Hastane, okul, itfaiye (isteğe bağlı ana yollar), GeoJSON."""
    return moduller.kritik_noktalar(yollar_dahil)


@app.get("/panel/harita", include_in_schema=False)
def harita():
    """Kişi 3'ün harita önizlemesi. Sayfa açılır; veri istekleri panel anahtarı ister."""
    yol = ayarlar.KOK / "gis" / "harita.html"
    if not yol.is_file():
        raise HTTPException(404, "gis/harita.html yok.")
    return FileResponse(yol)


@app.get("/panel/inceleme", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def inceleme_bekleyenler():
    """Kümeye düşmeyen ihbarlar (#11): fotoğrafta tespit yok ya da kayıt hatası. En yeni önce.

    Bellekte tutulur; sunucu yeniden başlayınca boşalır.
    """
    ks = [k for k in _analizler.values() if k["kume"] is None and k.get("inceleme_nedeni")]
    ks.sort(key=lambda k: k["zaman"], reverse=True)
    return [{"ihbar_id": k["ihbar_id"], "zaman": k["zaman"], "enlem": k["enlem"], "boylam": k["boylam"],
             "aciklama": k["aciklama"], "foto_url": k["foto_url"],
             "inceleme_nedeni": k.get("inceleme_nedeni"),
             "aciliyet": {a: k["aciliyet"].get(a) for a in
                          ("aciliyet_puani", "seviye", "risk_ifadeleri", "celiski", "celiski_aciklama")},
             "sahte_kontrol": k.get("sahte_kontrol")} for k in ks]


class Cozum(BaseModel):
    not_: str | None = Field(None, alias="not", max_length=500, description="Örn. 'Sıcak asfalt yapıldı, ekip 3'")


@app.post("/panel/kume/{kume_id}/cozuldu", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def kume_cozuldu(kume_id: int, c: Cozum | None = None):
    """#20: belediye "düzeltildi" der. Küme kapanır (açık listeden kalkar), telefon bırakan
    vatandaşlara SMS kuyruğa alınır ve numaraları silinir."""
    try:
        sonuc = moduller.kumeyi_coz(kume_id, c.not_ if c else None)
    except moduller.ZatenKapali:
        raise HTTPException(409, "Bu iş zaten düzeltildi olarak işaretlenmiş.")
    if sonuc is None:
        raise HTTPException(404, "Küme bulunamadı.")
    mesaj = f"Karabük Belediyesi: Bildirdiğiniz {SINIF_ADI.get(sonuc['sinif'], 'arıza')} giderildi. Teşekkür ederiz."
    kuyrukta = []
    for t in sonuc["telefonlar"]:
        try:
            if bildirim.sms_gonder(t["telefon"], mesaj):
                kuyrukta.append(t["ihbar_id"])
        except Exception:
            log.exception("SMS kuyruğa alınamadı (ihbar %s)", t["ihbar_id"])
    try:
        moduller.sms_gonderildi(kuyrukta)
    except Exception:
        log.exception("SMS durumu kaydedilemedi")
    return {"kume_id": kume_id, "durum": "kapali", "cozulme_zamani": sonuc["cozulme_zamani"],
            "sms_kuyruga_alinan": len(kuyrukta)}


@app.get("/panel/sms-kuyrugu", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def sms_kuyrugu():
    """Demo: vatandaşlara giden SMS'ler (numaralar maskeli). Gerçek SMS gönderilmez."""
    return bildirim.giden_kutusu()


@app.get("/panel/ihbar/{ihbar_id}", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def ihbar_ayrinti(ihbar_id: str):
    """Tek ihbarın tam analizi: tüm tespitler, derinlik, aciliyet, küme sonucu."""
    k = _analizler.get(ihbar_id)
    if k is None:
        raise HTTPException(404, "İhbar bulunamadı.")
    return k


@app.get("/panel/foto/{dosya}", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def foto_getir(dosya: str):
    """İhbar fotoğrafı. Panel bunu başlıkla fetch edip blob URL olarak gösterir."""
    yol = (ayarlar.YUKLEME_KLASORU / dosya).resolve()
    if yol.parent != ayarlar.YUKLEME_KLASORU.resolve() or not yol.is_file():
        raise HTTPException(404, "Fotoğraf bulunamadı.")
    return FileResponse(yol)
