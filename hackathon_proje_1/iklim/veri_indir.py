"""Bozulma ve sel risk modelleri için eğitim verisini indirir (iklim/veri/ altına).

Kaynaklar (hepsi açık veri, anahtar gerekmez):
  1. Chicago 311 çukur ihbarları, günlük sayı (City of Chicago Data Portal, Socrata API)
     - 2011-2018: "311 Service Requests - Pot Holes Reported - Historical" (7as2-ds3y)
     - 2018-bugün: "311 Service Requests" (v6vf-nfxy), sr_type = 'Pothole in Street Complaint'
     - Sel (2018-bugün, v6vf-nfxy): 'Water On Street Complaint' (sokakta su birikmesi). Bodruma su
       basması ve kanal temizliği talepleri de denendi; yağışla ilişkileri daha zayıf çıktı (iklim/README.md).
  2. Günlük ve saatlik hava (Open-Meteo Historical Weather API, ERA5 yeniden analizi, CC BY 4.0)

Neden Chicago: Türkiye'de tarihli ve konumlu çukur şikâyeti içeren açık veri yok. Chicago'nun
kışı Karabük gibi donma-çözülmeli; 15 yılda ~990 bin ihbar var.

Kullanım:  python iklim/veri_indir.py
"""
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

VERI = Path(__file__).resolve().parent / "veri"
CHICAGO = "https://data.cityofchicago.org/resource/{}.csv"
OPEN_METEO = "https://archive-api.open-meteo.com/v1/archive"
GUNLUK = "temperature_2m_max,temperature_2m_min,temperature_2m_mean,precipitation_sum,rain_sum,snowfall_sum"
GECIS = "2018-12-19"  # bu günden itibaren yeni 311 sistemi
SEL_TURLERI = ("Water On Street Complaint",)


def _gunluk_sayim(kimlik, tarih_alani, ek_kosul=None):
    params = {"$select": f"date_trunc_ymd({tarih_alani}) as gun, count(*) as n",
              "$group": "gun", "$order": "gun", "$limit": 50000}
    if ek_kosul:
        params["$where"] = ek_kosul
    r = requests.get(CHICAGO.format(kimlik), params=params, timeout=300)
    r.raise_for_status()
    from io import StringIO
    d = pd.read_csv(StringIO(r.text), parse_dates=["gun"])
    d["gun"] = d["gun"].dt.date
    return d


def ihbarlar():
    eski = _gunluk_sayim("7as2-ds3y", "creation_date")
    yeni = _gunluk_sayim("v6vf-nfxy", "created_date", "sr_type='Pothole in Street Complaint'")
    gecis = date.fromisoformat(GECIS)
    d = pd.concat([eski[eski.gun < gecis], yeni[yeni.gun >= gecis]])
    d = d[d.gun >= date(2011, 1, 1)].sort_values("gun")
    d.to_csv(VERI / "chicago_cukur_gunluk.csv", index=False)
    print(f"ihbar: {len(d)} gün, {d.n.sum():,} ihbar ({d.gun.min()} - {d.gun.max()})")


def sel_ihbarlari():
    kosul = "sr_type in (" + ", ".join(f"'{t}'" for t in SEL_TURLERI) + ")"
    d = _gunluk_sayim("v6vf-nfxy", "created_date", kosul)
    d = d[d.gun >= date.fromisoformat(GECIS)]
    d.to_csv(VERI / "chicago_sel_gunluk.csv", index=False)
    print(f"sel ihbarı: {len(d)} gün, {d.n.sum():,} ihbar ({d.gun.min()} - {d.gun.max()})")


def saatlik_yagis(enlem, boylam, bas, son, dosya, saat_dilimi):
    r = requests.get(OPEN_METEO, timeout=600, params={
        "latitude": enlem, "longitude": boylam, "start_date": bas, "end_date": son,
        "hourly": "precipitation", "timezone": saat_dilimi})
    r.raise_for_status()
    d = pd.DataFrame(r.json()["hourly"]).rename(columns={"time": "zaman"})
    d.to_csv(VERI / dosya, index=False)
    print(f"saatlik yağış ({dosya}): {len(d)} saat")


def hava(enlem, boylam, bas, son, dosya, saat_dilimi):
    r = requests.get(OPEN_METEO, timeout=300, params={
        "latitude": enlem, "longitude": boylam, "start_date": bas, "end_date": son,
        "daily": GUNLUK, "timezone": saat_dilimi})
    r.raise_for_status()
    g = r.json()["daily"]
    d = pd.DataFrame(g).rename(columns={"time": "gun"})
    d.to_csv(VERI / dosya, index=False)
    print(f"hava ({dosya}): {len(d)} gün ({d.gun.iloc[0]} - {d.gun.iloc[-1]})")


if __name__ == "__main__":
    VERI.mkdir(exist_ok=True)
    ihbarlar()
    sel_ihbarlari()
    son = (date.today() - timedelta(days=6)).isoformat()  # ERA5 ~5 gün gecikmeli
    hava(41.88, -87.68, "2010-10-01", son, "chicago_hava.csv", "America/Chicago")
    saatlik_yagis(41.88, -87.68, "2018-06-01", son, "chicago_saatlik.csv", "America/Chicago")
