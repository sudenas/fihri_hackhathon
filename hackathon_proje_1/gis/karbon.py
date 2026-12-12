"""Çukur onarımının yaklaşık karbon ayak izi ve "erken onarım" kazancı (Kişi 3, iklim görevi C).

kume_karbonu(sinif, malzeme_olcumu_kg=None) -> dict | None   (yalnız çukur sınıfları)
donem_karbonu(kumeler)                       -> dict          (haftalık analiz toplamı)

Saf fonksiyonlar: veritabanı ve ağ kullanmaz. Rakamlar YAKLAŞIKTIR, panelde öyle gösterilmeli.

Katsayılar ve kaynakları:
  - Sıcak asfalt, yüzey tabakası: 60 kg CO2e/ton (üretim). Serme/uygulama: ~2,5 kg CO2e/ton.
    Heidelberg Materials, "Road to Net Zero: Asphalt" (asPECT): yüzey 60, binder 48, base 47 kg/t; serme ~2-3 kg/t.
    https://www.heidelbergmaterials.co.uk/sites/default/files/2024-01/road-to-net-zero-asphalt-document.pdf
  - Karşılaştırma: MPA (UK) sektör EPD'si 2024, A1-A3 ortalaması 52,2 kg CO2e/ton.
    https://mineralproducts.org/MPA/media/root/Publications/Asphalt/EPDS/MPA_Briefing_24MPA12_MPA_Asphalt_Environmental_Product_Declarations_for_use_in_the_UK.pdf
  - Soğuk asfalt yaması: yayımlanmış EPD yok. Derleme çalışmalar üretim emisyonunda %40-60 düşüş
    bildiriyor; temkinli alt sınır (%40 düşüş) alındı: sıcak x 0,6. VARSAYIMDIR.
  - Asfalt yoğunluğu 2300 kg/m3, fire %15, derinlikler 3/6/12 cm: backend/app/derinlik.py ile aynı.
"""

SICAK_KG_CO2E_TON = 60.0 + 2.5                # üretim (yüzey tabakası) + serme
SOGUK_KG_CO2E_TON = SICAK_KG_CO2E_TON * 0.6   # VARSAYIM (yukarıya bakın)
SEKTOR_ORTALAMASI_KG_CO2E_TON = 52.2          # yalnızca karşılaştırma için
YOGUNLUK, FIRE = 2300, 1.15
DERINLIK_CM = {"cukur_yuzeysel": 3, "cukur_orta": 6, "cukur_derin_cokme": 12}
VARSAYILAN_ALAN_M2 = 0.5                      # derinlik ölçümü yoksa
YONTEM = {"cukur_yuzeysel": "soguk", "cukur_orta": "sicak", "cukur_derin_cokme": "sicak"}
NOT = "Yaklaşık; katsayılar kaynaklı, soğuk asfalt katsayısı varsayım."


def malzeme_kg(sinif, alan_m2):
    """Verilen alan ve sınıfın derinliği için gereken asfalt (fire dahil), kg."""
    return alan_m2 * DERINLIK_CM[sinif] / 100 * YOGUNLUK * FIRE


def kume_karbonu(sinif, malzeme_olcumu_kg=None):
    """Bir çukur kümesinin onarım emisyonu. Çukur olmayan sınıflar için None.

    malzeme_olcumu_kg: kümedeki ihbarların derinlik modelinden gelen en büyük malzeme_kg (yoksa None);
    yoksa varsayılan alan (0,5 m2) kullanılır.
    "Erken onarım kazancı": çukur bugün onarılmazsa aynı alanda derin çökmeye (12 cm, sıcak asfalt)
    dönüşür varsayımıyla kaçınılan emisyon. Derin çukurda 0.
    """
    if sinif not in DERINLIK_CM:
        return None
    olcum = float(malzeme_olcumu_kg) if malzeme_olcumu_kg else None
    kg = olcum or malzeme_kg(sinif, VARSAYILAN_ALAN_M2)
    alan = kg / (DERINLIK_CM[sinif] / 100 * YOGUNLUK * FIRE)
    katsayi = SOGUK_KG_CO2E_TON if YONTEM[sinif] == "soguk" else SICAK_KG_CO2E_TON
    co2 = kg / 1000 * katsayi
    derin_olursa = malzeme_kg("cukur_derin_cokme", alan) / 1000 * SICAK_KG_CO2E_TON
    return {"malzeme_kg": round(kg), "alan_m2": round(alan, 2), "yontem": YONTEM[sinif], "co2e_kg": round(co2, 1),
            "beklerse_co2e_kg": round(derin_olursa, 1),
            "erken_onarim_kazanci_kg": round(max(derin_olursa - co2, 0), 1),
            "olcum": "derinlik modeli" if olcum else "varsayılan alan (0,5 m²)",
            "not": NOT}


def donem_karbonu(kumeler):
    """Haftalık analiz için toplam.

    kumeler: [{"sinif", "durum", "donemde_cozuldu", "malzeme_kg"}] (yalnız çukur kümeleri gelir, diğerleri atlanır)
    - cozulen_cukur_co2e_kg: dönemde kapanan çukurların onarım emisyonu toplamı
    - acik_cukur_erken_onarim_kazanci_kg: açık yüzeysel/orta çukurlar şimdi onarılırsa kaçınılan emisyon toplamı
    """
    cozulen, kazanc, n_cozulen, n_acik = 0.0, 0.0, 0, 0
    for k in kumeler:
        kb = kume_karbonu(k["sinif"], k.get("malzeme_kg"))
        if kb is None:
            continue
        if k.get("donemde_cozuldu"):
            cozulen += kb["co2e_kg"]
            n_cozulen += 1
        elif k.get("durum") == "acik" and k["sinif"] != "cukur_derin_cokme":
            kazanc += kb["erken_onarim_kazanci_kg"]
            n_acik += 1
    return {"cozulen_cukur_co2e_kg": round(cozulen, 1), "cozulen_cukur_sayisi": n_cozulen,
            "acik_cukur_erken_onarim_kazanci_kg": round(kazanc, 1), "acik_cukur_sayisi": n_acik,
            "not": "Yaklaşık."}
