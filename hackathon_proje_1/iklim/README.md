# İklim risk modelleri (Kişi 1)

İki model, iklim etkenlerinden şehir altyapısındaki bozulmayı **önceden** tahmin eder (COP31'in iklim
uyumu gündemiyle uyumlu; resmî bir COP31 projesi değildir).

| Model | Soru | Girdi | Çıktı |
|---|---|---|---|
| `models/bozulma_risk.joblib` | Önümüzdeki 7 günde yollarda normalden ne kadar çukur çıkar? | Son 7/14/30/60 günün donma-çözülme, ıslak donma-çözülme, yağış, kar, sıcaklık + mevsim | oran (1 = normal hafta) ve seviye: düşük / orta / yüksek |
| `models/sel_risk.joblib` | Bugün ve yarın sokaklarda normalden ne kadar su birikir? | Bugünün ve yarının yağışı, en şiddetli saatlik yağış, önceki 3/7 günün yağışı, kar, sıcaklık, mevsim | oran (1 = normal gün) ve seviye |

## Veri

Türkiye'de tarihli ve konumlu çukur/su birikmesi şikâyeti içeren açık veri bulunamadı (İBB ve
diğer portallarda arandı). Bu yüzden kışı Karabük gibi donma-çözülmeli olan Chicago'nun açık verisi kullanıldı.

| Veri | Kaynak | Miktar |
|---|---|---|
| Çukur ihbarları | Chicago 311, `7as2-ds3y` (2011–2018) + `v6vf-nfxy` *Pothole in Street Complaint* (2018–bugün) | 992.004 ihbar, 2011–2026 |
| Sokakta su birikmesi | Chicago 311, `v6vf-nfxy` *Water On Street Complaint* | 82.701 ihbar, 2018–2026 |
| Geçmiş hava (eğitim) | Open-Meteo Historical Weather API (ERA5, CC BY 4.0), günlük + saatlik | 2010–2026 |
| Karabük hava (kullanım) | Open-Meteo Forecast API: son 92 gün + 16 gün tahmin | canlı |

Hepsi ücretsiz, anahtar gerekmez. Ham veri repoya girmez (`iklim/veri/`, `.gitignore`); `veri_indir.py` yeniden indirir.

## Nasıl eğitildi

1. **Günlük sayım:** her gün kaç ihbar geldiği (Socrata API'de sunucuda gruplanır, satırlar inmez).
2. **Hedef (oran):** sonraki 7 günün (sel: bugün + yarın) ihbarı / **son 1 yılın ortalaması**. Oran
   kullanmak, ihbar alışkanlığındaki yıllık değişimleri (COVID, yeni 311 sistemi) temizler ve modeli
   ihbar sayısı çok farklı olan Karabük'e taşınabilir yapar. Model `log(oran)` öğrenir.
3. **Özellikler** (`ozellikler.py`): donma-çözülme günü = en düşük < 0 °C ve en yüksek > 0 °C. Islak
   donma-çözülme = yağıştan sonraki 3 gün içinde donma-çözülme (çatlaktaki su donup genleşir).
4. **Model:** scikit-learn `HistGradientBoostingRegressor` (tablo verisi için gradient boosting).
5. **Zamana göre ayrım:** bozulma 2012–2021 eğitim / 2022–2026 test; sel 2019–2023 eğitim / 2024–2026 test.
   Model test yıllarını hiç görmez. Sonra son model tüm yıllarla yeniden eğitilip kaydedilir.
6. **Seviyeler:** eğitimde tahmin edilen oranın dağılımından. Bozulma: üst %50 orta, üst %20 yüksek.
   Sel: üst %20 orta, üst %5 yüksek.
7. **Karşılaştırma:** her model "yalnızca mevsim" ve (sel için) "yalnızca yağış miktarı" kuralıyla
   aynı test döneminde ölçülür.

Colab: `notebooks/iklim_risk_colab.ipynb` (T4 seçilebilir; bu modeller GPU kullanmaz, ~5 dk).
Yerelde: `python iklim/veri_indir.py && cd iklim && python egit.py && python egit_sel.py`.

## Sonuçlar (test dönemi, model görmediği yıllar)

Ayrıntı: `sonuc.md` (bozulma), `sonuc_sel.md` (sel).

**Bozulma** (1.800 test günü)

| Yöntem | R² | Spearman |
|---|---|---|
| hava + mevsim (kullanılan) | 0,69–0,70 | 0,86 |
| yalnızca mevsim | 0,70 | 0,88 |
| yalnızca hava | 0,54 | 0,76 |

Model "yüksek" dediği haftalarda çukur ihbarı normalin **~1,9 katı**, "düşük" dediğinde 0,6 katı.
**Dürüst not:** Chicago'da çukurların çoğu mevsimle açıklanıyor; hava mevsimin üstüne az bilgi ekliyor.
Değeri: nedeni göstermesi ve yerel ihbar geçmişi olmayan Karabük'te yalnızca hava verisiyle çalışması.

**Sel** (1.070 test günü)

| Yöntem | R² | Spearman |
|---|---|---|
| sel modeli (kullanılan) | 0,40 | 0,62 |
| yalnızca yağış miktarı kuralı | 0,31 | 0,51 |
| yalnızca mevsim | 0,03 | 0,24 |

Model "yüksek" dediği günlerde sokakta su ihbarı normalin **~4,5 katı**, "orta"da 1,9 katı. En kötü
%5 sel gününün %59'unda "orta veya yüksek" dedi. Burada hava gerçekten fark yaratıyor (mevsime göre çok daha iyi).
Denenen ama seçilmeyenler: bodruma su basması (R² < 0), kanal temizliği talebi (R² 0,23), üçü birlikte (R² 0,22).

## Kullanım (Kişi 3)

```python
from iklim import risk
s = risk.konum_riski()          # Karabük; risk.konum_riski(enlem, boylam) başka konum
s["bozulma"]["bugun"]           # {"tarih", "oran", "seviye"}
s["bozulma"]["nedenler"]        # son 14/30 günün donma-çözülme, yağış, kar özeti
s["sel"]["uc_gun_icinde_uyari"] # bugün/yarın/öbür gün orta veya yüksek sel riski var mı
s["sel"]["gunler"]              # [{"tarih", "yagis_mm", "saatlik_max_mm", "oran", "seviye"}]
```

Ağ ya da model dosyası yoksa `risk.RiskHatasi`. Ağsız test: `risk.tahmin_et(gunluk_df, saatlik_df)`.
Entegrasyon görevleri: `gis/KISI3_IKLIM_GOREVLERI.md`.

## Sınırlar

- Modeller Chicago'da eğitildi; Karabük'te doğrulanmadı (yerel veri yok). Oran ve seviye olarak sunulmalı, ihbar sayısı olarak değil.
- Open-Meteo hava verisi ~10–30 km çözünürlükte; mahalle farkını göstermez. Risk şehir geneli içindir.
- Sel modeli bodrum/su basması değil, sokakta su birikmesini tahmin eder.
