# Hackathon Proje 1 – Akıllı Altyapı Arıza Tespiti ve Önceliklendirme

Vatandaş fotoğrafı + açıklama + GPS → YOLO (arıza türü + kutu) → çukur tadilat kuralı → NLP aciliyet →
PostGIS kümeleme → 0–100 öncelik skoru → birim kuyruğu ve bildirim → harita paneli.

## Klasörler
| Klasör | İçerik |
|---|---|
| `configs/classes.txt` | Ortak etiket sözlüğü (0–5) |
| `configs/sources.yaml` | Veri kaynakları, sınıf eşleme kuralları, çukur alt sınıf eşikleri, dengeleme ayarları |
| `scripts/veri_indir.py` | Hugging Face + Roboflow Universe indirme |
| `scripts/birlestir_yolo.py` | YOLO formatına çevirme, 0–5 eşleme, çukur alt sınıfı, dengeleme, augmentation |
| `scripts/egit.py` | YOLO11s / YOLOv8m eğitimi |
| `scripts/cukur_karar.py` | Alan oranı doğrulaması → tadilat talimatı, birim, şiddet puanı |
| `scripts/tahmin.py` | Model + karar kuralı → JSON |
| `scripts/notebook_olustur.py` | Yukarıdakileri gömerek Colab notebook'unu üretir |
| `notebooks/egitim_colab.ipynb` | **Colab'da çalıştırılacak dosya** |
| `models/` | Eğitilmiş `best.pt` buraya konacak |
| `nlp/` | Kişi 2 (Ahmet): aciliyet puanı (ince ayarlı BERTurk + kural katmanı) ve metin-fotoğraf çelişkisi. Ayrıntı: `nlp/README.md` |
| `backend/`, `frontend/`, `db/` | Adım 3–5 (FastAPI, React+Leaflet, PostGIS) – sırada |

## Sınıflar
| ID | Sınıf | Birim | Tadilat |
|---|---|---|---|
| 0 | cukur_yuzeysel | Fen İşleri | Soğuk Asfalt Yaması |
| 1 | cukur_orta | Fen İşleri | Sıcak Asfalt Kesme ve Silindir Sıkıştırma |
| 2 | cukur_derin_cokme | Fen İşleri | Zemin Etüdü / Altyapı Kontrolü + Sıcak Asfalt |
| 3 | su_arizasi | Su ve Kanalizasyon İdaresi | – |
| 4 | elektrik_arizasi | Elektrik / Aydınlatma | – |
| 5 | kaldirim_tabela_hasari | Fen İşleri | – |

## Veri kaynakları
**Hugging Face (anahtarsız):** RDD2022 YOLO sürümü (`ashmeera/rdd2022-yolo`, yalnız D40 çukur içeren görüntüler),
`Ryukijano/Pothole-detection-Yolov8`, `tuklu/potholes_garbage`, `ToXiN0/Powerlines-detection` (yalnız arızalı izolatör).

**Roboflow Universe (ücretsiz API anahtarı):** su kaçağı / boru patlağı / taşan-tıkalı mazgal (8 proje),
hasarlı direk / kablo / trafo (5 proje), hasarlı tabela / kırık kaldırım (5 proje), karışık kent sorunları (2 proje).
Tam liste: `configs/sources.yaml`.

## Çukur alt sınıfı nasıl atanıyor?
Genel çukur verilerinde şiddet etiketi yok; birleştirme betiği her çukur kutusu için:
- `r = kutu alanı / görüntü alanı` → `r < 0.010` yüzeysel, `< 0.045` orta, üstü derin/çökme
- kutu içi, çevresine göre belirgin koyuysa (kontrast > 0.30: su dolu / çökme dokusu) bir seviye yükseltir.

Bu, **kural tabanlı vekil (proxy) etiket**tir; jüri sunumunda böyle anlatılmalı. Sonradan 100–200 görüntü elle
düzeltilip yeniden eğitilirse kalite artar. Aynı eşikler `cukur_karar.py`'de çıkarım sonrası doğrulama için kullanılır.

## Colab'da eğitim
1. `notebooks/egitim_colab.ipynb` dosyasını colab.research.google.com → *Yükle* ile açın.
2. Çalışma zamanı → **T4 GPU**.
3. 🔑 Secrets → `ROBOFLOW_API_KEY` ekleyin.
4. Hücreleri sırayla çalıştırın. Model: `Drive/hackathon_proje_1/models/altyapi_best.pt`.

Betik değiştirirseniz notebook'u yeniden üretin: `python scripts/notebook_olustur.py`

## Yerel tahmin
```
.venv\Scripts\python scripts\tahmin.py --model models\altyapi_best.pt --img foto.jpg
```
