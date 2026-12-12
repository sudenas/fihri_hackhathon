# Fihri hackathon: akıllı altyapı arıza tespiti

Vatandaş fotoğraf + açıklama + GPS gönderir → YOLO arızayı bulur → aciliyet puanlanır → yakın ihbarlar kümelenir
→ 0–100 öncelik skoru → ilgili belediye biriminin panelinde sıralanır. Kod `hackathon_proje_1/` altında.

## Kim nerede çalışır
| Klasör | Sahibi | Dal | Ayrıntı |
|---|---|---|---|
| `backend/` | Kişi 1 (Sena) | `sena_kisi1` | `backend/app/main.py` başındaki not |
| `nlp/` | Kişi 2 (Ahmet) | `ahmet_kisi2` | `nlp/README.md` |
| `gis/` | Kişi 3 (Sudenas) | `sudenas_kisi3` | `gis/SOZLESME.md`, `gis/KISI3_NOTLAR.md` |
| `frontend/` | Kişi 4 (Zeynep) | `zeynep_kisi4` | `frontend/README.md` |
| `scripts/`, `configs/`, `notebooks/` | Sena | | YOLO verisi, eğitim, çukur karar kuralı |

- Herkes yalnız kendi klasörüne, kendi dalına yazar; main'e **PR ile** girilir.
- Başka birinin klasöründe değişiklik gerekiyorsa o dosyayı düzenleme: ilgili kişiye GitHub issue aç (etiket `kisi1`…`kisi4`).
- Bir modül hazır değilse sahte sürümü çalışır (`backend/app/sahte.py`, frontend `VITE_USE_MOCK=true`); akış kırılmaz.

## Oturum başında
Sana açılmış iş var mı bak: `gh issue list --label kisiN` (N = kendi numaran). Kapattığın issue'yu commit mesajında `Closes #<no>` ile an.

## Ortak sözlük
- Sınıflar: `configs/classes.txt`. Birim adları `scripts/cukur_karar.py > BIRIM` ile birebir aynı yazılır:
  `Fen İşleri Müdürlüğü`, `Su ve Kanalizasyon İdaresi`, `Elektrik / Aydınlatma Birimi`.
- Öncelik: P1 ≥ 75, P2 50–74, P3 < 50. Skor bileşenleri ve kurallar: `gis/SOZLESME.md`.

## API'ye dokunduysan (backend/ ya da gis/ çıktısı)
Panel bu uçları kullanır: `POST /ihbar`, `GET /panel/kumeler`, `GET /panel/kume/{id}`, `GET /panel/foto/{dosya}`.
Alan adı ya da JSON şekli değiştiyse, backend açıkken çalıştır:
```
python hackathon_proje_1/frontend/scripts/panel_kontrol.py --anahtar <PANEL_ANAHTARI> --foto <test.jpg>
```
`✗` satırı panelin bozulacağı yerdir; PR'dan önce düzelt ya da Kişi 4'e `kisi4` etiketli issue aç.
Panelin hangi alanı nasıl kullandığı: `frontend/README.md` > "Panelin kullandığı alanlar".
