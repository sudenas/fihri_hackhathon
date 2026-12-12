"""configs/ ve scripts/ içeriğini gömerek notebooks/egitim_colab.ipynb üretir.
Betik değişince tekrar çalıştır:  python scripts/notebook_olustur.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
cells = []


def md(t):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": t.strip("\n").splitlines(True)})


def code(t):
    cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
                  "source": t.strip("\n").splitlines(True)})


def embed(rel):
    txt = (ROOT / rel).read_text(encoding="utf-8")
    code(f"%%writefile /content/proje/{rel}\n{txt}")


md("""
# Hackathon Proje 1 – Akıllı Altyapı Arıza Tespiti (YOLO eğitimi)

**Çalışma zamanı → Çalışma zamanı türünü değiştir → T4 GPU** seçin, sonra hücreleri sırayla çalıştırın.

Sınıflar: `0 cukur_yuzeysel · 1 cukur_orta · 2 cukur_derin_cokme · 3 su_arizasi · 4 elektrik_arizasi · 5 kaldirim_tabela_hasari`

| Adım | Ne yapar | Süre (yaklaşık) |
|---|---|---|
| 1 | Kurulum + Drive | 1–2 dk |
| 2 | Betikleri yaz | anında |
| 3 | Veri indir (Hugging Face + Roboflow) | 15–30 dk |
| 4 | Birleştir, çukur alt sınıfları, dengeleme, augmentation | 5–15 dk |
| 5 | YOLO11s eğitimi (40 epoch) | ~2 saat (T4) |
| 6 | Değerlendirme + örnek JSON çıktısı | 2 dk |

**Roboflow anahtarı:** universe.roboflow.com'da ücretsiz hesap → Settings → API Keys → *Private API Key*.
Colab'da sol menü **🔑 Secrets** → `ROBOFLOW_API_KEY` adıyla ekleyin ve *Notebook access* açın.
Anahtar olmadan sadece çukur + (dron) elektrik verisi iner; su ve tabela/kaldırım sınıfları boş kalır.
""")

md("## 1) Kurulum ve Google Drive")
code("""
!nvidia-smi -L
!pip -q install ultralytics roboflow albumentations huggingface_hub pyyaml
import os
try:
    from google.colab import drive
    drive.mount('/content/drive')
    DRIVE = '/content/drive/MyDrive/hackathon_proje_1'
except Exception as e:  # izin verilmezse / zaman aşımı: Colab diskine yaz, sonda indir
    print('Drive bağlanamadı, çıktılar /content/cikti klasörüne yazılacak:', e)
    DRIVE = '/content/cikti'
os.makedirs(DRIVE, exist_ok=True)
os.makedirs('/content/proje/configs', exist_ok=True); os.makedirs('/content/proje/scripts', exist_ok=True)
""")

md("## 2) Yapılandırma ve betikler\n`sources.yaml` içinden veri kaynağı ekleyip çıkarabilir, sınıf eşleme kurallarını değiştirebilirsiniz.")
for f in ["configs/classes.txt", "configs/sources.yaml", "scripts/veri_indir.py",
          "scripts/birlestir_yolo.py", "scripts/egit.py", "scripts/cukur_karar.py", "scripts/tahmin.py"]:
    embed(f)

md("## 3) Veri setlerini indir")
code("""
import os
try:
    from google.colab import userdata
    os.environ['ROBOFLOW_API_KEY'] = userdata.get('ROBOFLOW_API_KEY')
    print('Roboflow anahtarı bulundu.')
except Exception as e:
    print('Roboflow anahtarı YOK -> sadece Hugging Face kaynakları inecek.', e)
