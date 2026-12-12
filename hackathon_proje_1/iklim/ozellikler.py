"""Günlük hava serisinden bozulma özellikleri. Eğitim (egit.py) ve tahmin (risk.py) aynı fonksiyonu kullanır.

Donma-çözülme döngüsü: en düşük sıcaklık < 0 °C ve en yüksek > 0 °C olan gün. Asfalttaki çatlağa
giren su donunca genleşir, çözülünce boşluk kalır; çukurların ana nedeni budur.
"""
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
