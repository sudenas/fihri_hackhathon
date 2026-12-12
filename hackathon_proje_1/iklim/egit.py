"""Bozulma risk modelini eğitir ve değerlendirir.

Hedef: önümüzdeki 7 gündeki çukur ihbarı / son 1 yılın haftalık ortalaması (oran; 1 = normal hafta).
Oran kullanmak, ihbar alışkanlığındaki yıllık değişimleri (COVID, yeni 311 sistemi) temizler.
Girdi: geçmiş hava özellikleri (iklim/ozellikler.py) + yılın günü (sin/cos, mevsim). Takvim
bilgisi yalnızca mevsim olarak girer; Karabük de kuzey yarımkürede, kışı aynı aylarda.

Değerlendirme: 2011-2021 eğitim, 2022-sonrası test (zamana göre ayrım, geleceği görmeden).
Karşılaştırma: yalnızca mevsim (yılın haftası ortalaması) ve yalnızca hava modelleri.

Kullanım:  python iklim/egit.py      ->  models/bozulma_risk.joblib + iklim/sonuc.md
"""
import json
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error, r2_score

from ozellikler import OZELLIK_ADLARI, ozellikler

KOK = Path(__file__).resolve().parent
VERI = KOK / "veri"
MODEL = KOK.parent / "models" / "bozulma_risk.joblib"
TEST_BASI = "2022-01-01"
UFUK = 7


def mevsim_ekle(x: pd.DataFrame) -> pd.DataFrame:
    gun = pd.DatetimeIndex(x.index).day_of_year.to_numpy()
    return x.assign(mevsim_sin=np.sin(2 * np.pi * gun / 365.25), mevsim_cos=np.cos(2 * np.pi * gun / 365.25))


def yeni_model():
    return HistGradientBoostingRegressor(max_iter=400, learning_rate=0.04, max_leaf_nodes=15,
                                         min_samples_leaf=40, l2_regularization=1.0, random_state=0)


def veri_seti():
    ihbar = pd.read_csv(VERI / "chicago_cukur_gunluk.csv", parse_dates=["gun"]).set_index("gun")["n"]
    ihbar = ihbar.asfreq("D", fill_value=0)
    gelecek = ihbar[::-1].rolling(UFUK, min_periods=UFUK).sum()[::-1].shift(-1)   # t+1..t+7
    taban = ihbar.rolling(365, min_periods=300).sum() / 365 * UFUK                 # son 1 yıl, haftalık
    oran = (gelecek / taban).rename("oran")
    x = mevsim_ekle(ozellikler(pd.read_csv(VERI / "chicago_hava.csv")))
    d = x.join(oran, how="inner").dropna()
    return d[d.index >= "2012-01-01"]


