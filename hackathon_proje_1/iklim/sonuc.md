# Bozulma risk modeli: değerlendirme

Eğitim 2012-01-01 - 2021, test 2022 - 2026-12-05 (3653 / 1800 gün). Hedef: sonraki 7 gündeki çukur ihbarı / son 1 yılın haftalık ortalaması.

| Yöntem | MAE (log oran) | R² | Spearman |
|---|---|---|---|
| hava + mevsim (kullanılan model) | 0.246 | 0.688 | 0.856 |
| yalnızca mevsim | 0.254 | 0.701 | 0.879 |
| yalnızca hava | 0.314 | 0.537 | 0.759 |

Risk eşikleri (tahmini oran): orta ≥ 0.78, yüksek ≥ 1.27.

| Tahmin edilen seviye | Test günlerinin payı | O günlerde gerçekleşen ortalama oran |
|---|---|---|
| düşük | %46 | 0.61 |
| orta | %36 | 1.22 |
| yüksek | %18 | 1.93 |

Yorum: Chicago'da ihbarların çoğu mevsimle açıklanıyor (her bahar artış). Hava, mevsimin üstüne az bilgi ekliyor; asıl değeri nedenini göstermesi (ıslak donma-çözülme, kar) ve yerel ihbar geçmişi olmayan bir şehirde (Karabük) yalnızca hava verisiyle çalışabilmesi.

En etkili özellikler (test setinde permütasyon önemi):

1. mevsim, yılın günü (sin) (1.282)
2. ortalama sıcaklık, son 30 gün (0.088)
3. gün boyu donlu gün, son 30 gün (0.031)
4. yağış (mm), son 60 gün (0.025)
5. yağış (mm), son 30 gün (0.015)
6. ıslak donma-çözülme günü, son 60 gün (0.013)
7. ıslak donma-çözülme günü, son 14 gün (0.012)
8. mevsim, yılın günü (cos) (0.011)
