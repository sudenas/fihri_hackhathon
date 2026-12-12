"""Adım 8: Karabük merkez demo verisi.

Kullanım: python demo_verisi.py
DİKKAT: ihbarlar ve kumeler tablolarını BOŞALTIR, sonra demo ihbarlarını kaydet_ve_kumele ile yükler.
(kritik_noktalar dokunulmaz; önce osm_kritik_noktalar.py yukle çalışmış olmalı.)

Koordinatlar osm_kritik_noktalar.geojson'daki gerçek hastane/okul/yol konumlarından türetilir.
Senaryodaki vurgular:
  - KBÜ Eğitim Araştırma Hastanesi önünde derin çökme, 3 bildirim -> P1 + bildirim
  - Atatürk Bulvarı'nda 5 bildirimli çukur + 12 m yanında su arızası -> kök neden uyarısı,
    aynı bulvarda arka arkaya arızalar -> DBSCAN yoğun bölge
  - Üç birimden (Fen İşleri, Su ve Kanalizasyon, Elektrik) örnekler
"""
import json
import math
from pathlib import Path

from kumeleme import kaydet_ve_kumele
from veritabani import baglan

GEOJSON = Path(__file__).with_name("osm_kritik_noktalar.geojson")
METRE_ENLEM = 1 / 111_320

# Sınıf -> (hasar_siddeti_puani 0-40, tadilat talimatı, örnek açıklama)
# Puanlar ve talimatlar backend ile aynı olmalı: hackathon_proje_1/scripts/cukur_karar.py (SIDDET, TALIMAT).
# Backend yalnızca çukurlara tadilat talimatı verir.
SINIF_BILGISI = {
    "cukur_yuzeysel": (15, "Soğuk Asfalt Yaması", "Yolda küçük bir çukur var, araçlar sarsılıyor."),
    "cukur_orta": (25, "Sıcak Asfalt Kesme ve Silindir Sıkıştırma",
                   "Çukur giderek büyüyor, araçlar çukura girmemek için şerit değiştiriyor."),
    "cukur_derin_cokme": (38, "Zemin Etüdü / Altyapı Kontrolü + Sıcak Asfalt",
                          "Yolda derin bir çökme oluştu, bir araç lastiği patladı, çok tehlikeli!"),
    "su_arizasi": (34, None, "Yoldan sürekli su akıyor, kaldırıma kadar taşmış."),
    "elektrik_arizasi": (40, None, "Sokak lambası direğinden kablolar sarkıyor, akşam karanlık oluyor."),
    "kaldirim_tabela_hasari": (18, None, "Kaldırım taşları kırılmış, yayalar takılıyor."),
    # Vatandaşın formda seçtiği sınıf (YOLO'da yok); sel uyarısındaki "sağanaktan önce açılacak mazgallar" buradan gelir
    "tikali_mazgal": (22, "Mazgal Izgarası ve Bağlantı Hattı Temizliği (vidanjör / kanal açma)",
                      "Mazgal yaprak ve çöple tıkanmış, yağmur yağınca yolda su birikiyor."),
}
VATANDAS_SINIFLARI = {"tikali_mazgal"}  # güven/kutu yok: fotoğraf yalnızca kanıt
ANINDA_BILDIRIM = {"elektrik_arizasi", "cukur_derin_cokme"}  # cukur_karar.py ile aynı

# Demo çukurlarının derinliği: backend/app/derinlik.py çıktısıyla aynı biçim ve sabitler
# (fotoğraf yok; z-skoru ve alan oranı sınıfa göre temsili değer).
_DERINLIK_ORNEK = {  # sınıf -> (z_skoru, seviye, alan_orani)
    "cukur_yuzeysel": (1.0, "yuzeysel", 0.006),
    "cukur_orta": (2.6, "orta", 0.025),
    "cukur_derin_cokme": (4.8, "derin", 0.07),
}
_DERINLIK_CM = {"yuzeysel": 3, "orta": 6, "derin": 12}


def demo_derinlik(sinif):
    if sinif not in _DERINLIK_ORNEK:
        return None
    z, seviye, oran = _DERINLIK_ORNEK[sinif]
    alan_m2 = oran * 3.0 * 2.25
    cm = _DERINLIK_CM[seviye]
    return {"goreli": round(min(1.0, z / 6), 3), "z_skoru": z, "seviye": seviye, "tahmini_derinlik_cm": cm,
            "alan_m2": round(alan_m2, 2), "malzeme_kg": int(round(alan_m2 * cm / 100 * 2300 * 1.15)),
            "not": "Demo verisi: temsili derinlik."}



def _ozellikler():
    return json.loads(GEOJSON.read_text(encoding="utf-8"))["features"]


def nokta(ad):
    """Adı verilen hastane/okulun (boylam, enlem) koordinatı."""
    for f in _ozellikler():
        if f["properties"]["ad"] == ad and f["geometry"]["type"] == "Point":
            return tuple(f["geometry"]["coordinates"])
    raise KeyError(ad)