def main():
    d = veri_seti()
    ozel = [c for c in d.columns if c != "oran"]
    hava_ozel = [c for c in ozel if not c.startswith("mevsim_")]
    y = np.log(d["oran"].clip(0.05))
    egitim, test = d.index < TEST_BASI, d.index >= TEST_BASI

    model = yeni_model().fit(d.loc[egitim, ozel], y[egitim])
    tahmin = model.predict(d.loc[test, ozel])
    yalniz_hava = yeni_model().fit(d.loc[egitim, hava_ozel], y[egitim]).predict(d.loc[test, hava_ozel])

    # Karşılaştırma: yalnızca mevsim (eğitim yıllarında yılın haftasına göre ortalama)
    hafta = d.index.isocalendar().week.astype(int)
    mevsim = y[egitim].groupby(hafta[egitim]).mean()
    mevsim_tahmin = hafta[test].map(mevsim).fillna(y[egitim].mean()).values

    def olc(t):
        return {"MAE_log": round(float(mean_absolute_error(y[test], t)), 3),
                "R2": round(float(r2_score(y[test], t)), 3),
                "Spearman": round(float(spearmanr(y[test], t).statistic), 3)}

    sonuc = {"hava + mevsim (kullanılan model)": olc(tahmin), "yalnızca mevsim": olc(mevsim_tahmin),
             "yalnızca hava": olc(yalniz_hava)}

    # Risk seviyeleri: eğitimde tahmin edilen oranın dağılımına göre (alt %50 düşük, %50-80 orta, üst %20 yüksek)
    egitim_oran = np.exp(model.predict(d.loc[egitim, ozel]))
    esik = {"orta": round(float(np.quantile(egitim_oran, 0.5)), 2),
            "yuksek": round(float(np.quantile(egitim_oran, 0.8)), 2)}
    test_oran = np.exp(tahmin)
    gercek = d.loc[test, "oran"].values
    seviye = np.where(test_oran >= esik["yuksek"], "yüksek", np.where(test_oran >= esik["orta"], "orta", "düşük"))
    seviye_ort = {s: round(float(gercek[seviye == s].mean()), 2) for s in ("düşük", "orta", "yüksek")}
    seviye_pay = {s: round(float((seviye == s).mean()), 2) for s in ("düşük", "orta", "yüksek")}

    onem = permutation_importance(model, d.loc[test, ozel], y[test], n_repeats=5, random_state=0)
    sira = sorted(zip(ozel, onem.importances_mean), key=lambda t: -t[1])[:8]

    model.fit(d[ozel], y)  # son model: tüm yıllarla
    MODEL.parent.mkdir(exist_ok=True)
    joblib.dump({"model": model, "ozellikler": ozel, "esik": esik, "ufuk_gun": UFUK,
                 "egitim": f"Chicago 311 çukur ihbarları {d.index.min().date()} - {d.index.max().date()}",
                 "olusturma": date.today().isoformat()}, MODEL)

    def ad(o):
        if o.startswith("mevsim_"):
            return f"mevsim, yılın günü ({o[7:]})"
        k, p = o.rsplit("_", 1)
        return f"{OZELLIK_ADLARI.get(k, k)}, son {p} gün"

    satirlar = [
        "# Bozulma risk modeli: değerlendirme",
        "",
        f"Eğitim {d.index.min().date()} - 2021, test {TEST_BASI[:4]} - {d.index.max().date()} "
        f"({egitim.sum()} / {test.sum()} gün). Hedef: sonraki {UFUK} gündeki çukur ihbarı / son 1 yılın haftalık ortalaması.",
        "",
        "| Yöntem | MAE (log oran) | R² | Spearman |",
        "|---|---|---|---|",
        *[f"| {k} | {v['MAE_log']} | {v['R2']} | {v['Spearman']} |" for k, v in sonuc.items()],
        "",
        f"Risk eşikleri (tahmini oran): orta ≥ {esik['orta']}, yüksek ≥ {esik['yuksek']}.",
        "",
        "| Tahmin edilen seviye | Test günlerinin payı | O günlerde gerçekleşen ortalama oran |",
        "|---|---|---|",
        *[f"| {s} | %{int(seviye_pay[s] * 100)} | {seviye_ort[s]} |" for s in ("düşük", "orta", "yüksek")],
        "",
        "Yorum: Chicago'da ihbarların çoğu mevsimle açıklanıyor (her bahar artış). Hava, mevsimin "
        "üstüne az bilgi ekliyor; asıl değeri nedenini göstermesi (ıslak donma-çözülme, kar) ve yerel "
        "ihbar geçmişi olmayan bir şehirde (Karabük) yalnızca hava verisiyle çalışabilmesi.",
        "",
        "En etkili özellikler (test setinde permütasyon önemi):",
        "",
        *[f"{i}. {ad(o)} ({v:.3f})" for i, (o, v) in enumerate(sira, 1)],
    ]
    (KOK / "sonuc.md").write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    print("\n".join(satirlar))
    print(json.dumps({"model": str(MODEL)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
