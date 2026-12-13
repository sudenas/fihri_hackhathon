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
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from . import ayarlar, bildirim, derinlik, goruntu, hesaplar, ilgi_kontrol, moduller, sahte, yz_tespit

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
    log.info("Yapay zekâ fotoğraf kontrolü: C2PA + meta veri%s%s",
             " + filigran (SD, TrustMark)" if yz_tespit.filigran_hazir() else "",
             f" + {ayarlar.YZ_MODEL}" if yz_tespit.model_hazir() else " (model yok)")
    log.info("Fotoğraf ilgililik kontrolü: %s", ayarlar.ILGI_MODEL if ilgi_kontrol.hazir() else "kapalı")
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
KATEGORI_ADI = {"cukur": "Yol çukuru", "su_arizasi": "Su arızası", "tikali_mazgal": "Tıkalı mazgal",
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
             "kaldirim_tabela_hasari": "kaldırım / tabela hasarı", "tikali_mazgal": "tıkalı mazgal"}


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


ACILIYET_AD = {"yuksek": "Yüksek aciliyet: öne alındı", "orta": "Normal aciliyet", "dusuk": "Planlı iş olarak sıraya alındı"}


def _iletildi_yaniti(ihbar_id, ana, ek="", a=None):
    kategori = KATEGORI_ADI.get(ana["ana_kategori"], ana["ana_kategori"])
    # Vatandaşa ihbarının geçtiği adımlar (puan ve iç uyarılar gösterilmez)
    adimlar = [{"ad": "Fotoğraf incelendi", "detay": f"{kategori} tespit edildi"}]
    if a is not None:
        adimlar.append({"ad": "Açıklama fotoğrafla uyumlu", "detay": "Türkçe metin analizi"})
    adimlar.append({"ad": "Birime atandı", "detay": ana["birim"]})
    if a is not None:
        adimlar.append({"ad": "Aciliyet belirlendi", "detay": ACILIYET_AD.get(a.get("seviye"), "Sıraya alındı")})
    adimlar.append({"ad": "Belediye paneline düştü", "detay": "Ekipler şu an görüyor"})
    return {"ihbar_no": ihbar_id, "durum": "iletildi", "kategori": kategori, "birim": ana["birim"], "adimlar": adimlar,
            "mesaj": f"İhbarınız alındı ve {ana['birim']}'ne iletildi.{ek} Teşekkür ederiz."}


def _kumelenmeyen_yaz(ihbar_id, neden, kapat=False):
    """Kümeye girmeyen ihbarı kalıcı kayda yazar (panel incelemesi ve haftalık analiz için). Hata akışı durdurmaz."""
    k = _analizler.get(ihbar_id, {})
    k["inceleme_nedeni"] = neden
    try:
        moduller.kumelenmeyen_kaydet({"ihbar_no": ihbar_id, "neden": neden, "kaynak": k.get("kaynak", "vatandas"),
                                      "sinif": k.get("sinif"), "aciklama": k.get("aciklama"),
                                      "foto_yolu": k.get("foto_url"), "yz_kontrol": k.get("yapay_zeka"),
                                      "enlem": k.get("enlem"), "boylam": k.get("boylam"),
                                      "vatandas_id": k.get("vatandas_id")})
        if kapat:
            moduller.kumelenmeyen_karar(ihbar_id, "kapandi")
    except Exception:
        log.exception("Kümeye girmeyen ihbar kaydedilemedi (%s)", neden)


ILGISIZ_MESAJI = ("Fotoğrafta yol, kaldırım, su, elektrik ya da mazgal gibi bir altyapı görünmüyor ({en_yakin}), "
                  "bu yüzden ihbar olarak kaydedilmedi. Arızanın fotoğrafını yerinde çekip tekrar gönderebilirsiniz.")
CELISKI_MESAJI = ("İhbarınız alındı. Açıklamanız ile fotoğraf aynı sorunu göstermediği için ekiplerimiz fotoğrafı "
                  "inceleyip doğru birime iletecek. Teşekkür ederiz.")
BELIRSIZ_MESAJI = ("İhbarınız alındı. Fotoğrafta arıza net görünmediği için ekiplerimiz inceledikten sonra işleme "
                   "alınacak. Teşekkür ederiz.")
YZ_RED_MESAJI = ("Gönderdiğiniz görsel yapay zekâ ile üretilmiş görünüyor, bu yüzden ihbar olarak kaydedilmedi. "
                 "Arızayı gördüyseniz yerinde çektiğiniz bir fotoğrafla tekrar gönderebilirsiniz.")
SMS_METNI = "Karabük Belediyesi: Bildirdiğiniz {sinif} giderildi. Teşekkür ederiz."
EPOSTA_KONUSU = "Bildirdiğiniz arıza giderildi"
UYGUNSUZ_FOTO_MESAJI = ("Bu fotoğrafta yol, su, elektrik ya da kaldırım arızası göremedik, bu yüzden ihbar "
                        "gönderilmedi. Lütfen arızayı yakından ve net gösteren bir fotoğraf çekin.")
_uygunsuz = {"sayi": 0}


def _uygunsuz_say():
    _uygunsuz["sayi"] += 1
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


_oturum_basligi = HTTPBearer(auto_error=False)


def panel_yetkisi(anahtar: str | None = Security(_anahtar_basligi),
                  oturum: HTTPAuthorizationCredentials | None = Security(_oturum_basligi)):
    """Personel oturumu (Authorization: Bearer, /panel/giris) ya da sistem anahtarı (X-Panel-Anahtari; betikler,
    kamera vb.). Dönüş: {"ad", "birim", "rol"}; birim None ise tüm birimler."""
    if oturum:
        v = hesaplar.belirtec_coz(oturum.credentials, "personel")
        if v:
            return {"ad": v.get("ad"), "birim": v.get("birim"), "rol": v.get("rol"), "kullanici": v.get("k")}
    if anahtar and ayarlar.PANEL_ANAHTARI and secrets.compare_digest(anahtar, ayarlar.PANEL_ANAHTARI):
        return {"ad": "Sistem", "birim": None, "rol": "yonetici", "kullanici": None}
    if not ayarlar.PANEL_ANAHTARI and not oturum:
        return {"ad": "Sistem", "birim": None, "rol": "yonetici", "kullanici": None}
    raise HTTPException(401, "Giriş gerekli: kullanıcı adı ve şifreyle oturum açın.")


def vatandas_oturumu(oturum: HTTPAuthorizationCredentials | None = Security(_oturum_basligi)):
    """İsteğe bağlı vatandaş oturumu: varsa vatandaş id'si, yoksa None (hesapsız ihbar da kabul edilir)."""
    if oturum:
        v = hesaplar.belirtec_coz(oturum.credentials, "vatandas")
        if v:
            return v["i"]
    return None


