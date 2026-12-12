"""Kural katmanı: Türkçe risk ifadeleri sözlüğü, bağlam, metin kategorisi.

aciliyet.py bunu iki iş için kullanır:
  1) "risk_ifadeleri" alanı: panelde gösterilen, açıklanabilir ifadeler
  2) Yedek: eğitilmiş BERTurk modeli yüklenemezse puanı tek başına bu katman verir
"""
from __future__ import annotations

import re

# --------------------------------------------------------------- metin normalize
_TR_MAP = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def normalize(s: str) -> str:
    """Türkçe küçük harf + ASCII'ye katlama: 'KIVILCIM', 'kıvılcım', 'kivilcim' aynı olur."""
    s = (s or "").replace("I", "ı").replace("İ", "i").lower()
    s = s.translate(_TR_MAP)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# --------------------------------------------------------------- risk sözlüğü
# (ifade, puan). İfadeler kök hâlinde; "patla" -> patladı/patlamış/patlak hepsini yakalar.
# Puan = o tehlikenin tek başına 0-15 ölçeğindeki aciliyeti.
TEHLIKE = [
    # hayati / anında müdahale
    ("gaz kokusu", 15), ("gaz kacag", 15), ("yangin", 15), ("elektrik carp", 15),
    ("yarali", 15), ("can kayb", 15), ("hayatini kaybet", 15), ("olebilir", 12), ("olum$", 14),
    ("kivilcim", 14), ("ark yap", 14), ("duman", 13), ("direk devril", 14),
    ("direk yikil", 14), ("tel kop", 13), ("kablo kop", 13), ("kopuk kablo", 13),
    ("acik kablo", 13), ("yerde kablo", 13), ("sarkan kablo", 12), ("cikik kablo", 12), ("sarkiyor", 11), ("sarkmis", 11), ("sarkan", 11),
    ("arac batti", 13), ("araba batti", 13), ("araba dustu", 13), ("arac dustu", 13),
    ("cokme", 12), ("cokmus", 12), ("gocuk", 12), ("obruk", 13), ("yol coktu", 13),
    ("su fiskir", 12), ("boru patla", 12), ("patlak boru", 12), ("su basti", 12),
    ("sel$", 12), ("kaza", 11), ("dustu", 10), ("dusuyor", 10),
    # ciddi
    ("direk egil", 11), ("egilmis", 7), ("egik", 6), ("trafo", 10), ("su taskin", 10), ("tasiyor", 8),
    ("rogar kapagi yok", 12), ("rogar acik", 11), ("kapak yok", 10), ("logar", 8),
    ("derin", 8), ("buyuk cukur", 8), ("lastik patla", 9), ("jant", 8),
    ("su kacag", 7), ("kacak", 7), ("akiyor", 6), ("tikali", 6), ("tikanmis", 6),
    ("lamba yanmiyor", 6), ("aydinlatma yok", 6), ("karanlik", 5),
    # hafif
    ("cukur", 6), ("kirik kaldirim", 5), ("kaldirim kirik", 5), ("tabela egil", 5),
    ("tabela yikil", 8), ("levha", 4), ("catlak", 4), ("bozuk", 4),
]

# Hafifletici ifadeler: tehlikeyi küçülten sözcükler (bağlam yoksa puandan düşülür)
HAFIFLETICI = [("kucuk", 3), ("ufak", 3), ("hafif", 2), ("biraz", 2), ("acil degil", 4),
               ("bilginize", 1)]

# Bağlam: tehlikeyi büyüten durumlar (puana eklenir)
BAGLAM = [
    ("okul onu", 3), ("okul", 2), ("hastane", 3), ("cocuk", 2), ("yasli", 2),
    ("engelli", 2), ("ana yol", 1), ("cadde", 1), ("kavsak", 1), ("otoyol", 2),
    ("gece$", 1), ("gecele", 1), ("yagmur", 1), ("surekli", 1), ("gunlerdir", 1), ("haftalardir", 1),
    ("acil$", 2), ("acilen", 2), ("tehlike", 2),
]

