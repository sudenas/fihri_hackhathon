"""iklim/ betiklerini gömerek notebooks/bozulma_risk_colab.ipynb üretir.
Betik değişince tekrar çalıştır:  python iklim/notebook_olustur.py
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
# KentGözü – Bozulma risk modeli (iklim)

Yağış, kar ve **donma-çözülme döngülerinden** önümüzdeki 7 günde çukur ihbarlarının normale göre
ne kadar artacağını tahmin eder. GPU gerekmez; varsayılan (CPU) çalışma zamanı yeterli.

| Adım | Ne yapar | Süre |
|---|---|---|
| 1 | Kurulum + Drive | 1 dk |
| 2 | Betikleri yaz | anında |
| 3 | Veriyi indir | 1–3 dk |
| 4 | Eğit ve değerlendir | 1–2 dk |
| 5 | Grafik | anında |
| 6 | Modeli Drive'a kaydet / indir | anında |

**Veri kaynakları** (açık veri, anahtar gerekmez):
- Chicago 311 çukur ihbarları, 2011–bugün (~990 bin ihbar): City of Chicago Data Portal,
  `7as2-ds3y` (2011–2018) ve `v6vf-nfxy` (2018–bugün, *Pothole in Street Complaint*).
- Günlük hava: Open-Meteo Historical Weather API (ERA5, CC BY 4.0).

Türkiye'de tarihli ve konumlu çukur şikâyeti içeren açık veri bulunamadığı için Chicago kullanılıyor;
kışı Karabük gibi donma-çözülmeli. Model Karabük'e **yalnızca hava verisi** üzerinden aktarılır.
""")

md("## 1) Kurulum ve Google Drive")
code("""
!pip -q install pandas scikit-learn scipy joblib requests
import os
try:
    from google.colab import drive
    drive.mount('/content/drive')
    DRIVE = '/content/drive/MyDrive/hackathon_proje_1'
except Exception as e:
    print('Drive bağlanamadı, çıktılar /content/cikti klasörüne yazılacak:', e)
    DRIVE = '/content/cikti'
os.makedirs(DRIVE, exist_ok=True)
os.makedirs('/content/proje/iklim/veri', exist_ok=True); os.makedirs('/content/proje/models', exist_ok=True)
""")

md("## 2) Betikler")
for f in ["iklim/ozellikler.py", "iklim/veri_indir.py", "iklim/egit.py"]:
    embed(f)

md("## 3) Veriyi indir")
code("""
%cd /content/proje
!python iklim/veri_indir.py
""")

md("## 4) Eğit ve değerlendir\n2011–2021 ile eğitilir, 2022 ve sonrasında test edilir. Sonuç `iklim/sonuc.md` dosyasına da yazılır.")
code("""
%cd /content/proje/iklim
!python egit.py
""")

md("## 5) Test döneminde tahmin ve gerçek")
code("""
import sys; sys.path.insert(0, '/content/proje/iklim')
import joblib, numpy as np, matplotlib.pyplot as plt
from egit import veri_seti, TEST_BASI
d = veri_seti(); m = joblib.load('/content/proje/models/bozulma_risk.joblib')
t = d[d.index >= TEST_BASI]
tahmin = np.exp(m['model'].predict(t[m['ozellikler']]))   # son model tüm yıllarla eğitildi: yalnızca görsel amaçlı
plt.figure(figsize=(13, 4))
plt.plot(t.index, t['oran'].rolling(7).mean(), label='gerçek (7 gün ort.)', lw=1)
plt.plot(t.index, tahmin, label='model', lw=1)
for ad, e in m['esik'].items(): plt.axhline(e, ls='--', lw=0.8, c='gray')
plt.yscale('log'); plt.ylabel('ihbar / normal hafta'); plt.legend(); plt.title('Bozulma riski: sonraki 7 gün')
plt.tight_layout(); plt.show()
""")

md("## 6) Modeli kaydet\nBilgisayarda `hackathon_proje_1/models/bozulma_risk.joblib` olarak koyun.")
code("""
!mkdir -p $DRIVE/models && cp /content/proje/models/bozulma_risk.joblib $DRIVE/models/ && cp /content/proje/iklim/sonuc.md $DRIVE/models/bozulma_risk_sonuc.md
print('Drive:', DRIVE + '/models/bozulma_risk.joblib')
from google.colab import files; files.download('/content/proje/models/bozulma_risk.joblib')
""")

nb = {"nbformat": 4, "nbformat_minor": 5, "cells": cells,
      "metadata": {"colab": {"provenance": []}, "kernelspec": {"name": "python3", "display_name": "Python 3"}}}
out = ROOT / "notebooks" / "bozulma_risk_colab.ipynb"
out.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
print("yazıldı:", out)