def _birim_kontrol(kim, birim):
    if kim and kim.get("birim") and birim and birim != kim["birim"]:
        raise HTTPException(403, "Bu iş sizin biriminize ait değil.")


# ---------------- ortak ----------------
@app.get("/saglik")
def saglik():
    return {"durum": "ok", "model_var": ayarlar.MODEL_YOLU.exists(),
            "derinlik_aktif": ayarlar.DERINLIK_AKTIF, "panel_korumali": bool(ayarlar.PANEL_ANAHTARI),
            "aciliyet_kaynak": moduller.ACILIYET_KAYNAK, "gis_kaynak": moduller.GIS_KAYNAK,
            "veritabani": moduller.veritabani_var(),
            "sahte_ihbar_kontrolu": moduller.sahte_ihbar_kontrol is not None,
            "kamera_ucu": bool(ayarlar.KAMERA_ANAHTARI),
            "iklim_modelleri": all((ayarlar.KOK / "models" / f"{m}.joblib").exists()
                                   for m in ("bozulma_risk", "sel_risk")),
            "yapay_zeka_kontrolu": {"c2pa": True, "meta_veri": True, "filigran": yz_tespit.filigran_hazir(),
                                    "model": ayarlar.YZ_MODEL if yz_tespit.model_hazir() else None,
                                    "esik": ayarlar.YZ_ESIK},
            "ilgi_kontrolu": {"model": ayarlar.ILGI_MODEL if ilgi_kontrol.hazir() else None,
                              "red_esigi": ayarlar.ILGI_RED, "inceleme_esigi": ayarlar.ILGI_INCELEME},
            "inceleme_bekleyen": _bekleyen_sayisi(),
            "uygunsuz_foto_reddedilen": _uygunsuz["sayi"],
            "vatandas_uygulamasi": "/uygulama/" if ayarlar.VATANDAS_UYGULAMA.is_dir() else None}


def _bekleyen_sayisi():
    try:
        return len(moduller.kumelenmeyen_listele("bekliyor"))
    except Exception:
        return sum(1 for k in _analizler.values() if k["kume"] is None and k.get("inceleme_nedeni")
                   and k.get("sonuc") not in ("kapandi", "elendi"))


