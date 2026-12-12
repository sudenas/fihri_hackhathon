"""Sel (sokakta su birikmesi) risk modelini eğitir ve değerlendirir.

Hedef: d ve d+1 günlerindeki "sokakta su birikmesi" ihbarı / son 1 yılın 2 günlük ortalaması
(oran; 1 = normal, 3 = normalin 3 katı). Tıkalı mazgal ve yetersiz yağmur suyu kanalının doğrudan
göstergesi. Bodruma su ve kanal temizliği talepleri de denendi, yağışla ilişkileri daha zayıf.
Girdi (iklim/ozellikler.py > sel_ozellikleri): o günün ve ertesi günün yağışı ile en şiddetli saatlik
yağış (kullanımda hava TAHMİNİNDEN gelir), önceki 3 ve 7 günün yağışı, kar erimesi, sıcaklık, mevsim.

Değerlendirme: 2019-2023 eğitim, 2024-sonrası test. Karşılaştırma: yalnızca mevsim, yalnızca
"yağış miktarı" kuralı (eğitimde yağış dilimine göre ortalama).

Kullanım:  python iklim/egit_sel.py   ->  models/sel_risk.joblib + iklim/sonuc_sel.md
"""
import sys
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error, r2_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ozellikler import SEL_OZELLIK_ADLARI, sel_ozellikleri  # noqa: E402

KOK = Path(__file__).resolve().parent
VERI = KOK / "veri"
MODEL = KOK.parent / "models" / "sel_risk.joblib"
TEST_BASI = "2024-01-01"
YAGIS_DILIMLERI = [-0.1, 0.5, 5, 10, 20, 35, 1e9]


def veri_seti():
    ihbar = pd.read_csv(VERI / "chicago_sel_gunluk.csv", parse_dates=["gun"]).set_index("gun")["n"]
    ihbar = ihbar.asfreq("D", fill_value=0)
    iki_gun = ihbar + ihbar.shift(-1)
    taban = ihbar.rolling(365, min_periods=300).sum() / 365 * 2
    oran = (iki_gun / taban).rename("oran")
    x = sel_ozellikleri(pd.read_csv(VERI / "chicago_hava.csv"), pd.read_csv(VERI / "chicago_saatlik.csv"))
    return x.join(oran, how="inner").dropna()


def yeni_model():
    return HistGradientBoostingRegressor(max_iter=500, learning_rate=0.04, max_leaf_nodes=15,
                                         min_samples_leaf=25, l2_regularization=1.0, random_state=0)


def main():
    d = veri_seti()
    ozel = [c for c in d.columns if c != "oran"]
    y = np.log(d["oran"].clip(0.05))
    egitim, test = d.index < TEST_BASI, d.index >= TEST_BASI

    model = yeni_model().fit(d.loc[egitim, ozel], y[egitim])
    tahmin = model.predict(d.loc[test, ozel])

    hafta = d.index.isocalendar().week.astype(int)
    mevsim_tahmin = hafta[test].map(y[egitim].groupby(hafta[egitim]).mean()).fillna(y[egitim].mean()).values
    toplam = d["yagis_bugun"] + d["yagis_yarin"]
    dilim = pd.cut(toplam, YAGIS_DILIMLERI)
    kural_tahmin = dilim[test].map(y[egitim].groupby(dilim[egitim], observed=True).mean()).astype(float).values

    def olc(t):
        return {"MAE_log": round(float(mean_absolute_error(y[test], t)), 3),
                "R2": round(float(r2_score(y[test], t)), 3),
                "Spearman": round(float(spearmanr(y[test], t).statistic), 3)}

    sonuc = {"sel modeli (kullanılan)": olc(tahmin), "yalnızca yağış miktarı kuralı": olc(kural_tahmin),
             "yalnızca mevsim": olc(mevsim_tahmin)}

    # Seviyeler: eğitimde tahmin edilen oranın üst %20'si orta, üst %5'i yüksek
    egitim_oran = np.exp(model.predict(d.loc[egitim, ozel]))
    esik = {"orta": round(float(np.quantile(egitim_oran, 0.80)), 2),
            "yuksek": round(float(np.quantile(egitim_oran, 0.95)), 2)}
    test_oran = np.exp(tahmin)
    gercek = d.loc[test, "oran"].values
    seviye = np.where(test_oran >= esik["yuksek"], "yüksek", np.where(test_oran >= esik["orta"], "orta", "düşük"))
    tablo = {s: (round(float((seviye == s).mean()) * 100), round(float(gercek[seviye == s].mean()), 2))
             for s in ("düşük", "orta", "yüksek")}

    # Sel günlerini yakalama: testte gerçek oranın en yüksek %5'i
    sel_gunu = gercek >= np.quantile(gercek, 0.95)
    yakalama = {"yüksek dedi": round(float((seviye[sel_gunu] == "yüksek").mean()) * 100),
                "orta veya yüksek dedi": round(float((seviye[sel_gunu] != "düşük").mean()) * 100)}
    yanlis_alarm = round(float((~sel_gunu[seviye == "yüksek"]).mean()) * 100) if (seviye == "yüksek").any() else 0

    onem = permutation_importance(model, d.loc[test, ozel], y[test], n_repeats=5, random_state=0)
    sira = sorted(zip(ozel, onem.importances_mean), key=lambda t: -t[1])[:8]

    model.fit(d[ozel], y)
    MODEL.parent.mkdir(exist_ok=True)
    joblib.dump({"model": model, "ozellikler": ozel, "esik": esik, "ufuk_gun": 2,
                 "egitim": f"Chicago 311 sokakta su birikmesi ihbarları {d.index.min().date()} - {d.index.max().date()}",
                 "olusturma": date.today().isoformat(), "sklearn": sklearn.__version__}, MODEL)

    satirlar = [
        "# Sel (sokakta su birikmesi) risk modeli: değerlendirme",
        "",
        f"Eğitim {d.index.min().date()} - 2023, test {TEST_BASI[:4]} - {d.index.max().date()} "
        f"({egitim.sum()} / {test.sum()} gün). Hedef: o gün ve ertesi gün gelen \"sokakta su birikmesi\" "
        "ihbarı / son 1 yılın ortalaması.",
        "",
        "| Yöntem | MAE (log oran) | R² | Spearman |",
        "|---|---|---|---|",
        *[f"| {k} | {v['MAE_log']} | {v['R2']} | {v['Spearman']} |" for k, v in sonuc.items()],
        "",
        f"Risk eşikleri (tahmini oran): orta ≥ {esik['orta']}, yüksek ≥ {esik['yuksek']}.",
        "",
        "| Tahmin edilen seviye | Test günlerinin payı | O günlerde gerçekleşen ortalama oran |",
        "|---|---|---|",
        *[f"| {s} | %{p} | {o} |" for s, (p, o) in tablo.items()],
        "",
        f"Testteki en kötü %5 sel gününün %{yakalama['yüksek dedi']}'inde model \"yüksek\", "
        f"%{yakalama['orta veya yüksek dedi']}'inde \"orta veya yüksek\" dedi. "
        f"\"Yüksek\" dediği günlerin %{yanlis_alarm}'i bu en kötü %5'in dışında kaldı.",
        "",
        "En etkili özellikler (test setinde permütasyon önemi):",
        "",
        *[f"{i}. {SEL_OZELLIK_ADLARI.get(o, o)} ({v:.3f})" for i, (o, v) in enumerate(sira, 1)],
    ]
    (KOK / "sonuc_sel.md").write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    print("\n".join(satirlar))


if __name__ == "__main__":
    main()
