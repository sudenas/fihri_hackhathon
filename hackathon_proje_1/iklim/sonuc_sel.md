# Sel (sokakta su birikmesi) risk modeli: değerlendirme

Eğitim 2019-10-14 - 2023, test 2024 - 2026-12-05 (1540 / 1070 gün). Hedef: o gün ve ertesi gün gelen "sokakta su birikmesi" ihbarı / son 1 yılın ortalaması.

| Yöntem | MAE (log oran) | R² | Spearman |
|---|---|---|---|
| sel modeli (kullanılan) | 0.614 | 0.404 | 0.623 |
| yalnızca yağış miktarı kuralı | 0.682 | 0.308 | 0.513 |
| yalnızca mevsim | 0.804 | 0.03 | 0.237 |

Risk eşikleri (tahmini oran): orta ≥ 0.98, yüksek ≥ 2.79.

| Tahmin edilen seviye | Test günlerinin payı | O günlerde gerçekleşen ortalama oran |
|---|---|---|
| düşük | %79 | 0.74 |
| orta | %17 | 1.9 |
| yüksek | %5 | 4.53 |

Testteki en kötü %5 sel gününün %37'inde model "yüksek", %59'inde "orta veya yüksek" dedi. "Yüksek" dediği günlerin %59'i bu en kötü %5'in dışında kaldı.

En etkili özellikler (test setinde permütasyon önemi):

1. bugünkü yağış (mm) (0.163)
2. mevsim (sin) (0.096)
3. bugünkü sıcaklık (0.087)
4. önceki 3 günün yağışı (mm) (0.084)
5. yarınki yağış (mm) (0.072)
6. bugün en şiddetli saatlik yağış (mm/saat) (0.049)
7. önceki 7 günün yağışı (mm) (0.034)
8. yarın en şiddetli saatlik yağış (mm/saat) (0.031)
