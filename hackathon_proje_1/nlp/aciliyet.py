"""Kişi 2 (Ahmet) - Aciliyet analizi + metin-görüntü çelişkisi.

Backend (backend/app/moduller.py) bu fonksiyonu otomatik bulur:

    aciliyet(aciklama, yolo_sinif) -> {
        "aciliyet_puani": 0-15,          # öncelik skorunun 15 puanlık payı
        "risk_ifadeleri": [...],         # panelde gösterilen açıklanabilir ifadeler
        "celiski": bool,                 # metin fotoğrafla uyuşmuyor mu
        "celiski_aciklama": str,
        "seviye": "dusuk|orta|yuksek",
        "metin_kategorisi": "cukur|su|elektrik|kaldirim_tabela|None",
        "kaynak": "berturk" | "kural",
    }

Yöntem
  1) Eğitilmiş BERTurk (dbmdz/bert-base-turkish-cased, ince ayarlı). Tek modelde iki baş:
     aciliyet (düşük/orta/yüksek) + kategori. Eğitim: nlp/egitim/aciliyet_egitim.ipynb.
     Puan = olasılıkların ağırlıklı ortalaması (düşük=2, orta=8, yüksek=14).
  2) Kural katmanı (kurallar.py): risk ifadelerini çıkarır ve güvenlik tabanı koyar:
     hayati ifade (yangın, gaz, elektrik çarpması, yaralı...) -> en az 13,
     ciddi ifade (duman, kablo kopmuş, kıvılcım...) -> en az 11.
     Metin arıza hakkında hiçbir şey söylemiyorsa ("lütfen ilgilenin") puan fotoğraftaki
     arıza türüne göre tabandan başlar. Tamamı büyük harfli metin modele küçültülerek verilir.
  Model klasörü yoksa ya da yüklenemezse sistem çökmez, yalnız kural katmanıyla çalışır.

Model klasörü: models/aciliyet_berturk/  (Drive: hackathon_proje_1/models/aciliyet_berturk)
Başka yer için .env:  ACILIYET_MODEL_YOLU=...    Modeli kapatmak için: ACILIYET_BERT=0
"""
from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path

try:
    from . import kurallar as K
except ImportError:  # doğrudan "python aciliyet.py" ile çalıştırılırsa
    import kurallar as K

log = logging.getLogger("aciliyet")

KOK = Path(__file__).resolve().parents[1]           # hackathon_proje_1/
_yol = Path(os.getenv("ACILIYET_MODEL_YOLU", "models/aciliyet_berturk"))
MODEL_KLASORU = _yol if _yol.is_absolute() else KOK / _yol

HAYATI_TABAN = 13          # hayati ifade (kural puanı 15: yangın, gaz, yaralı...) varsa en az bu
CIDDI_TABAN = 11           # ciddi tehlike ifadesi (kural puanı 13-14: duman, kablo kopmuş...) varsa en az bu
KATEGORI_ESIK = 0.80       # model kategori tahminine güvenmek için en düşük olasılık
YALNIZ_MODEL_ESIK = 0.95   # metinde anahtar kelime yokken model kategorisine güvenme eşiği

_model = None
_yuklendi = False
_kilit = threading.Lock()


# --------------------------------------------------------------- model
def _yukle():
    """Modeli bir kez yükler. Olmazsa None (kural moduna düşülür)."""
    global _model, _yuklendi
    with _kilit:
        if _yuklendi:
            return _model
        _yuklendi = True
        if os.getenv("ACILIYET_BERT", "1") == "0":
            log.info("Aciliyet: model kapalı (ACILIYET_BERT=0), kural modu.")
            return None
        if not (MODEL_KLASORU / "baslar.pt").exists():
            log.warning("Aciliyet modeli bulunamadı (%s). Drive'dan indirip bu klasöre koyun. "
                        "Şimdilik kural modu.", MODEL_KLASORU)
            return None
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer

            et = json.loads((MODEL_KLASORU / "etiketler.json").read_text(encoding="utf-8"))
            tok = AutoTokenizer.from_pretrained(MODEL_KLASORU)
            govde = AutoModel.from_pretrained(MODEL_KLASORU).eval()
            h = govde.config.hidden_size
            bas_acil = torch.nn.Linear(h, len(et["aciliyet"]))
            bas_kat = torch.nn.Linear(h, len(et["kategori"]))
            b = torch.load(MODEL_KLASORU / "baslar.pt", map_location="cpu")
            bas_acil.load_state_dict(b["bas_acil"])
            bas_kat.load_state_dict(b["bas_kat"])
            _model = {"tok": tok, "govde": govde, "bas_acil": bas_acil.eval(), "bas_kat": bas_kat.eval(),
                      "et": et, "torch": torch}
            log.info("Aciliyet: BERTurk modeli yüklendi (%s).", MODEL_KLASORU)
        except Exception:
            log.exception("Aciliyet modeli yüklenemedi; kural modu kullanılacak.")
            _model = None
        return _model


