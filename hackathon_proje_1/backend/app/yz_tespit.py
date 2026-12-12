"""Yapay zekâ ile üretilmiş fotoğraf kontrolü (Kişi 1).

Dört katman, en güvenilirden başlayarak:
  1. C2PA / Content Credentials: OpenAI, Adobe, Google, Microsoft gibi üreticilerin görsele gömdüğü
     imzalı köken bilgisi. "trainedAlgorithmicMedia" diyorsa görsel yapay zekâ üretimidir.
  2. Meta veri izleri: XMP'deki IPTC DigitalSourceType, EXIF "Software" alanı, Stable Diffusion
     PNG "parameters" bloğu gibi üretici izleri.
  3. Görünmez filigranlar (SynthID'nin açık kaynak karşılıkları):
     - Stable Diffusion (resmî kod ve diffusers SDXL) DWT-DCT filigranı: sabit mesaj, kesin kanıt.
       Kırılgan: JPEG'e yeniden kaydedilince kaybolur, yalnızca ham çıktıyı yakalar.
     - Adobe TrustMark (Content Credentials'ın "kalıcı" filigranı): meta veri silinse, JPEG'e kaydedilip
       küçültülse de kalır. Görselin bir içerik kimliği taşıdığını gösterir; yapay zekâ olduğunu tek başına
       söylemez, bu yüzden "supheli". Yanlış alarmı önlemek için iki farklı boyutta okunur, mesaj aynı olmalı.
  4. Sınıflandırıcı model (Hugging Face): imza/iz silinmiş görseller için olasılık verir.

1, 2 ve SD filigranı kesin kanıttır ("yapay"). TrustMark ve model yalnızca şüphedir ("supheli"):
ihbar elenmez, insan incelemesine gider. Google SynthID'yi okuyan açık bir geliştirici API'si yok.
"""
import io
import json
import logging
import re
import threading

from . import ayarlar

log = logging.getLogger("yz_tespit")

# IPTC DigitalSourceType değerleri (https://cv.iptc.org/newscodes/digitalsourcetype/)
YZ_TURLERI = {"trainedalgorithmicmedia", "compositewithtrainedalgorithmicmedia"}  # üretken yapay zekâ
BILGISAYAR_TURLERI = {"algorithmicmedia", "compositesynthetic", "digitalcreation", "virtualrecording",
                      "algorithmicallyenhanced", "datadrivenmedia"}  # kamera fotoğrafı değil ama yapay zekâ da değil
_KAYNAK_TURU = re.compile(rb"digitalsourcetype/([a-z]+)", re.I)


def _kaynak_turleri(veri):
    return {t.decode().lower() for t in _KAYNAK_TURU.findall(veri)}


def _tur_karari(turler):
    if turler & YZ_TURLERI:
        return "yapay"
    if turler & BILGISAYAR_TURLERI:
        return "bilgisayar"
    return None


URETICI_IZLERI = ("midjourney", "dall-e", "dall·e", "dalle", "stable diffusion", "stablediffusion",
                  "novelai", "firefly", "imagen", "gemini", "chatgpt", "openai", "leonardo.ai",
                  "flux", "comfyui", "automatic1111", "invokeai", "dreamstudio", "ideogram", "grok")

_kilit = threading.Lock()
_siniflandirici = None
_model_hatasi = None
_trustmark = None
_trustmark_hatasi = None

# Stable Diffusion filigran mesajları (kaynak: diffusers stable_diffusion_xl/watermark.py,
# CompVis/stable-diffusion scripts/txt2img.py)
SDXL_BITLERI = [int(b) for b in bin(0b101100111110110010010000011110111011000110011110)[2:]]
SD1_BITLERI = [int(b) for bayt in "StableDiffusionV1".encode() for b in f"{bayt:08b}"]


def _c2pa_kontrol(veri, mime):
    try:
        import c2pa
    except ImportError:
        return None
    try:
        okuyucu = c2pa.Reader.try_create(mime, io.BytesIO(veri))
    except Exception as e:  # bozuk ya da desteklenmeyen manifest: imza yokmuş gibi devam
        log.info("C2PA okunamadı: %s", e)
        return None
    if okuyucu is None:
        return None
    with okuyucu:
        j = json.loads(okuyucu.json())
    aktif = (j.get("manifests") or {}).get(j.get("active_manifest"), {})
    turler = _kaynak_turleri(json.dumps(aktif.get("assertions", [])).encode())
    uretici = None
    bilgi = aktif.get("claim_generator_info") or []
    if bilgi:
        uretici = bilgi[0].get("name")
    uretici = uretici or aktif.get("claim_generator")
    return {"tur": _tur_karari(turler), "turler": sorted(turler), "uretici": uretici,
            "imza_durumu": j.get("validation_state")}


