"""Günlük hava serisinden bozulma ve sel özellikleri. Eğitim (egit.py, egit_sel.py) ve tahmin (risk.py) aynı fonksiyonları kullanır.

Donma-çözülme döngüsü: en düşük sıcaklık < 0 °C ve en yüksek > 0 °C olan gün. Asfalttaki çatlağa
giren su donunca genleşir, çözülünce boşluk kalır; çukurların ana nedeni budur.
"""
import numpy as np
import pandas as pd

PENCERELER = (7, 14, 30, 60)


def ozellikler(hava: pd.DataFrame) -> pd.DataFrame:
    """hava: gun, temperature_2m_max/min/mean, precipitation_sum, rain_sum, snowfall_sum (günlük).
    Dönüş: gun dizinli özellik tablosu (her satır o güne kadarki geçmişi özetler)."""
    h = hava.copy()
    h["gun"] = pd.to_datetime(h["gun"])
    h = h.set_index("gun").sort_index()
    tmax, tmin = h["temperature_2m_max"], h["temperature_2m_min"]
    gun = pd.DataFrame(index=h.index)
    gun["dc"] = ((tmin < 0) & (tmax > 0)).astype(float)          # donma-çözülme günü
    gun["don"] = (tmax <= 0).astype(float)                        # gün boyu donlu
    gun["yagis"] = h["precipitation_sum"].fillna(0)
    gun["yagmur"] = h["rain_sum"].fillna(0)
    gun["kar"] = h["snowfall_sum"].fillna(0)
    gun["sicaklik"] = h["temperature_2m_mean"]
    # Islak donma: yağıştan sonraki 3 gün içinde donma-çözülme (suyun çatlakta donması)
    gun["islak_dc"] = gun["dc"] * (gun["yagis"].rolling(3, min_periods=1).sum() > 1).astype(float)

    o = pd.DataFrame(index=h.index)
    for p in PENCERELER:
        r = gun.rolling(p, min_periods=p)
        o[f"dc_{p}"] = r["dc"].sum()
        o[f"islak_dc_{p}"] = r["islak_dc"].sum()
        o[f"yagis_{p}"] = r["yagis"].sum()
        o[f"kar_{p}"] = r["kar"].sum()
    for p in (7, 30):
        r = gun.rolling(p, min_periods=p)
        o[f"don_{p}"] = r["don"].sum()
        o[f"sicaklik_{p}"] = r["sicaklik"].mean()
        o[f"yagmur_{p}"] = r["yagmur"].sum()
    return o.dropna()


OZELLIK_ADLARI = {
    "dc": "donma-çözülme günü", "islak_dc": "ıslak donma-çözülme günü", "yagis": "yağış (mm)",
    "kar": "kar (cm)", "don": "gün boyu donlu gün", "sicaklik": "ortalama sıcaklık", "yagmur": "yağmur (mm)",
}


def mevsim(index) -> pd.DataFrame:
    """Yılın günü (sin/cos): kuzey yarımkürede mevsim; Karabük ve Chicago'da kış aynı aylarda."""
    gun = pd.DatetimeIndex(index).day_of_year.to_numpy()
    return pd.DataFrame({"mevsim_sin": np.sin(2 * np.pi * gun / 365.25),
                         "mevsim_cos": np.cos(2 * np.pi * gun / 365.25)}, index=index)


def sel_ozellikleri(gunluk: pd.DataFrame, saatlik: pd.DataFrame) -> pd.DataFrame:
    """Sel / su baskını özellikleri, d günü için: o günün ve ertesi günün yağışı (tahminden gelir),
    en şiddetli saatlik yağış, önceki günlerin yağışı (zemin ve kanal doluluğu), kar erimesi.

    gunluk: gun, precipitation_sum, snowfall_sum, temperature_2m_mean
    saatlik: zaman, precipitation (mm/saat)
    """
    g = gunluk.copy()
    g["gun"] = pd.to_datetime(g["gun"])
    g = g.set_index("gun").sort_index()
    s = saatlik.copy()
    s["zaman"] = pd.to_datetime(s["zaman"])
    en_siddetli = s.groupby(s["zaman"].dt.normalize())["precipitation"].max()
    yagis = g["precipitation_sum"].fillna(0)
    maxs = en_siddetli.reindex(g.index).fillna(0)
    kar = g["snowfall_sum"].fillna(0)
    o = pd.DataFrame(index=g.index)
    o["yagis_bugun"] = yagis
    o["yagis_yarin"] = yagis.shift(-1)
    o["saatlik_max_bugun"] = maxs
    o["saatlik_max_yarin"] = maxs.shift(-1)
    o["yagis_onceki_3"] = yagis.shift(1).rolling(3, min_periods=3).sum()
    o["yagis_onceki_7"] = yagis.shift(1).rolling(7, min_periods=7).sum()
    o["kar_onceki_7"] = kar.shift(1).rolling(7, min_periods=7).sum()
    o["sicaklik_bugun"] = g["temperature_2m_mean"]
    return o.join(mevsim(o.index)).dropna()


SEL_OZELLIK_ADLARI = {
    "yagis_bugun": "bugünkü yağış (mm)", "yagis_yarin": "yarınki yağış (mm)",
    "saatlik_max_bugun": "bugün en şiddetli saatlik yağış (mm/saat)",
    "saatlik_max_yarin": "yarın en şiddetli saatlik yağış (mm/saat)",
    "yagis_onceki_3": "önceki 3 günün yağışı (mm)", "yagis_onceki_7": "önceki 7 günün yağışı (mm)",
    "kar_onceki_7": "önceki 7 günün karı (cm)", "sicaklik_bugun": "bugünkü sıcaklık",
    "mevsim_sin": "mevsim (sin)", "mevsim_cos": "mevsim (cos)",
}