# ---------------- vatandaş ----------------
@app.post("/ihbar", tags=["vatandaş"])
def ihbar_olustur(foto: UploadFile = File(...),
                  aciklama: str = Form("", max_length=1000),
                  enlem: float = Form(..., ge=-90, le=90),
                  boylam: float = Form(..., ge=-180, le=180),
                  telefon: str = Form("", max_length=20,
                                      description="İsteğe bağlı. Arıza düzeltilince SMS için (05XX XXX XX XX)."),
                  eposta: str = Form("", max_length=254,
                                     description="İsteğe bağlı. Arıza düzeltilince e-posta için."),
                  bildirim_izni: bool = Form(False, description="KVKK: iletişim bilgisinin yalnızca bu bildirim "
                                                                 "için kullanılmasına açık rıza"),
                  vatandas_id: int | None = Depends(vatandas_oturumu),
                  sorun_turu: Literal["otomatik", "tikali_mazgal"] = Form(
                      "otomatik", description="otomatik: arıza fotoğraftan (YOLO) bulunur. tikali_mazgal: vatandaş "
                                              "seçer, fotoğraf yalnızca kanıttır (Su ve Kanalizasyon İdaresi).")):
    """Vatandaş ihbarı. Yanıt yalnızca onay bilgisidir; skor, küme, derinlik panelde görünür.

    durum: "iletildi" | "inceleme" | "soru" | "eski_goruntu" | "reddedildi".
    "reddedildi": görsel yapay zekâ ile üretilmiş ya da altyapıyla ilgisiz (afiş, selfie, ekran görüntüsü...).
    "inceleme": açıklama başka bir arızayı anlatıyor, fotoğraf belirsiz ya da arıza tespit edilemedi.
    "soru" ise aynı noktada son 14 günde düzeltilmiş aynı tür arıza var (#20): vatandaş
    POST /ihbar/{ihbar_no}/yanit ile {"cevap": "evet" | "hayir" | "emin_degilim"} yanıtlar.
    """
    tel = None
    if telefon.strip():
        tel = bildirim.telefon_duzelt(telefon)
        if tel is None:
            raise HTTPException(422, "Telefon numarası geçersiz. Örnek: 0532 123 45 67")
    ep = None
    if eposta.strip():
        ep = bildirim.eposta_duzelt(eposta)
        if ep is None:
            raise HTTPException(422, "E-posta adresi geçersiz. Örnek: ad.soyad@ornek.com")
    if not bildirim_izni:
        tel = ep = None  # açık rıza yoksa iletişim bilgisi hiç saklanmaz (KVKK)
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

    # Yapay zekâ ile üretilmiş görsel kontrolü. İmza/meta veri kanıtı kesindir: iş açılmaz.
    # Model şüphesi kesin değildir: ihbar insan incelemesine düşer, belediye onaylarsa iş açılır.
    yz = None
    try:
        yz = yz_tespit.kontrol(veri, foto.content_type)
    except Exception:
        log.exception("Yapay zekâ fotoğraf kontrolü başarısız; ihbar normal akışla devam ediyor")
    if yz and yz["karar"] == "yapay":
        _analizler[ihbar_id] = {"ihbar_id": ihbar_id, "zaman": datetime.now(timezone.utc).isoformat(),
                                "enlem": enlem, "boylam": boylam, "aciklama": aciklama, "foto_url": foto_url,
                                "goruntu": None, "aciliyet": {}, "sahte_kontrol": None, "kume": None,
                                "inceleme_nedeni": "yapay_zeka", "sonuc": "elendi", "yapay_zeka": yz,
                                "sinif": None, "telefon_var": False}
        _kumelenmeyen_yaz(ihbar_id, "yapay_zeka", kapat=True)
        log.info("İhbar %s elendi: %s", ihbar_id, yz["aciklama"])
        return {"ihbar_no": ihbar_id, "durum": "reddedildi", "mesaj": YZ_RED_MESAJI}

    # Fotoğraf ilgililiği (CLIP): afiş, selfie, ekran görüntüsü gibi altyapıyla ilgisiz fotoğraf iş açmaz.
    # YOLO ilgisiz fotoğrafta da en yakın sınıfı bulabildiği için (ör. afiş -> tabela hasarı) YOLO'dan önce bakılır.
    ilgi = None
    try:
        ilgi = ilgi_kontrol.kontrol(yol)
    except Exception:
        log.exception("Fotoğraf ilgililik kontrolü başarısız; ihbar normal akışla devam ediyor")
    if ilgi and ilgi["karar"] == "ilgisiz":
        _analizler[ihbar_id] = {"ihbar_id": ihbar_id, "zaman": datetime.now(timezone.utc).isoformat(),
                                "enlem": enlem, "boylam": boylam, "aciklama": aciklama, "foto_url": foto_url,
                                "goruntu": None, "aciliyet": {}, "sahte_kontrol": {"ilgi": ilgi}, "kume": None,
                                "inceleme_nedeni": "ilgisiz_foto", "sonuc": "elendi", "yapay_zeka": yz,
                                "sinif": None, "telefon_var": False}
        _kumelenmeyen_yaz(ihbar_id, "ilgisiz_foto", kapat=True)
        log.info("İhbar %s elendi: %s", ihbar_id, ilgi["aciklama"])
        return {"ihbar_no": ihbar_id, "durum": "reddedildi",
                "mesaj": ILGISIZ_MESAJI.format(en_yakin=ilgi["en_yakin"])}

    try:
        # Tıkalı mazgal YOLO'da yok: sınıf vatandaşın seçiminden gelir, fotoğraf kanıt olarak saklanır
        g = goruntu.vatandas_secimi(yol, sorun_turu) if sorun_turu != "otomatik" else goruntu.analiz_goruntu(yol)
    except FileNotFoundError as e:
        log.error("%s", e)
        raise HTTPException(503, "Sistem şu an ihbar alamıyor, lütfen daha sonra deneyin.")
    except Exception:
        log.exception("Görüntü analizi başarısız")
        raise HTTPException(422, "Fotoğraf işlenemedi. Lütfen başka bir fotoğraf deneyin.")

    ana = g["ana_tespit"]
    if ana is None and ayarlar.UYGUNSUZ_FOTO_REDDET:
        # Fotoğrafta yol, su, elektrik ya da kaldırım arızası yok (manzara, selfie, ekran görüntüsü...):
        # ihbar kaydedilmez, panele düşmez, fotoğraf silinir; vatandaş başka bir fotoğraf seçer.
        yol.unlink(missing_ok=True)
        _uygunsuz_say()
        log.info("Uygunsuz fotoğraf reddedildi (arıza tespit edilmedi)")
        raise HTTPException(422, UYGUNSUZ_FOTO_MESAJI)
    try:
        a = moduller.aciliyet(aciklama, ana["sinif"] if ana else None)
    except Exception:
        log.exception("Aciliyet analizi başarısız; sahte modülle devam")
        a = sahte.aciliyet(aciklama, ana["sinif"] if ana else None)
    if ana is not None and a.get("celiski") and ayarlar.CELISKI_REDDET and sorun_turu == "otomatik":
        # Açıklama fotoğraftaki arızayla uyuşmuyor (ör. metin "kablo sarkıyor", fotoğraf yol çukuru):
        # ihbar panele düşmez; vatandaş açıklamayı ya da fotoğrafı düzeltip yeniden gönderir.
        yol.unlink(missing_ok=True)
        neden = (a.get("celiski_aciklama") or "").replace(" İnceleme gerekli.", "").rstrip(".")
        log.info("Çelişkili ihbar geri çevrildi: %s", neden)
        raise HTTPException(422, f"Açıklamanız fotoğrafla uyuşmuyor: {neden}. Lütfen açıklamayı fotoğraftaki "
                                 "arızaya göre düzeltin ya da arızayı gösteren doğru fotoğrafı ekleyin.")
    zaman = datetime.now(timezone.utc).isoformat()

    # Sahte / tekrar ihbar kontrolü (#12). Vatandaşa gösterilmez, cezalandırmaz; panelde bilgi olarak durur.
    sahte_kontrol = None
    if moduller.sahte_ihbar_kontrol is not None:
        try:
            onceki = [k["sahte_kontrol"]["foto_hash"] for k in list(_analizler.values())[-TEKRAR_KONTROL_SAYISI:]
                      if (k.get("sahte_kontrol") or {}).get("foto_hash")]
            sahte_kontrol = moduller.sahte_ihbar_kontrol(yol, enlem, boylam, onceki)
        except Exception:
            log.exception("Sahte ihbar kontrolü başarısız")
    if yz:  # panelde rozet ve analiz için ihbarla birlikte saklanır
        sahte_kontrol = {**(sahte_kontrol or {}), "yapay_zeka": yz}
    if ilgi:
        sahte_kontrol = {**(sahte_kontrol or {}), "ilgi": ilgi}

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
                 "telefon": tel, "eposta": ep, "bildirim_izni": bool(tel or ep), "vatandas_id": vatandas_id}

    _analizler[ihbar_id] = {"ihbar_id": ihbar_id, "zaman": zaman, "enlem": enlem, "boylam": boylam,
                            "aciklama": aciklama, "foto_url": foto_url, "goruntu": g,
                            "aciliyet": a, "sahte_kontrol": sahte_kontrol, "kume": None,
                            "inceleme_nedeni": inceleme_nedeni, "sonuc": None, "yapay_zeka": yz,
                            "sinif": ana["sinif"] if ana else None,
                            "telefon_var": bool(tel or ep),  # numara / e-posta panele hiç gitmez (KVKK)
                            "vatandas_id": vatandas_id}

    if ana is not None and yz and yz["karar"] == "supheli":
        _analizler[ihbar_id]["ihbar"] = ihbar  # belediye onaylarsa bu ihbarla iş açılır
        _kumelenmeyen_yaz(ihbar_id, "yapay_zeka_suphesi")
        return {"ihbar_no": ihbar_id, "durum": "inceleme",
                "mesaj": "İhbarınız alındı. Ekiplerimiz fotoğrafı inceledikten sonra işleme alınacak. Teşekkür ederiz."}

    # Açıklama başka bir arızayı anlatıyorsa (metin-fotoğraf çelişkisi) ya da fotoğrafın altyapıyla ilgisi
    # belirsizse iş açılmaz: ihbar belediye incelemesine düşer, belediye onaylarsa iş açılır.
    inceleme_on = None
    if ana is not None and a.get("celiski"):
        inceleme_on = ("metin_celiskisi", CELISKI_MESAJI)
    elif ana is not None and ilgi and ilgi["karar"] == "belirsiz":
        inceleme_on = ("ilgisi_belirsiz", BELIRSIZ_MESAJI)
    if inceleme_on:
        _analizler[ihbar_id].update(ihbar=ihbar, inceleme_nedeni=inceleme_on[0])
        _kumelenmeyen_yaz(ihbar_id, inceleme_on[0])
        return {"ihbar_no": ihbar_id, "durum": "inceleme", "mesaj": inceleme_on[1]}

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
                _kumelenmeyen_yaz(ihbar_id, "eski_goruntu", kapat=True)
                return {"ihbar_no": ihbar_id, "durum": "eski_goruntu", "mesaj": ESKI_GORUNTU_MESAJI}
            _bekleyen[ihbar_id] = {"ihbar": ihbar, "cozulen": cozulen, "zaman": datetime.now(timezone.utc)}
            _analizler[ihbar_id]["sonuc"] = "onay_bekliyor"
            tarih = _tarih_yaz(cozulen["cozulme_zamani"])
            return {"ihbar_no": ihbar_id, "durum": "soru", "kategori": kategori, "birim": ana["birim"],
                    "duzeltme_tarihi": cozulen["cozulme_zamani"], "cozulme_zamani": cozulen["cozulme_zamani"],
                    "mesafe_m": cozulen["mesafe_m"],
                    "soru": (f"Bu noktadaki {SINIF_ADI.get(ana['sinif'], 'arıza')} {tarih} tarihinde düzeltildi "
                             "olarak işaretlendi. Fotoğrafı bu tarihten sonra mı çektiniz?"),
                    "secenekler": {"evet": f"Evet, {tarih} sonrası çektim",
                                   "hayir": "Hayır, daha önce çekmiştim",
                                   "emin_degilim": "Emin değilim"},
                    "mesaj": "Bu nokta yakın zamanda düzeltildi; ihbarınızı iletmeden önce bir sorumuz var."}
        kume, inceleme_nedeni = _kaydet(ihbar)
        _analizler[ihbar_id].update(kume=kume, inceleme_nedeni=inceleme_nedeni)
        if inceleme_nedeni:
            _analizler[ihbar_id]["ihbar"] = ihbar
    if inceleme_nedeni:
        _kumelenmeyen_yaz(ihbar_id, inceleme_nedeni)

    if inceleme_nedeni == "kayit_hatasi":
        return {"ihbar_no": ihbar_id, "durum": "inceleme",
                "kategori": KATEGORI_ADI.get(ana["ana_kategori"], ana["ana_kategori"]),
                "birim": ana["birim"],
                "mesaj": "İhbarınız alındı. Ekiplerimiz en kısa sürede inceleyecek. Teşekkür ederiz."}
    if ana is None:
        return {"ihbar_no": ihbar_id, "durum": "inceleme",
                "mesaj": "İhbarınız alındı. Fotoğrafta arıza otomatik tespit edilemedi; ekiplerimiz elle inceleyecek."}
    return _iletildi_yaniti(ihbar_id, ana, a=a)


