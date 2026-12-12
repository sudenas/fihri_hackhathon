# nlp/ – Aciliyet analizi (Kişi 2 – Ahmet Daşlı)

Vatandaşın ihbar açıklamasından **0–15 aciliyet puanı** çıkarır ve metnin fotoğrafla
**çelişip çelişmediğini** kontrol eder. Backend (`backend/app/moduller.py`) bu modülü otomatik bulur;
bulamazsa `sahte.py` kullanılır.

```python
from nlp.aciliyet import aciliyet
aciliyet("Okul önünde kablo kopmuş, kıvılcım çıkıyor", "elektrik_arizasi")
# {"aciliyet_puani": 14, "risk_ifadeleri": ["kablo kopmuş", "kıvılcım", "okul önünde"],
#  "celiski": false, "celiski_aciklama": "", "seviye": "yuksek",
#  "metin_kategorisi": "elektrik", "kaynak": "berturk", "model_olasiliklari": {...}}
```

## Nasıl çalışıyor
1. **İnce ayarlı BERTurk** (`dbmdz/bert-base-turkish-cased`). Tek model, iki çıktı:
   aciliyet (düşük / orta / yüksek) ve metnin kategorisi (çukur / su / elektrik / kaldırım-tabela).
   Puan = olasılıkların ağırlıklı ortalaması (düşük 2, orta 8, yüksek 14).
2. **Kural katmanı** (`kurallar.py`): Türkçe risk ifadeleri sözlüğü.
   - Paneldeki `risk_ifadeleri` alanını üretir (açıklanabilirlik).
   - Güvenlik tabanı: hayati ifade (yangın, gaz, elektrik çarpması, yaralı) → en az 13;
     ciddi ifade (duman, kablo kopmuş, kıvılcım) → en az 11.
   - Metin arıza hakkında bilgi vermiyorsa ("lütfen ilgilenin") puan fotoğraftaki arızaya göre tabandan başlar.
   - Model yoksa tek başına çalışır (`kaynak: "kural"`), backend çökmez.
3. **Çelişki**: metnin kategorisi (model + anahtar kelime birlikte) YOLO sınıfıyla uyuşmuyorsa,
   ya da metin bir arıza bildirip fotoğrafta tespit yoksa `celiski: true` → "İnceleme gerekli".

## Kurulum
Model 442 MB olduğu için GitHub'da değil, Drive'da:
`hackathon_proje_1/models/aciliyet_berturk/` klasörünü indirip proje içinde **`models/aciliyet_berturk/`**
altına koyun (`baslar.pt`, `etiketler.json`, `model.safetensors`, `config.json`, `tokenizer*`).
Başka yerdeyse `.env` → `ACILIYET_MODEL_YOLU=...`. Modeli kapatmak için `ACILIYET_BERT=0`.
Ek paket gerekmez (`transformers`, `torch` backend gereksinimlerinde var).

## Sonuçlar
| Ölçüm | Aciliyet | Kategori |
|---|---|---|
| Doğrulama (474 cümle, **eğitimde hiç geçmeyen arıza ifadeleri**) | %92,0 | %92,2 |
| `test_aciliyet.py` (28 elle yazılmış cümle, model + kural) | %86 | çelişki %100 |
| Yalnız kural katmanı, aynı 28 cümle* | %96 | çelişki %100 |

\* Kural sözlüğü bu cümleler göz önünde yazıldığı için bu rakam iyimserdir.
**Asıl ölçüt:** takımın veriyi görmeden yazdığı cümleler → `egitim/aciliyet_egitim.ipynb`, 6. hücre.

## Veri
Hazır, etiketli Türkçe altyapı-şikâyet verisi bulunamadığı için **sentetik veri** üretildi
(`veri/veri_uret.py`, ifade havuzu `veri/ifadeler.py`):
- 3.000 cümle, 4 kategori × 3 aciliyet dengeli; 359 farklı arıza ifadesi, 14 cümle kalıbı, 40 elle yazılmış cümle
- Yazım çeşitliliği: büyük harf, Türkçe karaktersiz, yazım hatalı, noktalamasız
- Etiket kuralı: arızanın kendi tehlikesi; güçlü bağlam (okul önü, çocuk, yaralanma) yalnızca fiziksel
  tehlikeli arızalarda seviyeyi bir basamak yükseltir
- Doğrulama ayrımı **ifade bazlı**: doğrulamadaki ifadeler eğitimde geçmez (ezber değil genelleme ölçülür)
- 250 satır kontrol edildi; tespit edilen tutarsızlık (alakasız bağlamla yükseltme) kural düzeltilerek giderildi

## Dosyalar
| Dosya | İçerik |
|---|---|
| `aciliyet.py` | Ana fonksiyon (backend bunu çağırır) |
| `kurallar.py` | Risk ifadeleri sözlüğü, bağlam, kategori anahtar kelimeleri |
| `sahte_ihbar.py` | (İsteğe bağlı) EXIF konum/tarih kontrolü + aynı fotoğrafın tekrar gönderilmesi (dHash) |
| `test_aciliyet.py` | 28 cümlelik test + sonuç tablosu (`python -m nlp.test_aciliyet`) |
| `veri/` | Sentetik veri seti ve üretici |
| `egitim/aciliyet_egitim.ipynb` | Colab eğitim defteri (T4, ~2 dk) |

## Jüriye anlatırken
- Gerçek model: BERTurk ince ayarı, iki görevli (aciliyet + kategori).
- Kural: güvenlik tabanı ve açıklanabilir risk ifadeleri. Model kaçırsa bile "gaz kokusu" düşük puan alamaz.
- Sınırlılık: eğitim verisi sentetik; pilot uygulamada gerçek ihbarlarla yeniden eğitilecek.
