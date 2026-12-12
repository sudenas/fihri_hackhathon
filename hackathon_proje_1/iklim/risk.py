"""Karabük (ya da verilen konum) için bozulma ve sel riski: eğitilmiş iki modeli hava tahminiyle çalıştırır.

Kişi 3 (gis/backend) bu modülü çağırır:

    from iklim import risk
    sonuc = risk.konum_riski(41.20, 32.63)       # Open-Meteo: son 92 gün + 16 günlük tahmin

Ağ yoksa ya da model dosyası yoksa RiskHatasi fırlatır; çağıran 503 ya da "iklim verisi yok" göstermeli.
Ağsız test için: risk.tahmin_et(gunluk_df, saatlik_df).

Modeller: models/bozulma_risk.joblib (iklim/egit.py), models/sel_risk.joblib (iklim/egit_sel.py).
Hava: Open-Meteo Forecast API (anahtar yok, ticari olmayan kullanım ücretsiz, CC BY 4.0).
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ozellikler import mevsim, ozellikler, sel_ozellikleri  # noqa: E402

KOK = Path(__file__).resolve().parent.parent
MODELLER = KOK / "models"
TAHMIN_API = "https://api.open-meteo.com/v1/forecast"
GUNLUK = "temperature_2m_max,temperature_2m_min,temperature_2m_mean,precipitation_sum,rain_sum,snowfall_sum"
KARABUK = (41.2061, 32.6204)

_modeller = {}


class RiskHatasi(Exception):
    """Model dosyası yok ya da hava verisi alınamadı."""


def _model(ad):
    if ad not in _modeller:
        yol = MODELLER / f"{ad}.joblib"
        if not yol.exists():
            raise RiskHatasi(f"{yol.name} yok: Colab'da notebooks/iklim_risk_colab.ipynb ile eğitip models/ altına koyun.")
        import sklearn
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            m = joblib.load(yol)
        if m.get("sklearn", sklearn.__version__).split(".")[:2] != sklearn.__version__.split(".")[:2]:
            raise RiskHatasi(f"{yol.name} scikit-learn {m.get('sklearn')} ile eğitilmiş, burada {sklearn.__version__} var: "
                             "bu bilgisayarda 'python iklim/egit.py' ve 'python iklim/egit_sel.py' ile yeniden eğitin (~3 dk).")
        _modeller[ad] = m
    return _modeller[ad]


def hava_getir(enlem, boylam):
    """Open-Meteo: son 92 gün gözlem + bugün + 15 gün tahmin (günlük ve saatlik yağış)."""
    try:
        r = requests.get(TAHMIN_API, timeout=20, params={
            "latitude": enlem, "longitude": boylam, "daily": GUNLUK, "hourly": "precipitation",
            "past_days": 92, "forecast_days": 16, "timezone": "Europe/Istanbul"})
        r.raise_for_status()
        j = r.json()
    except (requests.RequestException, ValueError) as e:
        raise RiskHatasi(f"Hava verisi alınamadı: {e}") from e
    gunluk = pd.DataFrame(j["daily"]).rename(columns={"time": "gun"})
    saatlik = pd.DataFrame(j["hourly"]).rename(columns={"time": "zaman"})
    return gunluk, saatlik


def _seviye(oran, esik):
    return "yuksek" if oran >= esik["yuksek"] else "orta" if oran >= esik["orta"] else "dusuk"


def tahmin_et(gunluk: pd.DataFrame, saatlik: pd.DataFrame, bugun=None):
    """Hava tablolarından bugün ve sonraki günler için iki riski hesaplar (ağ kullanmaz)."""
    bugun = pd.Timestamp(bugun or datetime.now().date())
    bm, sm = _model("bozulma_risk"), _model("sel_risk")

    # Bozulma: son 60 günün hava özeti + mevsim -> sonraki 7 gün çukur oranı
    xb = ozellikler(gunluk)
    xb = xb.join(mevsim(xb.index))
    xb = xb[xb.index >= bugun]
    b_oran = np.exp(bm["model"].predict(xb[bm["ozellikler"]]))
    b_gunler = [{"tarih": t.date().isoformat(), "oran": round(float(o), 2), "seviye": _seviye(o, bm["esik"])}
                for t, o in zip(xb.index, b_oran)]
    if not b_gunler:
        raise RiskHatasi("Bozulma için yeterli hava verisi yok (son 60 gün gerekli).")
    ilk = xb.iloc[0]
    nedenler = {
        "donma_cozulme_gunu_14": int(ilk["dc_14"]), "islak_donma_cozulme_gunu_30": int(ilk["islak_dc_30"]),
        "donlu_gun_30": int(ilk["don_30"]), "yagis_mm_30": round(float(ilk["yagis_30"]), 1),
        "kar_cm_30": round(float(ilk["kar_30"]), 1), "ort_sicaklik_7": round(float(ilk["sicaklik_7"]), 1),
    }

    # Sel: o gün + ertesi günün (tahmin) yağışı -> o gün ve ertesi gün sokakta su ihbarı oranı
    xs = sel_ozellikleri(gunluk, saatlik)
    xs = xs[xs.index >= bugun]
    s_oran = np.exp(sm["model"].predict(xs[sm["ozellikler"]])) if len(xs) else []
    s_gunler = [{"tarih": t.date().isoformat(), "yagis_mm": round(float(r["yagis_bugun"]), 1),
                 "saatlik_max_mm": round(float(r["saatlik_max_bugun"]), 1),
                 "oran": round(float(o), 2), "seviye": _seviye(o, sm["esik"])}
                for (t, r), o in zip(xs.iterrows(), s_oran)]
    yakin = s_gunler[:3]
    en_kotu = max(s_gunler, key=lambda g: g["oran"]) if s_gunler else None

    return {
        "bozulma": {
            "bugun": b_gunler[0], "gunler": b_gunler, "nedenler": nedenler, "esik": bm["esik"],
            "aciklama": ("Sonraki 7 günde beklenen çukur ihbarı / normal hafta. Chicago 311 çukur ihbarlarıyla "
                         "eğitildi; mevsim ve son 60 günün donma-çözülme, yağış ve kar verisine bakar."),
        },
        "sel": {
            "gunler": s_gunler, "en_kotu_gun": en_kotu, "esik": sm["esik"],
            "uc_gun_icinde_uyari": any(g["seviye"] != "dusuk" for g in yakin),
            "aciklama": ("O gün ve ertesi gün beklenen sokakta su birikmesi ihbarı / normal gün. Chicago 311 "
                         "ihbarlarıyla eğitildi; günlük ve saatlik yağış tahminine bakar."),
        },
    }


SENARYOLAR = {
    # Demo: gerçek tahmin kuruyken sel uyarısını göstermek için yarına sağanak yazılır (panelde "senaryo" denmeli)
    "saganak": {"gun": 1, "yagis_mm": 45.0, "saatlik_max_mm": 15.0,
                "aciklama": "Senaryo: yarın 45 mm sağanak (saatte en çok 15 mm). Gerçek tahmin değildir."},
}


def senaryo_uygula(gunluk, saatlik, ad):
    """Hava tablolarına senaryo yağışını yazar (kopya döner). Bugünden 'gun' gün sonrası değişir."""
    sn = SENARYOLAR[ad]
    g, s = gunluk.copy(), saatlik.copy()
    tarih = (pd.Timestamp(datetime.now().date()) + pd.Timedelta(days=sn["gun"])).date().isoformat()
    satir = g["gun"].astype(str) == tarih
    g.loc[satir, ["precipitation_sum", "rain_sum"]] = sn["yagis_mm"]
    saat = s["zaman"].astype(str).str.startswith(tarih)
    s.loc[saat, "precipitation"] = sn["yagis_mm"] / max(int(saat.sum()), 1)
    s.loc[s.index[saat][16:17], "precipitation"] = sn["saatlik_max_mm"]  # öğleden sonra en şiddetli saat
    return g, s


def konum_riski(enlem=KARABUK[0], boylam=KARABUK[1], senaryo=None):
    """senaryo: None (gerçek tahmin) ya da SENARYOLAR anahtarı ("saganak")."""
    gunluk, saatlik = hava_getir(enlem, boylam)
    if senaryo:
        if senaryo not in SENARYOLAR:
            raise ValueError(f"Bilinmeyen senaryo: {senaryo}")
        gunluk, saatlik = senaryo_uygula(gunluk, saatlik, senaryo)
    sonuc = tahmin_et(gunluk, saatlik)
    sonuc["senaryo"] = {"ad": senaryo, "aciklama": SENARYOLAR[senaryo]["aciklama"]} if senaryo else None
    sonuc["konum"] = {"enlem": enlem, "boylam": boylam}
    sonuc["guncelleme"] = datetime.now(timezone.utc).isoformat()
    sonuc["hava_kaynagi"] = "Open-Meteo Forecast API (son 92 gün + 16 gün tahmin)"
    return sonuc


if __name__ == "__main__":
    import json
    print(json.dumps(konum_riski(), ensure_ascii=False, indent=1)[:3000])
