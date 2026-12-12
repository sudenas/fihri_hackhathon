"""Adım 2b - Çukur tadilat ve şiddet karar kuralı + birim yönlendirme.

Model çukur sınıfını verir; kutu alanının görüntü alanına oranı ile doğrulanır.
İki kaynak çelişirse (fark >= 1 seviye) güvenlik için DAHA AĞIR olan seçilir.
Eşikler configs/sources.yaml > pothole_rule ile aynıdır (etiketleme bu eşiklerle yapıldı).
"""
CLASSES = ["cukur_yuzeysel", "cukur_orta", "cukur_derin_cokme",
           "su_arizasi", "elektrik_arizasi", "kaldirim_tabela_hasari"]

TALIMAT = {
    "cukur_yuzeysel": "Soğuk Asfalt Yaması",
    "cukur_orta": "Sıcak Asfalt Kesme ve Silindir Sıkıştırma",
    "cukur_derin_cokme": "Zemin Etüdü / Altyapı Kontrolü + Sıcak Asfalt",
    "tikali_mazgal": "Mazgal Izgarası ve Bağlantı Hattı Temizliği (vidanjör / kanal açma)",
}
BIRIM = {
    "cukur_yuzeysel": "Fen İşleri Müdürlüğü",
    "cukur_orta": "Fen İşleri Müdürlüğü",
    "cukur_derin_cokme": "Fen İşleri Müdürlüğü",
    "kaldirim_tabela_hasari": "Fen İşleri Müdürlüğü",
    "su_arizasi": "Su ve Kanalizasyon İdaresi",
    "elektrik_arizasi": "Elektrik / Aydınlatma Birimi",
    "tikali_mazgal": "Su ve Kanalizasyon İdaresi",
}
# Hasar şiddeti puanı (öncelik skorunun 40 puanlık bileşeni, Adım 4)
SIDDET = {"cukur_yuzeysel": 15, "cukur_orta": 25, "cukur_derin_cokme": 38,
          "su_arizasi": 34, "elektrik_arizasi": 40, "kaldirim_tabela_hasari": 18,
          "tikali_mazgal": 22}
ANINDA_BILDIRIM = {"elektrik_arizasi", "cukur_derin_cokme"}
# Vatandaşın formda seçtiği sınıflar: YOLO'da YOK (CLASSES'a eklenmez, model yeniden eğitilmedi).
# Fotoğraf yalnızca kanıttır; sınıf vatandaşın seçiminden gelir. Sel uyarısı listesi bunlardan gelir.
VATANDAS_SINIFLARI = ("tikali_mazgal",)

R_ORTA, R_DERIN = 0.010, 0.045


def alan_sinifi(oran):
    return 0 if oran < R_ORTA else (1 if oran < R_DERIN else 2)


def vatandas_karari(ad):
    """Vatandaşın seçtiği sınıf için karar (YOLO yok): güven, kutu ve alan oranı None."""
    if ad not in VATANDAS_SINIFLARI:
        raise ValueError(f"Vatandaş sınıfı değil: {ad}")
    return {"sinif": ad, "guven": None, "bbox_xyxy": None, "alan_orani": None, "dogrulama": "vatandas_secimi",
            "tadilat_talimati": TALIMAT[ad], "birim": BIRIM[ad], "hasar_siddeti_puani": SIDDET[ad],
            "aninda_bildirim": ad in ANINDA_BILDIRIM}


def karar(sinif_id, guven, xyxy, img_w, img_h):
    x1, y1, x2, y2 = xyxy
    oran = max(0.0, (x2 - x1) * (y2 - y1)) / float(img_w * img_h)
    ad = CLASSES[sinif_id]
    out = {"sinif": ad, "guven": round(float(guven), 3),
           "bbox_xyxy": [round(float(v), 1) for v in xyxy], "alan_orani": round(oran, 4)}
    if sinif_id <= 2:
        a = alan_sinifi(oran)
        if a == sinif_id:
            out["dogrulama"] = "uyumlu"
        else:
            out["dogrulama"] = f"uyumsuz (model={ad}, alan={CLASSES[a]})"
            if a > sinif_id:  # alan daha ağır diyorsa ağır olanı al
                ad = CLASSES[a]
                out["sinif"] = ad
        out["tadilat_talimati"] = TALIMAT[ad]
    out["birim"] = BIRIM[ad]
    out["hasar_siddeti_puani"] = SIDDET[ad]
    out["aninda_bildirim"] = ad in ANINDA_BILDIRIM
    return out