def _meta_kontrol(veri):
    """XMP/EXIF/PNG metin bloklarında üretici izi arar. Görselin tamamı taranmaz, baştaki meta veri bölümü yeter."""
    bas = veri[:256 * 1024]
    kucuk = bas.lower()
    tur = _tur_karari(_kaynak_turleri(bas))
    if tur:
        return {"tur": tur, "iz": "IPTC DigitalSourceType"}
    if b"steps:" in kucuk and b"sampler:" in kucuk:  # Stable Diffusion WebUI PNG "parameters"
        return {"tur": "yapay", "iz": "Stable Diffusion parametreleri"}
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(veri))
        alanlar = [str(v) for v in getattr(img, "info", {}).values() if isinstance(v, (str, bytes))]
        exif = img.getexif()
        for etiket in (0x0131, 0x010E, 0x013B):  # Software, ImageDescription, Artist
            if exif.get(etiket):
                alanlar.append(str(exif.get(etiket)))
    except Exception:
        alanlar = []
    for a in alanlar:
        a = a.lower()
        for iz in URETICI_IZLERI:
            if re.search(r"(?<![a-z])" + re.escape(iz) + r"(?![a-z])", a):
                return {"tur": "yapay", "iz": iz}
    return {"tur": None, "iz": None}


def _sd_filigrani(img):
    """Stable Diffusion görünmez filigranı. 200 gerçek fotoğrafta en yüksek eşleşme 32/48 idi; eşik 44/48."""
    if not ayarlar.YZ_FILIGRAN or min(img.size) < 256:
        return None
    try:
        import cv2
        import numpy as np
        from imwatermark import WatermarkDecoder
    except ImportError:
        return None
    bgr = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
    for ad, bitler, esik in (("Stable Diffusion XL", SDXL_BITLERI, 44),
                             ("Stable Diffusion 1.x", SD1_BITLERI, int(len(SD1_BITLERI) * 0.9))):
        okunan = WatermarkDecoder("bits", len(bitler)).decode(bgr, "dwtDct")
        if sum(int(a) == b for a, b in zip(okunan, bitler)) >= esik:
            return ad
    return None


def _trustmark_model():
    global _trustmark, _trustmark_hatasi
    if not ayarlar.YZ_FILIGRAN:
        return None
    with _kilit:
        if _trustmark is None and _trustmark_hatasi is None:
            try:
                from trustmark import TrustMark
                _trustmark = TrustMark(verbose=False, model_type="P", loadRemover=False)
            except Exception as e:
                _trustmark_hatasi = str(e)
                log.warning("TrustMark yüklenemedi: %s", e)
        return _trustmark


def _trustmark_kimligi(img):
    """Adobe TrustMark (P) filigranı varsa kimliğini (onaltılık) döner. İki boyutta okunur: gürültü bazen tek
    okumada geçerli kod gibi görünür (200 gerçek fotoğrafta 4), iki okumada aynı çıkmaz (0)."""
    tm = _trustmark_model()
    if tm is None:
        return None
    with _kilit:
        k1, var1, sema = tm.decode(img, MODE="binary")
        if not var1:
            return None
        k2, var2, _ = tm.decode(img.resize((max(1, int(img.width * 0.85)), max(1, int(img.height * 0.85)))),
                                MODE="binary")
    if not var2 or k1 != k2:
        return None
    return {"kimlik": f"{int(k1, 2):x}" if k1 and set(k1) <= {"0", "1"} else str(k1), "sema": sema}


def filigran_hazir():
    return _trustmark_model() is not None


def _model():
    global _siniflandirici, _model_hatasi
    if not ayarlar.YZ_MODEL:
        return None
    with _kilit:
        if _siniflandirici is None and _model_hatasi is None:
            try:
                from transformers import pipeline
                _siniflandirici = pipeline("image-classification", model=ayarlar.YZ_MODEL, device=-1)
                log.info("Yapay zekâ fotoğraf modeli yüklendi: %s", ayarlar.YZ_MODEL)
            except Exception as e:
                _model_hatasi = str(e)
                log.warning("Yapay zekâ fotoğraf modeli yüklenemedi (%s): %s", ayarlar.YZ_MODEL, e)
        return _siniflandirici


