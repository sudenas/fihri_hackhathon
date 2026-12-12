"""Fotoğraf ilgililiği kontrolü: fotoğrafta yol / kaldırım / su / elektrik / mazgal gibi bir altyapı var mı?

YOLO yalnızca kendi 6 sınıfını bilir; afiş, ekran görüntüsü, selfie gibi ilgisiz bir fotoğrafta da en yakın
sınıfı (ör. afişi "tabela hasarı") bulabilir. Bu kontrol YOLO'dan önce, CLIP ile sıfır atışlı (zero-shot)
sınıflandırma yapar: fotoğrafı "altyapı" ve "ilgisiz" betimleriyle karşılaştırır, altyapı betimlerinin toplam
olasılığını döndürür.

Deneme (Wikimedia Commons + yüklenen ihbarlar, 64 fotoğraf): çukur, elektrik direği, sokak lambası, su borusu
patlağı, sel, mazgal, rögar, tabela, kaldırım fotoğrafları 0.55-1.00 (çoğu > 0.95); afiş, ekran görüntüsü,
belge, kedi, yemek, selfie, oda, araba içi < 0.37 (çoğu < 0.10); doğa manzarası 0.40-0.56.

Karar: olasılık < ILGI_RED ise "ilgisiz" (ihbar kaydedilmez), < ILGI_INCELEME ise "belirsiz" (insan incelemesi),
değilse "ilgili". Model yüklenemezse kontrol atlanır (None) ve ihbar normal akışla devam eder.
"""
import logging
import threading

from . import ayarlar

log = logging.getLogger("ilgi_kontrol")

ILGILI = [
    "a photo of a road with a pothole",
    "a photo of a damaged asphalt street",
    "a photo of a broken sidewalk or curb",
    "a photo of a damaged street sign or traffic sign outdoors",
    "a photo of a water leak or flooded street",
    "a photo of a clogged storm drain or manhole",
    "a photo of an electric pole, street light or power cable outdoors",
    "a photo of a street or road outdoors",
]
ILGISIZ = [
    "a poster with text",
    "a screenshot of a phone or computer screen",
    "a document or printed page with text",
    "a selfie or portrait of a person",
    "a photo of food",
    "a photo of an indoor room",
    "a photo of an animal",
    "a drawing, cartoon or illustration",
    "a meme",
    "a photo of a product",
    "a photo of a car interior",
    "a blank or black image",
]
# En yakın ilgisiz betimin Türkçesi (panelde ve vatandaş mesajında gösterilir)
ILGISIZ_TR = {
    "a poster with text": "yazılı bir afiş",
    "a screenshot of a phone or computer screen": "ekran görüntüsü",
    "a document or printed page with text": "belge / yazılı sayfa",
    "a selfie or portrait of a person": "kişi fotoğrafı",
    "a photo of food": "yemek fotoğrafı",
    "a photo of an indoor room": "kapalı mekân",
    "a photo of an animal": "hayvan fotoğrafı",
    "a drawing, cartoon or illustration": "çizim / illüstrasyon",
    "a meme": "caps / mizah görseli",
    "a photo of a product": "ürün fotoğrafı",
    "a photo of a car interior": "araç içi",
    "a blank or black image": "boş / karanlık görsel",
}

_kilit = threading.Lock()
_model = None
_islemci = None
_metin = None
_hata = None


def _yukle():
    global _model, _islemci, _metin, _hata
    if not ayarlar.ILGI_MODEL:
        return None
    with _kilit:
        if _model is None and _hata is None:
            try:
                import torch
                from transformers import CLIPModel, CLIPProcessor
                m = CLIPModel.from_pretrained(ayarlar.ILGI_MODEL).eval()
                p = CLIPProcessor.from_pretrained(ayarlar.ILGI_MODEL)
                with torch.no_grad():
                    t = m.get_text_features(**p(text=ILGILI + ILGISIZ, return_tensors="pt", padding=True))
                t = t if torch.is_tensor(t) else t.pooler_output
                _metin = t / t.norm(dim=-1, keepdim=True)
                _model, _islemci = m, p
                log.info("Fotoğraf ilgililik modeli yüklendi: %s", ayarlar.ILGI_MODEL)
            except Exception as e:
                _hata = str(e)
                log.warning("Fotoğraf ilgililik modeli yüklenemedi (%s): %s", ayarlar.ILGI_MODEL, e)
        return _model


def hazir():
    return _yukle() is not None


def kontrol(yol):
    """Döner: {"karar": "ilgili" | "belirsiz" | "ilgisiz", "olasilik": 0-1, "en_yakin": str, "aciklama": str}
    ya da model yoksa None."""
    if _yukle() is None:
        return None
    import torch
    from PIL import Image

    with Image.open(yol) as im:
        img = im.convert("RGB")
    with _kilit, torch.no_grad():
        f = _model.get_image_features(**_islemci(images=img, return_tensors="pt"))
        f = f if torch.is_tensor(f) else f.pooler_output
        f = f / f.norm(dim=-1, keepdim=True)
        olas = (100 * f @ _metin.T).softmax(-1)[0]
    ilgili = round(float(olas[:len(ILGILI)].sum()), 3)
    en_yakin_ilgisiz = ILGISIZ[int(olas[len(ILGILI):].argmax())]
    tr = ILGISIZ_TR.get(en_yakin_ilgisiz, "ilgisiz bir görsel")
    if ilgili < ayarlar.ILGI_RED:
        karar, aciklama = "ilgisiz", f"Fotoğrafta altyapı görünmüyor (en yakın: {tr}; altyapı olasılığı {ilgili:.2f})."
    elif ilgili < ayarlar.ILGI_INCELEME:
        karar, aciklama = "belirsiz", f"Fotoğrafın altyapıyla ilgisi belirsiz (altyapı olasılığı {ilgili:.2f}; {tr} olabilir)."
    else:
        karar, aciklama = "ilgili", f"Fotoğrafta altyapı görünüyor (olasılık {ilgili:.2f})."
    return {"karar": karar, "olasilik": ilgili, "en_yakin": tr, "aciklama": aciklama}