def _metre(b1, e1, b2, e2):
    dx = (b2 - b1) * 111_320 * math.cos(math.radians(e1))
    dy = (e2 - e1) * 111_320
    return math.hypot(dx, dy)


def yol_uzerinde(ad, mesafe_m):
    """Adı verilen yolun en uzun parçasında başlangıçtan mesafe_m metre ilerideki (boylam, enlem)."""
    parcalar = [f["geometry"]["coordinates"] for f in _ozellikler()
                if f["properties"]["ad"] == ad and f["geometry"]["type"] == "LineString"]
    cizgi = max(parcalar, key=lambda c: sum(_metre(*a, *b) for a, b in zip(c, c[1:])))
    kalan = mesafe_m
    for (b1, e1), (b2, e2) in zip(cizgi, cizgi[1:]):
        uzunluk = _metre(b1, e1, b2, e2)
        if kalan <= uzunluk:
            t = kalan / uzunluk
            return b1 + (b2 - b1) * t, e1 + (e2 - e1) * t
        kalan -= uzunluk
    return tuple(cizgi[-1])


def kaydir(konum, dogu_m=0, kuzey_m=0):
    b, e = konum
    return b + dogu_m * METRE_ENLEM / math.cos(math.radians(e)), e + kuzey_m * METRE_ENLEM


HASTANE = nokta("KBÜ Eğitim Araştırma Hastanesi")
DIS_HASTANESI = nokta("Karabük Ağız ve Diş Sağlığı Hastanesi")
ANAYASA_OKULU = nokta("Anayasa İlköğretim Okulu")
KURTULUS_OKULU = nokta("Kurtuluş İlkokulu")

# (konum, sınıf, aciliyet 0-15, açıklama | None = sınıfın örnek açıklaması)
DEMO = [
    # 1) Hastane önünde derin çökme (3 bildirim) + yakında elektrik arızası
    (kaydir(HASTANE, 35, 0), "cukur_derin_cokme", 14, None),
    (kaydir(HASTANE, 38, 3), "cukur_derin_cokme", 15, "Hastane girişinin önünde yol çöktü, ambulanslar zor geçiyor!"),
    (kaydir(HASTANE, 33, -2), "cukur_orta", 12, "Hastane önündeki çukur çok derinleşti."),
    (kaydir(HASTANE, 0, -80), "elektrik_arizasi", 13, "Hastane otoparkı yanındaki lamba kıvılcım çıkarıyor."),
    # 2) Atatürk Bulvarı: 5 bildirimli çukur + 12 m yanında su arızası + art arda arızalar
    (yol_uzerinde("Atatürk Bulvarı", 200), "cukur_orta", 9, None),
    (kaydir(yol_uzerinde("Atatürk Bulvarı", 200), 3, 2), "cukur_orta", 10, "Bulvardaki çukurdan su sızıyor gibi."),
    (kaydir(yol_uzerinde("Atatürk Bulvarı", 200), -2, 1), "cukur_orta", 8, None),
    (kaydir(yol_uzerinde("Atatürk Bulvarı", 200), 1, -3), "cukur_yuzeysel", 6, "Atatürk Bulvarı'nda çukur."),
    (kaydir(yol_uzerinde("Atatürk Bulvarı", 200), 4, -1), "cukur_orta", 11, "Üç gündür kimse gelmedi, çukur büyüyor."),
    (kaydir(yol_uzerinde("Atatürk Bulvarı", 200), 0, 12), "su_arizasi", 11, "Çukurun hemen yanında asfalttan su fışkırıyor."),
    (yol_uzerinde("Atatürk Bulvarı", 245), "cukur_yuzeysel", 4, None),
    (yol_uzerinde("Atatürk Bulvarı", 290), "kaldirim_tabela_hasari", 5, "Bulvardaki yön tabelası devrilmiş."),
    (yol_uzerinde("Atatürk Bulvarı", 330), "elektrik_arizasi", 9, "Bulvarda üç direk üst üste yanmıyor."),
    # 3) Anayasa İlköğretim Okulu çevresi
    (kaydir(ANAYASA_OKULU, 0, 40), "kaldirim_tabela_hasari", 9, "Okul önündeki okul geçidi tabelası kırık."),
    (kaydir(ANAYASA_OKULU, 3, 42), "kaldirim_tabela_hasari", 10, "Okul geçidi tabelası yerde, çocuklar karşıdan karşıya geçiyor."),
    (kaydir(ANAYASA_OKULU, -60, 0), "elektrik_arizasi", 12, "Okul yolundaki elektrik panosunun kapağı açık."),
    # 4) Kurtuluş İlkokulu çevresi
    (kaydir(KURTULUS_OKULU, 25, 0), "cukur_orta", 10, "Okul servislerinin durduğu yerde çukur var."),
    (kaydir(KURTULUS_OKULU, 27, 2), "cukur_orta", 9, None),
    (kaydir(KURTULUS_OKULU, -120, 40), "su_arizasi", 7, "Rögar kapağından su taşıyor."),
    # 5) Gerede-Karabük yolu boyunca
    (yol_uzerinde("Gerede-Karabük yolu", 300), "cukur_yuzeysel", 5, None),
    (yol_uzerinde("Gerede-Karabük yolu", 700), "cukur_orta", 8, "Ana yolda çukur, hızlı giden araçlar için tehlikeli."),
    (kaydir(yol_uzerinde("Gerede-Karabük yolu", 700), 2, 2), "cukur_orta", 9, None),
    (yol_uzerinde("Gerede-Karabük yolu", 1100), "su_arizasi", 8, None),
    (yol_uzerinde("Gerede-Karabük yolu", 1500), "elektrik_arizasi", 7, None),
    (yol_uzerinde("Gerede-Karabük yolu", 1900), "kaldirim_tabela_hasari", 3, None),
    # 6) Karabük-Zonguldak yolu ve 1002. Cadde
    (yol_uzerinde("Karabük-Zonguldak yolu", 400), "cukur_derin_cokme", 13, "Yol kenarı çökmüş, bariyer yok."),
    (yol_uzerinde("Karabük-Zonguldak yolu", 900), "cukur_yuzeysel", 3, None),
    (yol_uzerinde("1002. Cadde", 100), "su_arizasi", 9, "Caddede su borusu patlamış."),
    (kaydir(yol_uzerinde("1002. Cadde", 100), 4, 4), "su_arizasi", 10, "Sabahtan beri su akıyor, evlerde su yok."),
    (yol_uzerinde("1002. Cadde", 250), "cukur_yuzeysel", 4, None),
    # 7) Ağız ve Diş Sağlığı Hastanesi yakını
    (kaydir(DIS_HASTANESI, 100, 0), "su_arizasi", 6, None),
    (kaydir(DIS_HASTANESI, 0, 60), "kaldirim_tabela_hasari", 6, "Hastane yolundaki kaldırım çökmüş."),
    # 8) Tıkalı mazgallar (vatandaş seçimi): sağanak senaryosunda sel uyarısı listesine bunlar girer
    (yol_uzerinde("Atatürk Bulvarı", 120), "tikali_mazgal", 7, None),
    (kaydir(yol_uzerinde("Atatürk Bulvarı", 120), 2, 3), "tikali_mazgal", 8, "Bulvardaki mazgal tamamen dolmuş, geçen yağmurda dükkânlara su girdi."),
    (kaydir(KURTULUS_OKULU, 60, -30), "tikali_mazgal", 9, "Okul önündeki mazgal tıkalı, yağmurda çocuklar suyun içinden geçiyor."),
    (yol_uzerinde("Gerede-Karabük yolu", 500), "tikali_mazgal", 6, "Yol kenarındaki ızgara toprakla dolmuş."),
    (yol_uzerinde("1002. Cadde", 180), "tikali_mazgal", 5, None),
    (kaydir(HASTANE, -60, 40), "tikali_mazgal", 8, "Hastane yolundaki mazgal tıkalı, yağmurda göl oluyor."),
]


