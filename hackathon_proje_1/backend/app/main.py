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
# "Bu yer yakın zamanda düzeltildi" sorusuna yanıt bekleyen ihbarlar: ihbar_id -> {"ihbar", "duzeltilen"}
_bekleyen = {}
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


ESKI_GORUNTU_MESAJI = ("Teşekkür ederiz. Bu noktadaki arıza sizin fotoğrafınızdan sonra düzeltilmiş görünüyor; "
                       "yeni bir iş açılmadı. Sorun devam ediyorsa güncel bir fotoğrafla tekrar bildirebilirsiniz.")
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

    durum: "iletildi" | "inceleme" | "soru" | "eski_goruntu".
    "soru" ise aynı noktada yakın zamanda düzeltilmiş bir arıza var: vatandaş
    POST /ihbar/{ihbar_no}/yanit ile "evet" | "hayir" | "emin_degilim" yanıtlar.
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
                            "telefon": bildirim.maskele(tel) if tel else None}

    if ana is not None:
        # Aynı noktada yakın zamanda düzeltilmiş arıza var mı?
        duzeltilen = None
        try:
            duzeltilen = moduller.yakinda_duzeltilmis(ana["sinif"], enlem, boylam)
        except Exception:
            log.exception("Yakında düzeltilmiş küme sorgusu başarısız; normal akışla devam")
        if duzeltilen:
            _analizler[ihbar_id]["duzeltilen_kume"] = duzeltilen
            exif = _exif_tarihi(sahte_kontrol)
            if exif and exif < datetime.fromisoformat(duzeltilen["cozulme_zamani"]):
                # Fotoğraf düzeltmeden önce çekilmiş: sormadan eski görüntü say
                _analizler[ihbar_id]["sonuc"] = "eski_goruntu"
                return {"ihbar_no": ihbar_id, "durum": "eski_goruntu", "mesaj": ESKI_GORUNTU_MESAJI}
            _bekleyen[ihbar_id] = {"ihbar": ihbar, "duzeltilen": duzeltilen}
            _analizler[ihbar_id]["sonuc"] = "soru_bekliyor"
            tarih = _tarih_yaz(duzeltilen["cozulme_zamani"])
            return {"ihbar_no": ihbar_id, "durum": "soru",
                    "duzeltme_tarihi": duzeltilen["cozulme_zamani"],
                    "soru": (f"Bu noktadaki {SINIF_ADI.get(duzeltilen['sinif'], 'arıza')} {tarih} tarihinde "
                             f"düzeltildi. Fotoğrafı bu tarihten sonra mı çektiniz?"),
                    "secenekler": {"evet": "Evet, düzeltmeden sonra çektim",
                                   "hayir": "Hayır, daha önce çekmiştim",
                                   "emin_degilim": "Emin değilim"}}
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


class Yanit(BaseModel):
    cevap: Literal["evet", "hayir", "emin_degilim"]


@app.post("/ihbar/{ihbar_id}/yanit", tags=["vatandaş"])
def ihbar_yanit(ihbar_id: str, y: Yanit):
    """"Bu yer yakın zamanda düzeltildi; fotoğrafı bu tarihten sonra mı çektiniz?" sorusunun yanıtı.

    evet: yeniden bozulma, yeni iş açılır (onceki_kume_id ile işaretli).
    hayir: eski görüntü, iş açılmaz.
    emin_degilim: ihbar "İnceleme bekleyen" listesine düşer.
    """
    b = _bekleyen.pop(ihbar_id, None)
    if b is None:
        raise HTTPException(404, "Yanıt bekleyen böyle bir ihbar yok.")
    kayit = _analizler.get(ihbar_id, {})
    kayit["yanit"] = y.cevap
    ihbar = b["ihbar"]
    ana = {"ana_kategori": ihbar["ana_kategori"], "birim": ihbar["birim"]}
    if y.cevap == "hayir":
        kayit["sonuc"] = "eski_goruntu"
        return {"ihbar_no": ihbar_id, "durum": "eski_goruntu", "mesaj": ESKI_GORUNTU_MESAJI}
    if y.cevap == "emin_degilim":
        kayit.update(sonuc=None, inceleme_nedeni="duzeltme_sonrasi_belirsiz")
        return {"ihbar_no": ihbar_id, "durum": "inceleme",
                "mesaj": "İhbarınız alındı. Ekiplerimiz noktayı kontrol edecek. Teşekkür ederiz."}
    ihbar["onceki_kume_id"] = b["duzeltilen"]["kume_id"]
    kume, neden = _kaydet(ihbar)
    kayit.update(kume=kume, inceleme_nedeni=neden, sonuc="yeniden_bozulma" if kume else None)
    if neden:
        return {"ihbar_no": ihbar_id, "durum": "inceleme",
                "mesaj": "İhbarınız alındı. Ekiplerimiz en kısa sürede inceleyecek. Teşekkür ederiz."}
    return _iletildi_yaniti(ihbar_id, ana, " Bu nokta daha önce düzeltilmişti; yeniden bozulma olarak işaretlendi.")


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


class Duzeltme(BaseModel):
    cozum_notu: str | None = Field(None, max_length=500, description="Örn. 'Sıcak asfalt yaması yapıldı'")


@app.post("/panel/kume/{kume_id}/duzeltildi", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def kume_duzeltildi(kume_id: int, d: Duzeltme | None = None):
    """Belediye "düzeltildi" der: küme kapanır (açık listeden kalkar), telefon bırakan vatandaşlara SMS gider."""
    sonuc = moduller.kumeyi_coz(kume_id, d.cozum_notu if d else None)
    if sonuc is None:
        raise HTTPException(404, "Küme bulunamadı.")
    ad = SINIF_ADI.get(sonuc["sinif"], "arıza")
    mesaj = (f"KentGözü: Bildirdiğiniz {ad} {sonuc['birim']} tarafından "
             f"{_tarih_yaz(sonuc['cozulme_zamani'])} tarihinde düzeltildi. Teşekkür ederiz.")
    gonderilen = []
    for b in sonuc["bildirilecekler"]:
        try:
            if bildirim.sms_gonder(b["telefon"], mesaj):
                gonderilen.append(b["ihbar_id"])
        except Exception:
            log.exception("SMS gönderilemedi (ihbar %s)", b["ihbar_id"])
    try:
        moduller.bildirim_gonderildi_isaretle(gonderilen)
    except Exception:
        log.exception("Bildirim durumu kaydedilemedi")
    return {"kume_id": kume_id, "durum": "kapali", "cozulme_zamani": sonuc["cozulme_zamani"],
            "zaten_kapaliydi": sonuc["zaten_kapaliydi"], "bildirim_gonderilen": len(gonderilen),
            "sms_metni": mesaj if gonderilen else None}


@app.get("/panel/bildirimler", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def giden_bildirimler():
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