# Metnin hangi arıza türünden bahsettiği (çelişki kontrolü için)
KATEGORI = {
    "cukur": ["cukur", "cokme", "cokmus", "gocuk", "obruk", "asfalt", "yol bozuk",
              "batti", "lastik", "jant"],
    "su": ["su$", "suyu$", "suyun$", "sular", "boru", "kacak", "fiskir", "rogar", "logar", "mazgal",
           "kanalizasyon", "lagim", "tasiyor", "taskin", "su basti", "sel"],
    "elektrik": ["kivilcim", "kablo", "tel$", "teller", "direk", "elektrik", "trafo", "lamba",
                 "aydinlatma", "ark$", "ark yap", "sokak lambasi", "izolator"],
    "kaldirim_tabela": ["kaldirim", "tabela", "levha", "bordur", "trafik isareti",
                        "korkuluk", "bariyer"],
}
YOLO_KATEGORI = {
    "cukur_yuzeysel": "cukur", "cukur_orta": "cukur", "cukur_derin_cokme": "cukur",
    "su_arizasi": "su", "elektrik_arizasi": "elektrik",
    "kaldirim_tabela_hasari": "kaldirim_tabela",
}
YOLO_SIRA = list(YOLO_KATEGORI)  # sınıf id -> ad (yalnız YOLO'nun 6 sınıfı)
# Vatandaşın formda seçtiği sınıf (YOLO'da yok, id'si yok): metin "su" kategorisiyle uyumlu sayılır
YOLO_KATEGORI["tikali_mazgal"] = "su"
KATEGORI_AD = {"cukur": "yol çukuru/çökme", "su": "su arızası",
               "elektrik": "elektrik arızası", "kaldirim_tabela": "kaldırım/tabela hasarı"}

# Açıklama boşsa fotoğraftaki arızaya göre taban aciliyet
VARSAYILAN = {"cukur_yuzeysel": 3, "cukur_orta": 5, "cukur_derin_cokme": 8,
              "su_arizasi": 6, "elektrik_arizasi": 8, "kaldirim_tabela_hasari": 3, "tikali_mazgal": 5}


def tokenlar(metin: str):
    """Orijinal kelimeler ve normalize hâlleri (aynı uzunlukta iki liste)."""
    orj = re.findall(r"\w+", metin or "")
    return orj, [normalize(w) for w in orj]


def _eslesme(ifade: str, tok: list[str]) -> int:
    """İfade kelime başlarıyla eşleşirse başlangıç indeksini, yoksa -1 döner.
    'kablo kop' -> 'kablolar kopmuş' eşleşir; 'gece$' yalnız tam 'gece' kelimesi."""
    parca = ifade.split()
    for i in range(len(tok) - len(parca) + 1):
        if all((tok[i + j] == p[:-1]) if p.endswith("$") else tok[i + j].startswith(p)
               for j, p in enumerate(parca)):
            return i
    return -1


def _bul(tok, orj, sozluk):
    """Metinde geçen ifadeler: [(okunur_ifade, puan)]. Bir kelime tek ifadede sayılır."""
    bulunan, kullanilan = [], set()
    for ifade, puan in sorted(sozluk, key=lambda x: -len(x[0])):
        i = _eslesme(ifade, tok)
        n = len(ifade.split())
        if i < 0 or kullanilan & set(range(i, i + n)):
            continue
        kullanilan |= set(range(i, i + n))
        bulunan.append((" ".join(orj[i:i + n]).replace("I", "ı").replace("İ", "i").lower(), puan))
    return bulunan


def metin_kategorileri(tok) -> dict[str, int]:
    sayim = {}
    for kat, kelimeler in KATEGORI.items():
        n = sum(1 for k in kelimeler if _eslesme(k, tok) >= 0)
        if n:
            sayim[kat] = n
    return sayim


def _yolo_adi(yolo_sinif):
    if yolo_sinif is None or yolo_sinif == "":
        return None
    if isinstance(yolo_sinif, int) or (isinstance(yolo_sinif, str) and yolo_sinif.isdigit()):
        i = int(yolo_sinif)
        return YOLO_SIRA[i] if 0 <= i < len(YOLO_SIRA) else None
    return yolo_sinif if yolo_sinif in YOLO_KATEGORI else None


def kural_puani(tok, orj, yolo):
    """(puan 0-15, tehlike ifadeleri, bağlam ifadeleri)"""
    tehlikeler = _bul(tok, orj, TEHLIKE)
    baglamlar = _bul(tok, orj, BAGLAM)
    baglam_ek = min(4, sum(p for _, p in baglamlar))
    if tehlikeler:
        puanlar = sorted((p for _, p in tehlikeler), reverse=True)
        puan = puanlar[0] + min(2, sum(1 for p in puanlar[1:] if p >= 8)) + baglam_ek
        if not baglamlar:
            puan -= min(4, sum(p for _, p in _bul(tok, orj, HAFIFLETICI)))
    else:
        puan = VARSAYILAN.get(yolo, 4) + baglam_ek
    return int(max(0, min(15, round(puan)))), tehlikeler, baglamlar