class Yanit(BaseModel):
    cevap: Literal["evet", "hayir", "emin_degilim"] = Field(
        ..., description="evet: düzeltmeden sonra çektim, hayir: önce çektim, emin_degilim")


class Onay(BaseModel):
    sonra_mi: bool | None = Field(..., description="true: düzeltmeden sonra çektim, false: önce, null: emin değilim")


@app.post("/ihbar/{ihbar_id}/yanit", tags=["vatandaş"])
def ihbar_yanit(ihbar_id: str, y: Yanit):
    """#20: "Fotoğrafı bu tarihten sonra mı çektiniz?" sorusunun yanıtı (30 dk geçerli).

    evet: yeniden bozulmuş, yeni iş açılır (onceki_kume_id ile) -> "iletildi".
    hayir: eski görüntü, iş açılmaz -> "eski_goruntu".
    emin_degilim: ihbar "İnceleme bekleyen" listesine düşer -> "inceleme".
    """
    return _yanit_isle(ihbar_id, {"evet": True, "hayir": False, "emin_degilim": None}[y.cevap])


@app.post("/ihbar/{ihbar_id}/onay", tags=["vatandaş"], deprecated=True)
def ihbar_onay(ihbar_id: str, o: Onay):
    """Eski ad: /yanit ile aynı ({"sonra_mi": true | false | null})."""
    return _yanit_isle(ihbar_id, o.sonra_mi)


def _yanit_isle(ihbar_id: str, sonra_mi: bool | None):
    b = _bekleyen.pop(ihbar_id, None)
    if b is None or datetime.now(timezone.utc) - b["zaman"] > ONAY_SURESI:
        if b is not None:
            _analizler.get(ihbar_id, {}).update(sonuc=None, ihbar=b["ihbar"])
            _kumelenmeyen_yaz(ihbar_id, "cozulen_yer_belirsiz")
        raise HTTPException(404, "Onay bekleyen böyle bir ihbar yok ya da süresi doldu.")
    kayit = _analizler.get(ihbar_id, {})
    kayit["sonra_mi"] = sonra_mi
    ihbar = b["ihbar"]
    if sonra_mi is False:
        kayit["sonuc"] = "kapandi"
        _kumelenmeyen_yaz(ihbar_id, "eski_goruntu", kapat=True)
        return {"ihbar_no": ihbar_id, "durum": "eski_goruntu", "mesaj": ESKI_GORUNTU_MESAJI}
    if sonra_mi is None:
        kayit.update(sonuc=None, ihbar=ihbar)
        _kumelenmeyen_yaz(ihbar_id, "cozulen_yer_belirsiz")
        return {"ihbar_no": ihbar_id, "durum": "inceleme",
                "mesaj": "İhbarınız alındı. Ekiplerimiz noktayı kontrol edecek. Teşekkür ederiz."}
    ihbar["onceki_kume_id"] = b["cozulen"]["kume_id"]
    kume, neden = _kaydet(ihbar)
    kayit.update(kume=kume, inceleme_nedeni=neden, sonuc="yeniden_bozuldu" if kume else None)
    if neden:
        kayit["ihbar"] = ihbar
        _kumelenmeyen_yaz(ihbar_id, neden)
        return {"ihbar_no": ihbar_id, "durum": "inceleme",
                "mesaj": "İhbarınız alındı. Ekiplerimiz en kısa sürede inceleyecek. Teşekkür ederiz."}
    return _iletildi_yaniti(ihbar_id, {"ana_kategori": ihbar["ana_kategori"], "birim": ihbar["birim"]})


# ---------------- kamera incelemesi (kamyon / saha kameraları) ----------------
_kamera_basligi = APIKeyHeader(name="X-Kamera-Anahtari", auto_error=False)
KAYNAK_ADI = {"kamyon": "kamera_kamyon", "saha": "kamera_saha"}