def model_hazir():
    return _model() is not None


def _model_skoru(img):
    m = _model()
    if m is None:
        return None
    with _kilit:
        sonuc = m(img, top_k=None)
    for s in sonuc:
        if s["label"].lower() in ("ai", "artificial", "fake", "generated", "ai_generated"):
            return round(float(s["score"]), 3)
    return None


def kontrol(veri, mime):
    """Döner: {"karar": "yapay" | "supheli" | "temiz",
               "kanit": "c2pa" | "meta" | "filigran" | "model" | None,
               "skor": 0-1 | None, "uretici": str | None, "filigran": {...} | None, "aciklama": str}"""
    c = _c2pa_kontrol(veri, mime)
    uretici = f" ({c['uretici']})" if c and c["uretici"] else ""
    if c and c["tur"] == "yapay":
        return {"karar": "yapay", "kanit": "c2pa", "skor": None, "uretici": c["uretici"],
                "aciklama": f"Görselin içerik kimliği (C2PA) yapay zekâ ile üretildiğini söylüyor{uretici}."}
    m = _meta_kontrol(veri)
    if m["tur"] == "yapay":
        return {"karar": "yapay", "kanit": "meta", "skor": None, "uretici": m["iz"],
                "aciklama": f"Görselin meta verisinde yapay zekâ aracı izi var: {m['iz']}."}
    img = None
    try:
        from PIL import Image
        with Image.open(io.BytesIO(veri)) as ham:
            img = ham.convert("RGB")
    except Exception:
        log.info("Görsel açılamadı; filigran ve model kontrolü atlandı")
    sd = None
    if img is not None:
        try:
            sd = _sd_filigrani(img)
        except Exception:
            log.exception("Stable Diffusion filigran kontrolü çalışmadı")
    if sd:
        return {"karar": "yapay", "kanit": "filigran", "skor": None, "uretici": sd, "filigran": {"tur": sd},
                "aciklama": f"Görselde {sd} üreticisinin görünmez filigranı var."}
    if (c and c["tur"] == "bilgisayar") or m["tur"] == "bilgisayar":
        return {"karar": "supheli", "kanit": "c2pa" if c and c["tur"] else "meta", "skor": None,
                "uretici": c["uretici"] if c else None,
                "aciklama": "Görselin köken bilgisi kamera fotoğrafı değil, bilgisayarla üretilmiş görüntü diyor "
                            f"(yapay zekâ değil){uretici}; insan incelemesi gerekli."}
    tm = None
    if img is not None and not c:  # C2PA imzası duruyorsa filigran yeni bilgi vermez
        try:
            tm = _trustmark_kimligi(img)
        except Exception:
            log.exception("TrustMark kontrolü çalışmadı")
    if tm:
        return {"karar": "supheli", "kanit": "filigran", "skor": None, "uretici": None,
                "filigran": {"tur": "Adobe TrustMark", **tm},
                "aciklama": "Görselin içerik kimliği (C2PA) silinmiş ama kalıcı görünmez filigranı (TrustMark) duruyor. "
                            "Görsel bir üretim/düzenleme aracından geçmiş olabilir; köken kontrolü için insan "
                            "incelemesi gerekli."}
    skor = None
    try:
        skor = _model_skoru(img) if img is not None else None
    except Exception:
        log.exception("Yapay zekâ modeli çalışmadı")
    if skor is not None and skor >= ayarlar.YZ_ESIK:
        return {"karar": "supheli", "kanit": "model", "skor": skor, "uretici": None,
                "aciklama": f"Model görseli %{skor * 100:.0f} olasılıkla yapay zekâ üretimi sayıyor; "
                            "kesin değil, insan incelemesi gerekli."}
    kimlik = " Görselin içerik kimliği (C2PA) var ve yapay zekâ üretimi demiyor." if c else ""
    return {"karar": "temiz", "kanit": None, "skor": skor, "uretici": c["uretici"] if c else None,
            "aciklama": "Yapay zekâ izi bulunmadı." + kimlik}
