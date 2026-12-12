"""Göreli derinlik + kabaca malzeme tahmini (Depth Anything V2, eğitim yok).

Yöntem:
1. Depth Anything V2 tüm fotoğraf için bir "ters derinlik" haritası verir
   (büyük değer = kameraya yakın). Mutlak ölçek YOKTUR.
2. Her çukur kutusunun çevresinde bir halka alınır (kutu %40 büyütülür, kutu çıkarılır).
   Yol yüzeyi perspektif yüzünden eğimli göründüğü için halkaya bir düzlem
   (ikinci dereceden yüzey) oturtulur; bu düzlem "çukur olmasaydı yol yüzeyi" tahminidir.
3. Kutunun iç bölgesinde (orta %70) yüzeyin tahmini ile gerçek değer arasındaki
   fark = çukurun yüzeyden ne kadar "uzakta" (derinde) olduğu.
4. Fark, halkadaki yüzey gürültüsüne (std) bölünür -> z_skoru (ölçekten bağımsız).
   Not: tek kameralı model birkaç cm'lik çukuru zayıf görür; z_skoru "çökme belirginliği"dir.

Malzeme tahmini KABACADIR: fotoğraf karesinin yerde ~3 m x 2,25 m alanı kapsadığı
(ayakta çekilmiş telefon fotoğrafı) varsayılır. Üretimde AR/LiDAR ile gerçek ölçüme geçilir.
"""
import logging

import numpy as np

from . import ayarlar

log = logging.getLogger("derinlik")

# z-skoru eşikleri: iç bölgenin, çevredeki yol yüzeyinin gürültüsüne göre kaç std çökük olduğu.
# 4 örnek çukur fotoğrafında çukurlar 1,5-5 arası, çukur olmayan kutular ~0 çıktı. Demo fotoğraflarıyla ayarlanmalı.
ESIK_ORTA, ESIK_DERIN = 1.5, 3.5
KARE_ALANI_M2 = 3.0 * 2.25          # fotoğraf karesinin yerdeki varsayılan alanı
DERINLIK_CM = {"yuzeysel": 3, "orta": 6, "derin": 12}
ASFALT_YOGUNLUK = 2300               # kg/m3, sıkıştırılmış asfalt
FIRE = 1.15                          # %15 fire / taşma payı

_pipe = None
_hata = None


def _model():
    global _pipe, _hata
    if _pipe is None and _hata is None:
        try:
            from transformers import pipeline
            log.info("Derinlik modeli yükleniyor: %s", ayarlar.DERINLIK_MODELI)
            _pipe = pipeline("depth-estimation", model=ayarlar.DERINLIK_MODELI, device=-1)
        except Exception as e:  # internet yok, paket yok vb. -> derinliksiz devam
            _hata = str(e)
            log.warning("Derinlik modeli yüklenemedi, derinliksiz devam: %s", e)
    return _pipe


def harita(pil_img):
    """Fotoğraf boyutunda ters-derinlik haritası (float32) ya da None."""
    if not ayarlar.DERINLIK_AKTIF or _model() is None:
        return None
    out = _pipe(pil_img)
    d = out["predicted_depth"]
    d = d.squeeze().cpu().numpy().astype(np.float32)
    if d.shape != (pil_img.height, pil_img.width):
        import cv2
        d = cv2.resize(d, (pil_img.width, pil_img.height), interpolation=cv2.INTER_LINEAR)
    return d


def _seviye(g):
    return "yuzeysel" if g < ESIK_ORTA else ("orta" if g < ESIK_DERIN else "derin")


def cukur_derinligi(dmap, xyxy, alan_orani):
    """Bir kutu için {goreli, z_skoru, seviye, tahmini_derinlik_cm, alan_m2, malzeme_kg, not}."""
    if dmap is None:
        return None
    H, W = dmap.shape
    x1, y1, x2, y2 = [float(v) for v in xyxy]
    bw, bh = x2 - x1, y2 - y1
    if bw < 8 or bh < 8:
        return None
    # halka: kutu her yönde %30 büyütülür, kutunun kendisi çıkarılır
    ex, ey = bw * 0.3, bh * 0.3
    X1, Y1 = int(max(0, x1 - ex)), int(max(0, y1 - ey))
    X2, Y2 = int(min(W, x2 + ex)), int(min(H, y2 + ey))
    yy, xx = np.mgrid[Y1:Y2, X1:X2]
    bolge = dmap[Y1:Y2, X1:X2].astype(np.float64)
    halka = ~((xx >= x1) & (xx < x2) & (yy >= y1) & (yy < y2))
    ic = (xx >= x1 + bw * .15) & (xx < x2 - bw * .15) & (yy >= y1 + bh * .15) & (yy < y2 - bh * .15)
    if halka.sum() < 50 or ic.sum() < 20:
        return None

    def tasarim(m):  # perspektifli yol yüzeyi için ikinci dereceden yüzey
        x, y = xx[m].astype(np.float64), yy[m].astype(np.float64)
        return np.stack([x, y, x * y, y * y, np.ones_like(x)], 1)

    k, *_ = np.linalg.lstsq(tasarim(halka), bolge[halka], rcond=None)
    halka_artik = bolge[halka] - tasarim(halka) @ k
    fark = tasarim(ic) @ k - bolge[ic]          # pozitif = beklenen yüzeyden uzak = çökük
    z = float(np.median(fark) / (halka_artik.std() + 1e-6))
    sev = _seviye(z)

    alan_m2 = alan_orani * KARE_ALANI_M2
    cm = DERINLIK_CM[sev]
    kg = alan_m2 * (cm / 100) * ASFALT_YOGUNLUK * FIRE
    return {"goreli": round(float(np.clip(z / 6, 0, 1)), 3), "z_skoru": round(z, 2), "seviye": sev,
            "tahmini_derinlik_cm": cm, "alan_m2": round(alan_m2, 2), "malzeme_kg": int(round(kg)),
            "not": "Göreli derinlik (tek kamera); cm ve kg varsayımla kabaca hesaplandı."}