def kamera_yetkisi(anahtar: str | None = Security(_kamera_basligi)):
    if not ayarlar.KAMERA_ANAHTARI:
        raise HTTPException(503, "Kamera ucu kapalı: KAMERA_ANAHTARI ayarlanmamış.")
    if not anahtar or not secrets.compare_digest(anahtar, ayarlar.KAMERA_ANAHTARI):
        raise HTTPException(401, "Kamera anahtarı eksik ya da yanlış.")


@app.post("/kamera/kare", tags=["kamera"], dependencies=[Depends(kamera_yetkisi)])
def kamera_karesi(foto: UploadFile = File(...),
                  enlem: float = Form(..., ge=-90, le=90),
                  boylam: float = Form(..., ge=-180, le=180),
                  kaynak: Literal["kamyon", "saha"] = Form(...),
                  kaynak_id: str = Form(..., min_length=1, max_length=100, description="Ör. 'Kamyon 12'"),
                  cekim_zamani: datetime | None = Form(None, description="Karenin çekildiği an (ISO 8601)")):
    """Haftalık kamera taramasından tek kare (scripts/kamera_tarama.py gönderir).

    Yalnızca belediye içi: vatandaş ekranında hiç görünmez, panelde "kamera incelemesiyle bulundu" olur.
    durum: eklendi | tespit_yok | zaten_kayitli | duzeltmeden_once.
    Tespit olmayan kareler saklanmaz (KVKK: kimse bakmadan insan/plaka görüntüsü biriktirilmez).
    """
    uzanti = IZINLI_TURLER.get(foto.content_type or "")
    if uzanti is None:
        raise HTTPException(415, "Kare JPEG, PNG ya da WEBP olmalı.")
    veri = foto.file.read(MAKS_BOYUT + 1)
    if len(veri) > MAKS_BOYUT:
        raise HTTPException(413, "Kare 15 MB'tan büyük olamaz.")
    cekim = (cekim_zamani or datetime.now(timezone.utc))
    if cekim.tzinfo is None:
        cekim = cekim.replace(tzinfo=TR)

    ihbar_id = "k" + uuid.uuid4().hex[:11]
    yol = ayarlar.YUKLEME_KLASORU / f"{ihbar_id}{uzanti}"
    yol.write_bytes(veri)
    try:
        g = goruntu.analiz_goruntu(yol)
    except Exception:
        yol.unlink(missing_ok=True)
        log.exception("Kamera karesi işlenemedi")
        raise HTTPException(422, "Kare işlenemedi.")
    ana = g["ana_tespit"]
    if ana is None or ana["guven"] < ayarlar.KAMERA_GUVEN:
        yol.unlink(missing_ok=True)
        return {"durum": "tespit_yok"}

    onceki_kume_id = None
    try:
        cozulen = moduller.yakin_cozulen(ana["sinif"], enlem, boylam)
    except Exception:
        log.exception("Yakında çözülen küme sorgusu başarısız")
        cozulen = None
    if cozulen:
        if cekim < datetime.fromisoformat(cozulen["cozulme_zamani"]):
            yol.unlink(missing_ok=True)  # düzeltmeden önce çekilmiş kare: eski görüntü
            return {"durum": "duzeltmeden_once", "cozulen_kume_id": cozulen["kume_id"]}
        onceki_kume_id = cozulen["kume_id"]  # düzeltmeden sonra kamera yine görüyor: yeniden bozulma
    elif moduller.ayni_kaynak_yakinda_var(kaynak_id, ana["sinif"], enlem, boylam):
        yol.unlink(missing_ok=True)  # aynı kamera bu arızayı bu hafta zaten bildirdi
        return {"durum": "zaten_kayitli"}

    zaman = datetime.now(timezone.utc).isoformat()
    ihbar = {"ihbar_id": ihbar_id, "zaman": zaman, "enlem": enlem, "boylam": boylam,
             "aciklama": f"Kamera incelemesi: {kaynak_id}", "foto_url": f"/panel/foto/{yol.name}",
             "sinif": ana["sinif"], "ana_kategori": ana["ana_kategori"], "birim": ana["birim"],
             "guven": ana["guven"], "bbox": ana["bbox"], "alan_orani": ana["alan_orani"],
             "goruntu_boyutu": g["boyut"], "hasar_siddeti_puani": ana["hasar_siddeti_puani"],
             "aninda_bildirim": ana["aninda_bildirim"], "tadilat_talimati": ana.get("tadilat_talimati"),
             "derinlik": ana.get("derinlik"), "aciliyet_puani": 0, "risk_ifadeleri": [], "celiski": False,
             "kaynak": KAYNAK_ADI[kaynak], "kaynak_id": kaynak_id, "cekim_zamani": cekim.isoformat(),
             "onceki_kume_id": onceki_kume_id}
    kume, neden = _kaydet(ihbar)
    _analizler[ihbar_id] = {"ihbar_id": ihbar_id, "zaman": zaman, "enlem": enlem, "boylam": boylam,
                            "aciklama": ihbar["aciklama"], "foto_url": ihbar["foto_url"], "goruntu": g,
                            "aciliyet": {"aciliyet_puani": 0, "risk_ifadeleri": [], "celiski": False},
                            "sahte_kontrol": None, "kume": kume, "inceleme_nedeni": neden,
                            "kaynak": ihbar["kaynak"], "kaynak_id": kaynak_id, "cekim_zamani": ihbar["cekim_zamani"],
                            "sinif": ihbar["sinif"]}
    if kume is None:
        _analizler[ihbar_id]["ihbar"] = ihbar
        _kumelenmeyen_yaz(ihbar_id, neden)
        return {"durum": "inceleme", "ihbar_id": ihbar_id}
    return {"durum": "eklendi", "ihbar_id": ihbar_id, "kume_id": kume["kume_id"], "yeni_mi": kume.get("yeni_mi"),
            "sinif": ana["sinif"], "guven": round(ana["guven"], 3), "yeniden_bozulma": onceki_kume_id is not None}