def yukle():
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("TRUNCATE ihbarlar, kumeler RESTART IDENTITY")
        cur.execute("SELECT to_regclass('kumelenmeyen_ihbarlar')")
        if cur.fetchone()[0]:  # 06_kumelenmeyen.sql uygulanmışsa elenen/incelenen ihbarlar da sıfırlanır
            cur.execute("TRUNCATE kumelenmeyen_ihbarlar RESTART IDENTITY")
    conn.close()

    sonuclar = []
    for i, ((boylam, enlem), sinif, aciliyet, aciklama) in enumerate(DEMO):
        hasar, talimat, ornek = SINIF_BILGISI[sinif]
        sonuclar.append(kaydet_ve_kumele({
            "sinif": sinif, "enlem": enlem, "boylam": boylam,
            "aciklama": aciklama or ornek,
            "foto_yolu": None,  # demo ihbarlarının gerçek fotoğrafı yok; panel "fotoğraf yok" göstermeli
            "guven": None if sinif in VATANDAS_SINIFLARI else round(0.72 + (i % 5) * 0.05, 2),
            "tadilat_talimati": talimat,
            "hasar_siddeti_puani": hasar,
            "aciliyet_puani": aciliyet,
            "aninda_bildirim": sinif in ANINDA_BILDIRIM,
            "derinlik": demo_derinlik(sinif),
        }))
    return sonuclar


if __name__ == "__main__":
    sonuclar = yukle()
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("SELECT id, oncelik_seviyesi, oncelik_skoru, bildirim_sayisi, kritik_yakinlik_puani, "
                    "sinif, birim, kok_neden_uyarilari FROM kumeler ORDER BY oncelik_skoru DESC")
        kumeler = cur.fetchall()
    conn.close()
    print(f"{len(sonuclar)} ihbar -> {len(kumeler)} küme\n")
    for kid, sev, skor, n, yak, sinif, birim, uyari in kumeler:
        print(f"küme {kid:>2}  {sev} {skor:>3}  bildirim={n}  yakınlık={yak:>2}  {sinif:22s} {birim}"
              f"{'  | ' + uyari[0] if uyari else ''}")