def _model_metni(s: str) -> str:
    """TAMAMI BÜYÜK HARF yazılmış metni cümle düzenine çevirir (model büyük harfli metinde zayıf)."""
    harf = [c for c in s if c.isalpha()]
    if harf and sum(c.isupper() for c in harf) / len(harf) > 0.7:
        s = s.replace("I", "ı").replace("İ", "i").lower()
        s = s[:1].replace("i", "İ").upper() + s[1:]
    return s


def model_tahmini(aciklama: str):
    """{'puan', 'seviye', 'olasiliklar', 'kategori', 'kategori_guven'} ya da model yoksa None."""
    m = _yukle()
    if m is None or not aciklama.strip():
        return None
    aciklama = _model_metni(aciklama)
    torch, et = m["torch"], m["et"]
    with _kilit, torch.no_grad():
        k = m["tok"]([aciklama], truncation=True, max_length=et.get("max_uzunluk", 96), return_tensors="pt")
        cls = m["govde"](**k).last_hidden_state[:, 0]
        pa = torch.softmax(m["bas_acil"](cls), -1)[0].tolist()
        pk = torch.softmax(m["bas_kat"](cls), -1)[0].tolist()
    merkez = et.get("puan_merkezleri", [2.0, 8.0, 14.0])
    i_a, i_k = max(range(len(pa)), key=pa.__getitem__), max(range(len(pk)), key=pk.__getitem__)
    return {"puan": sum(p * c for p, c in zip(pa, merkez)), "seviye": et["aciliyet"][i_a],
            "olasiliklar": {s: round(p, 3) for s, p in zip(et["aciliyet"], pa)},
            "kategori": et["kategori"][i_k], "kategori_guven": pk[i_k]}


def _seviye(puan):
    return "yuksek" if puan >= 11 else ("orta" if puan >= 6 else "dusuk")


# --------------------------------------------------------------- ana fonksiyon
def aciliyet(aciklama: str, yolo_sinif=None) -> dict:
    """aciklama: vatandaş metni; yolo_sinif: YOLO ana tespiti (ad, id) ya da None."""
    aciklama = (aciklama or "").strip()
    orj, tok = K.tokenlar(aciklama)
    yolo = K._yolo_adi(yolo_sinif)

    kural, tehlikeler, baglamlar = K.kural_puani(tok, orj, yolo)
    mt = model_tahmini(aciklama)

    kw = K.metin_kategorileri(tok)
    if mt is not None:
        puan = mt["puan"]
        en_buyuk = max((p for _, p in tehlikeler), default=0)
        if en_buyuk >= 15:                               # güvenlik tabanı
            puan = max(puan, HAYATI_TABAN)
        elif en_buyuk >= 13:
            puan = max(puan, CIDDI_TABAN)
        if not tehlikeler and not kw:                    # metin arıza hakkında bilgi vermiyor
            puan = max(puan, K.VARSAYILAN.get(yolo, 0))  # -> fotoğraftaki arızaya göre taban
        kaynak = "berturk"
    else:
        puan, kaynak = kural, "kural"
    puan = int(max(0, min(15, round(puan))))
    seviye = _seviye(puan)

    # Metnin kategorisi: anahtar kelime + model birlikte karar verir
    metin_kat = None
    if mt is not None and mt["kategori_guven"] >= KATEGORI_ESIK and (not kw or mt["kategori"] in kw):
        if kw or mt["kategori_guven"] >= YALNIZ_MODEL_ESIK:
            metin_kat = mt["kategori"]
    if metin_kat is None and kw:
        metin_kat = max(kw, key=kw.get)

    celiski, neden = False, ""
    yolo_kat = K.YOLO_KATEGORI.get(yolo) if yolo else None
    if metin_kat:
        if yolo_kat is None:
            celiski = True
            neden = (f"Açıklama {K.KATEGORI_AD[metin_kat]} bildiriyor ama fotoğrafta arıza "
                     f"tespit edilmedi. İnceleme gerekli.")
        elif metin_kat != yolo_kat and yolo_kat not in kw:
            celiski = True
            neden = (f"Açıklama {K.KATEGORI_AD[metin_kat]} bildiriyor, fotoğrafta "
                     f"{K.KATEGORI_AD[yolo_kat]} görüldü. İnceleme gerekli.")

    sonuc = {
        "aciliyet_puani": puan,
        "risk_ifadeleri": [i for i, _ in tehlikeler + baglamlar],
        "celiski": celiski,
        "celiski_aciklama": neden,
        "seviye": seviye,
        "metin_kategorisi": metin_kat,
        "kaynak": kaynak,
    }
    if mt is not None:
        sonuc["model_olasiliklari"] = mt["olasiliklar"]
    return sonuc


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    metin = " ".join(sys.argv[1:-1]) if len(sys.argv) > 2 else "Okul önünde kablo kopmuş, kıvılcım çıkıyor"
    sinif = sys.argv[-1] if len(sys.argv) > 2 else "elektrik_arizasi"
    print(json.dumps(aciliyet(metin, sinif), ensure_ascii=False, indent=2))