# ---------------- belediye paneli ----------------
@app.get("/panel/kumeler", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def kumeler(birim: str | None = Query(None, description="Örn. 'Fen İşleri Müdürlüğü'. Boşsa tüm birimler."),
            durum: Literal["acik", "kapali"] | None = Query("acik"),
            kaynak: Literal["kamera", "vatandas"] | None = Query(
                None, description="kamera: kamera incelemesiyle bulunanlar; vatandas: vatandaş bildirimi olanlar"),
            kim: dict = Depends(panel_yetkisi)):
    """Olay kümeleri, öncelik skoruna göre sıralı. Her kümede skor_bilesenleri, foto_url,
    kamera_ihbar_sayisi ve kaynaklar bulunur. Birim personeli yalnızca kendi biriminin işlerini görür."""
    return moduller.kumeleri_listele(kim.get("birim") or birim, durum, kaynak)


@app.get("/panel/kume/{kume_id}", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def kume(kume_id: int, kim: dict = Depends(panel_yetkisi)):
    """İş emri kartı: kümenin tüm bilgileri ve bağlı ihbarlar."""
    k = moduller.kume_getir(kume_id)
    if k is None:
        raise HTTPException(404, "Küme bulunamadı.")
    _birim_kontrol(kim, k.get("birim"))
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
def inceleme_bekleyenler(durum: Literal["bekliyor", "onaylandi", "reddedildi", "kapandi", "tum"] = "bekliyor"):
    """Kümeye düşmeyen ihbarlar (#11), en yeni önce. Veritabanında kalıcıdır.

    inceleme_nedeni: tespit_yok | kayit_hatasi | cozulen_yer_belirsiz | yapay_zeka_suphesi | metin_celiskisi |
    ilgisi_belirsiz (bekleyenler); yapay_zeka (kesin, elendi), ilgisiz_foto ve eski_goruntu "kapandi" durumundadır, ?durum=kapandi ya da tum ile görülür.
    ise_donusturulebilir: true ise POST /panel/inceleme/{ihbar_id}/onayla ile iş açılabilir.
    """
    try:
        satirlar = moduller.kumelenmeyen_listele(None if durum == "tum" else durum)
    except Exception:
        log.exception("Kümeye girmeyen ihbarlar okunamadı; bellekteki liste gösteriliyor")
        satirlar = [{"ihbar_no": k["ihbar_id"], "olusturma_zamani": k["zaman"], "enlem": k["enlem"],
                     "boylam": k["boylam"], "aciklama": k["aciklama"], "foto_yolu": k["foto_url"],
                     "neden": k["inceleme_nedeni"], "inceleme_durumu": "bekliyor", "yz_kontrol": k.get("yapay_zeka"),
                     "kaynak": k.get("kaynak", "vatandas")}
                    for k in sorted(_analizler.values(), key=lambda k: k["zaman"], reverse=True)
                    if k["kume"] is None and k.get("inceleme_nedeni") and k.get("sonuc") not in ("kapandi", "elendi")]
    sonuc = []
    for r in satirlar:
        m = _analizler.get(r["ihbar_no"], {})
        a = m.get("aciliyet") or {}
        sonuc.append({"ihbar_id": r["ihbar_no"], "zaman": r["olusturma_zamani"], "enlem": r["enlem"],
                      "boylam": r["boylam"], "aciklama": r["aciklama"], "foto_url": r["foto_yolu"],
                      "kaynak": r.get("kaynak", "vatandas"), "inceleme_nedeni": r["neden"],
                      "inceleme_durumu": r["inceleme_durumu"], "yapay_zeka": r.get("yz_kontrol"),
                      "aciliyet": {x: a.get(x) for x in
                                   ("aciliyet_puani", "seviye", "risk_ifadeleri", "celiski", "celiski_aciklama")},
                      "sahte_kontrol": m.get("sahte_kontrol"),
                      "ise_donusturulebilir": r["inceleme_durumu"] == "bekliyor" and bool(m.get("ihbar"))})
    return sonuc


@app.post("/panel/inceleme/{ihbar_id}/onayla", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def inceleme_onayla(ihbar_id: str):
    """İncelenen ihbarı gerçek sayıp işe dönüştürür (ör. yapay zekâ şüphesi yersizdi)."""
    k = _analizler.get(ihbar_id)
    if not k or not k.get("ihbar") or k.get("kume"):
        raise HTTPException(409, "Bu ihbar işe dönüştürülemiyor: fotoğrafta arıza tespit edilmemiş, zaten işe "
                                 "dönüştürülmüş ya da sunucu yeniden başladığı için ayrıntısı yok. Reddedebilirsiniz.")
    kume, neden = _kaydet(k["ihbar"])
    if neden:
        raise HTTPException(503, "İş açılamadı (veritabanı). Biraz sonra tekrar deneyin.")
    k.update(kume=kume, inceleme_nedeni=None, sonuc="onaylandi")
    try:
        moduller.kumelenmeyen_karar(ihbar_id, "onaylandi")
    except Exception:
        log.exception("İnceleme kararı yazılamadı")
    return {"ihbar_id": ihbar_id, "durum": "onaylandi", "kume_id": kume.get("kume_id"), "yeni_mi": kume.get("yeni_mi")}


@app.post("/panel/inceleme/{ihbar_id}/reddet", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def inceleme_reddet(ihbar_id: str):
    """İncelenen ihbarı geçersiz sayar (ör. yapay zekâ ile üretilmiş, arıza yok). İş açılmaz."""
    if not moduller.kumelenmeyen_karar(ihbar_id, "reddedildi"):
        raise HTTPException(404, "İnceleme bekleyen böyle bir ihbar yok.")
    _analizler.get(ihbar_id, {}).update(sonuc="reddedildi")
    return {"ihbar_id": ihbar_id, "durum": "reddedildi"}


@app.get("/panel/analiz", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def panel_analiz(gun: int = Query(7, ge=1, le=90, description="Kaç günlük dönem (varsayılan haftalık)")):
    """Dönem özeti: gelen ihbar, açılan/çözülen/açık iş, birim bazında durum, kamera tespitleri,
    yapay zekâ ile üretildiği için elenen ve şüpheli ihbarlar, günlük seri; "iklim" bölümü (hava, bozulma/sel
    riski, yağışlı günlerde su arızası, karbon). İklim verisi alınamazsa iklim.hata dolu, analiz yine döner."""
    a = moduller.analiz(gun)
    try:
        a["iklim"] = moduller.iklim_analizi(gun)
    except Exception:
        log.exception("Haftalık analizin iklim bölümü hesaplanamadı")
        a["iklim"] = {"hata": "İklim verisi alınamadı"}
    return a


def _zaman(v):
    if v is None:
        return None
    d = v if isinstance(v, datetime) else datetime.fromisoformat(str(v))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _haftalik_cozum(kapali, hafta=8):
    """Son `hafta` haftada her hafta düzeltilen iş sayısı ve ortalama çözüm süresi (saat)."""
    bugun = datetime.now(TR).date()
    pazartesi = bugun - timedelta(days=bugun.weekday())
    kovalar = {pazartesi - timedelta(weeks=i): [] for i in range(hafta)}
    for x in kapali:
        c, o = _zaman(x.get("cozulme_zamani")), _zaman(x.get("olusturma_zamani"))
        if c is None or o is None:
            continue
        g = c.astimezone(TR).date()
        bas = g - timedelta(days=g.weekday())
        if bas in kovalar:
            kovalar[bas].append(max(0.0, (c - o).total_seconds() / 3600))
    return [{"hafta_basi": b.isoformat(), "adet": len(v),
             "ortalama_saat": round(sum(v) / len(v), 1) if v else None}
            for b, v in sorted(kovalar.items())]


_karne_onbellek = {}
KARNE_SURE = timedelta(seconds=60)


@app.get("/kamu/karne", tags=["vatandaş"])
def kamu_karne(gun: int = Query(30, ge=1, le=90, description="Kaç günlük dönem")):
    """Herkese açık belediye karnesi (vatandaş uygulamasının ilk ekranı, karekodla açılır).
    Yalnızca toplu sayılar: kişisel veri, fotoğraf, açıklama, öncelik puanı ya da iç uyarı içermez."""
    k = _karne_onbellek.get(gun)
    if k and datetime.now(timezone.utc) - k[0] < KARNE_SURE:
        return k[1]
    try:
        a = moduller.analiz(gun)
        kapali = moduller.kumeleri_listele(None, "kapali")
    except Exception:
        log.exception("Karne hesaplanamadı")
        raise HTTPException(503, "Belediye karnesi şu an alınamıyor.")
    o = a["ozet"]
    son = [{"tur": SINIF_ADI.get(x.get("sinif"), "arıza"), "birim": x.get("birim"),
            "tarih": _tarih_yaz(str(x["cozulme_zamani"])) if x.get("cozulme_zamani") else None}
           for x in kapali[:5]]
    karne = {
        "donem_gun": gun,
        "gelen_ihbar": o["gelen_ihbar"], "cozulen_is": o["cozulen_is"], "acik_is": o["acik_is"],
        "ortalama_cozum_saat": o["ortalama_cozum_saat"],
        "kamera_tespiti": o["kamera_tespiti"], "yapay_zeka_elenen": o["yapay_zeka_elenen"],
        "birimler": [{"birim": b["birim"], "cozulen_is": b["cozulen_is"], "acik_is": b["acik_is"],
                      "ortalama_cozum_saat": b["ortalama_cozum_saat"]} for b in a["birimler"]],
        "gunluk": [{"tarih": g["tarih"], "gelen": g["gelen"], "cozulen": g["cozulen"]} for g in a["gunluk"]],
        "son_duzeltilenler": son,
        "haftalik_cozum": _haftalik_cozum(kapali),
        "guncelleme": datetime.now(TR).isoformat(timespec="minutes"),
    }
    _karne_onbellek[gun] = (datetime.now(timezone.utc), karne)
    return karne


@app.get("/panel/iklim", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def panel_iklim(senaryo: Literal["saganak"] | None = Query(
        None, description="Demo: saganak = yarına 45 mm yağış yazılır (panelde 'Senaryo, gerçek tahmin değil')")):
    """Karabük için yol bozulma riski (16 gün) ve sel riski. Sel 3 gün içinde orta/yüksekse
    sel.oncelikli_noktalar: sağanaktan önce açılacak mazgallar (açık su arızaları + kök neden uyarılı çukurlar).
    Öncelik skoru değişmez; iklim bilgisi yalnızca gösterilir. Hava 1 saat önbellekte tutulur."""
    try:
        s = moduller.iklim_riski(senaryo)
    except moduller.IklimHatasi as e:
        raise HTTPException(503, f"İklim verisi alınamadı: {e}")
    try:
        s["sel"]["oncelikli_noktalar"] = moduller.saganak_oncesi_noktalar() if s["sel"]["uc_gun_icinde_uyari"] else []
    except Exception:
        log.exception("Sağanak öncesi noktalar alınamadı")
        s["sel"]["oncelikli_noktalar"] = []
    return s


class Duzeltme(BaseModel):
    cozum_notu: str | None = Field(None, max_length=500, description="Örn. 'Sıcak asfalt yapıldı, ekip 3'")


class Cozum(BaseModel):
    not_: str | None = Field(None, alias="not", max_length=500, description="Eski ad: cozum_notu ile aynı")


@app.post("/panel/kume/{kume_id}/duzeltildi", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def kume_duzeltildi(kume_id: int, d: Duzeltme | None = None, kim: dict = Depends(panel_yetkisi)):
    """#20: belediye "düzeltildi" der. Küme kapanır (açık listeden kalkar), telefon bırakan
    vatandaşlara SMS kuyruğa alınır ve numaraları silinir. Zaten kapalıysa zaten_kapaliydi: true."""
    _birim_kontrol(kim, (moduller.kume_getir(kume_id) or {}).get("birim"))
    return _kumeyi_kapat(kume_id, d.cozum_notu if d else None)


@app.post("/panel/kume/{kume_id}/cozuldu", tags=["panel"], dependencies=[Depends(panel_yetkisi)], deprecated=True)
def kume_cozuldu(kume_id: int, c: Cozum | None = None):
    """Eski ad: /duzeltildi ile aynı ({"not": "..."})."""
    return _kumeyi_kapat(kume_id, c.not_ if c else None)


def _kumeyi_kapat(kume_id: int, notu: str | None):
    try:
        sonuc = moduller.kumeyi_coz(kume_id, notu)
    except moduller.ZatenKapali:
        # Panel iki kez basılırsa hata değil: mevcut kapanış bilgisi döner, SMS tekrar gitmez
        k = moduller.kume_getir(kume_id) or {}
        return {"kume_id": kume_id, "durum": "kapali", "cozulme_zamani": k.get("cozulme_zamani"),
                "zaten_kapaliydi": True, "bildirim_gonderilen": 0, "sms_kuyruga_alinan": 0, "sms_metni": None}
    if sonuc is None:
        raise HTTPException(404, "Küme bulunamadı.")
    mesaj = SMS_METNI.format(sinif=SINIF_ADI.get(sonuc["sinif"], "arıza"))
    kuyrukta, sms_n, eposta_n = [], 0, 0
    for t in sonuc["telefonlar"]:
        try:
            gitti = False
            if t.get("telefon") and bildirim.sms_gonder(t["telefon"], mesaj):
                gitti, sms_n = True, sms_n + 1
            if t.get("eposta") and bildirim.eposta_gonder(t["eposta"], EPOSTA_KONUSU, mesaj):
                gitti, eposta_n = True, eposta_n + 1
            if gitti:
                kuyrukta.append(t["ihbar_id"])
        except Exception:
            log.exception("Bildirim kuyruğa alınamadı (ihbar %s)", t["ihbar_id"])
    try:
        moduller.sms_gonderildi(kuyrukta)
    except Exception:
        log.exception("SMS durumu kaydedilemedi")
    return {"kume_id": kume_id, "durum": "kapali", "cozulme_zamani": sonuc["cozulme_zamani"],
            "zaten_kapaliydi": False, "bildirim_gonderilen": len(kuyrukta), "sms_kuyruga_alinan": sms_n,
            "eposta_kuyruga_alinan": eposta_n, "sms_metni": mesaj}


@app.get("/panel/sms-kuyrugu", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def sms_kuyrugu():
    """Demo: vatandaşlara giden SMS ve e-postalar (alıcılar maskeli). Gerçekte gönderilmez."""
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


# ---------------- vatandaş uygulaması (karekod) ----------------
# `npm run build:kamu` çıktısı (frontend/dist-kamu) varsa aynı sunucudan /uygulama/ altında yayınlanır.
# Uygulama API'yi aynı adresten çağırır; tek bir tünel adresi (ör. cloudflared) karekod için yeter.
if ayarlar.BELEDIYE_PANELI.is_dir():  # npm run build:belediye -> personel girişli panel /belediye/
    app.mount("/belediye", StaticFiles(directory=ayarlar.BELEDIYE_PANELI, html=True), name="belediye")
if ayarlar.VATANDAS_UYGULAMA.is_dir():
    app.mount("/uygulama", StaticFiles(directory=ayarlar.VATANDAS_UYGULAMA, html=True), name="uygulama")

    @app.get("/", include_in_schema=False)
    def kok():
        return RedirectResponse("/uygulama/")


# ---------------- hesaplar ----------------
class Kayit(BaseModel):
    ad: str = Field(..., min_length=2, max_length=80)
    kimlik: str = Field(..., max_length=254, description="Cep telefonu (05XX...) ya da e-posta")
    sifre: str = Field(..., min_length=8, max_length=128)
    kvkk_onay: bool = Field(..., description="Aydınlatma metni ve açık rıza")


class Giris(BaseModel):
    kimlik: str = Field(..., max_length=254)
    sifre: str = Field(..., max_length=128)


class PersonelGiris(BaseModel):
    kullanici_adi: str = Field(..., max_length=64)
    sifre: str = Field(..., max_length=128)


def _kimlik_duzelt(ham):
    k = bildirim.telefon_duzelt(ham) if "@" not in ham else bildirim.eposta_duzelt(ham)
    if not k:
        raise HTTPException(422, "Geçerli bir cep telefonu (0532 123 45 67) ya da e-posta yazın.")
    return k


def _hesap_hata(e):
    return HTTPException(e.kod, e.mesaj)


def _vatandas_yaniti(v):
    return {"belirtec": hesaplar.belirtec_uret("vatandas", v["id"], hesaplar.VATANDAS_SURE),
            "ad": v["ad"], "kimlik": hesaplar.maskele(v["kimlik"]),
            "kanal": "eposta" if "@" in v["kimlik"] else "sms"}


@app.post("/hesap/kayit", tags=["hesap"])
def hesap_kayit(k: Kayit):
    """Vatandaş hesabı açar. Kimlik telefon ya da e-posta; şifre en az 8 karakter; KVKK onayı zorunlu."""
    if not k.kvkk_onay:
        raise HTTPException(422, "Hesap açmak için KVKK aydınlatma metnini onaylayın.")
    try:
        return _vatandas_yaniti(hesaplar.vatandas_kaydet(k.ad.strip(), _kimlik_duzelt(k.kimlik), k.sifre))
    except hesaplar.HesapHatasi as e:
        raise _hesap_hata(e)


@app.post("/hesap/giris", tags=["hesap"])
def hesap_giris(g: Giris):
    try:
        return _vatandas_yaniti(hesaplar.vatandas_giris(_kimlik_duzelt(g.kimlik), g.sifre))
    except hesaplar.HesapHatasi as e:
        raise _hesap_hata(e)


def _vatandas_gerekli(vid: int | None = Depends(vatandas_oturumu)):
    if vid is None:
        raise HTTPException(401, "Giriş yapın.")
    return vid


@app.get("/hesap/ben", tags=["hesap"])
def hesap_ben(vid: int = Depends(_vatandas_gerekli)):
    try:
        v = hesaplar.vatandas_getir(vid)
    except hesaplar.HesapHatasi as e:
        raise _hesap_hata(e)
    if v is None:
        raise HTTPException(401, "Hesap bulunamadı.")
    return {"ad": v["ad"], "kimlik": hesaplar.maskele(v["kimlik"]), "kanal": "eposta" if "@" in v["kimlik"] else "sms",
            "iletisim": v["kimlik"]}


@app.get("/hesap/ihbarlarim", tags=["hesap"])
def hesap_ihbarlarim(vid: int = Depends(_vatandas_gerekli)):
    """Vatandaşın kendi ihbarları ve canlı durumu: iletildi (birim ilgileniyor) | duzeltildi | inceleme | reddedildi."""
    try:
        liste = hesaplar.vatandas_ihbarlari(vid)
    except hesaplar.HesapHatasi as e:
        raise _hesap_hata(e)
    durum_ad = {"acik": "iletildi", "kapali": "duzeltildi"}
    return [{**i, "durum": durum_ad.get(i["durum"], i["durum"]), "tur": SINIF_ADI.get(i["sinif"], "inceleniyor")}
            for i in liste]


@app.get("/hesap/foto/{dosya}", tags=["hesap"])
def hesap_foto(dosya: str, vid: int = Depends(_vatandas_gerekli)):
    """Vatandaş yalnızca kendi gönderdiği fotoğrafı görebilir."""
    yol = (ayarlar.YUKLEME_KLASORU / dosya).resolve()
    if yol.parent != ayarlar.YUKLEME_KLASORU.resolve() or not yol.is_file() or not hesaplar.vatandas_fotosu_mu(vid, dosya):
        raise HTTPException(404, "Fotoğraf bulunamadı.")
    return FileResponse(yol)


@app.post("/panel/giris", tags=["panel"])
def panel_giris(g: PersonelGiris):
    """Belediye personeli girişi: 12 saat geçerli oturum belirteci (Authorization: Bearer)."""
    try:
        p = hesaplar.personel_giris(g.kullanici_adi.strip().lower(), g.sifre)
    except hesaplar.HesapHatasi as e:
        raise _hesap_hata(e)
    belirtec = hesaplar.belirtec_uret("personel", p["id"], hesaplar.PERSONEL_SURE, ad=p["ad"], birim=p["birim"],
                                      rol=p["rol"], k=p["kullanici_adi"])
    return {"belirtec": belirtec, "ad": p["ad"], "birim": p["birim"], "rol": p["rol"], "kullanici_adi": p["kullanici_adi"]}


@app.get("/panel/ben", tags=["panel"])
def panel_ben(kim: dict = Depends(panel_yetkisi)):
    return kim