%cd /content/proje
!python scripts/veri_indir.py --config configs/sources.yaml --out data/raw --only hf
# Roboflow ayrı: anahtar hatalıysa (Publishable 'rf_...' değil, PRIVATE anahtar gerekir) sadece bu satırı tekrar çalıştırın
!python scripts/veri_indir.py --config configs/sources.yaml --out data/raw --only roboflow
""")

md("## 4) Birleştir → YOLO formatı (0–5), çukur alt sınıfları, dengeleme, augmentation\nÇıktıdaki **eşleme** satırlarını kontrol edin: her kaynak sınıfının hangi hedefe gittiği yazılır (`None` = atıldı).")
code("""
%cd /content/proje
!python scripts/birlestir_yolo.py --raw data/raw --out data/processed/birlesik --config configs/sources.yaml
!cp data/processed/birlesik/rapor.json $DRIVE/veri_raporu.json
""")

md("### Örnek etiketleri görselleştir (doğru eşlendi mi?)")
code("""
import random, glob, cv2, matplotlib.pyplot as plt
names = open('/content/proje/configs/classes.txt').read().split()
renk = [(0,200,255),(0,140,255),(0,0,255),(255,120,0),(255,0,255),(0,200,0)]
imgs = random.sample(glob.glob('/content/proje/data/processed/birlesik/images/train/*.jpg'), 12)
fig, ax = plt.subplots(3, 4, figsize=(20, 14))
for a, p in zip(ax.flat, imgs):
    im = cv2.imread(p); h, w = im.shape[:2]
    for l in open(p.replace('/images/', '/labels/').replace('.jpg', '.txt')).read().splitlines():
        c, x, y, bw, bh = l.split(); c = int(c); x, y, bw, bh = map(float, (x, y, bw, bh))
        p1 = (int((x-bw/2)*w), int((y-bh/2)*h)); p2 = (int((x+bw/2)*w), int((y+bh/2)*h))
        cv2.rectangle(im, p1, p2, renk[c], 3); cv2.putText(im, names[c], p1, 0, 0.9, renk[c], 2)
    a.imshow(im[..., ::-1]); a.set_title(p.split('/')[-1][:45], fontsize=8); a.axis('off')
plt.tight_layout()
""")

md("## 5) Eğitim (YOLO11s)\nAğırlıklar doğrudan Drive'a yazılır; oturum düşerse alttaki *devam et* hücresini çalıştırın.\nDaha yüksek doğruluk için `--model yolov8m.pt --batch 8` deneyebilirsiniz (≈2 kat süre).")
code("""
%cd /content/proje
!python scripts/egit.py --data data/processed/birlesik/data.yaml --model yolo11s.pt --epochs 40 --batch 16 --project $DRIVE/runs --name altyapi_yolo11s
""")
md("### 5b) Kaldığı yerden devam (yarım kalan eğitim)\nÜstteki eğitim hücresini **çalıştırmayın**; önce 1, 2, 3 ve 4. adımları çalıştırın, sonra bu hücreyi.\n`last.pt` Drive'dan alınır; eğitim kaydedilen son epoch'tan devam eder ve sonuç Drive'a geri yazılır.")
code("""
import shutil, os
KAYIT = '/content/drive/MyDrive/hackathon_proje_1/runs/altyapi_yolo11s'
W = '/content/cikti/runs/altyapi_yolo11s/weights'   # last.pt içindeki kayıt yolu bu
os.makedirs(W, exist_ok=True)
shutil.copy(f'{KAYIT}/weights/last.pt', W)
%cd /content/proje
!python scripts/egit.py --data data/processed/birlesik/data.yaml --resume --project /content/cikti/runs --name altyapi_yolo11s
shutil.copytree('/content/cikti/runs/altyapi_yolo11s', KAYIT, dirs_exist_ok=True)
print('Drive güncellendi:', KAYIT)
""")

md("## 6) Değerlendirme ve örnek JSON çıktısı (karar kuralı + birim + talimat)")
code("""
from IPython.display import Image as Show, display
R = f'{DRIVE}/runs/altyapi_yolo11s'
for f in ['results.png', 'confusion_matrix_normalized.png', 'val_batch0_pred.jpg']:
    display(Show(f'{R}/{f}', width=900))
""")
code("""
import sys, glob, json, random
sys.path.insert(0, '/content/proje/scripts')
from ultralytics import YOLO
from tahmin import analiz
m = YOLO(f'{R}/weights/best.pt')
for p in random.sample(glob.glob('/content/proje/data/processed/birlesik/images/val/*.jpg'), 3):
    print(json.dumps(analiz(m, p), ensure_ascii=False, indent=2))
!mkdir -p $DRIVE/models && cp {R}/weights/best.pt $DRIVE/models/altyapi_best.pt && echo "Model kopyalandı: $DRIVE/models/altyapi_best.pt"
from google.colab import files; files.download(f'{R}/weights/best.pt')  # bilgisayara indir
""")

nb = {"nbformat": 4, "nbformat_minor": 5, "cells": cells,
      "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                   "kernelspec": {"name": "python3", "display_name": "Python 3"}}}
out = ROOT / "notebooks" / "egitim_colab.ipynb"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
print("yazıldı:", out)
