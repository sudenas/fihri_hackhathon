"""iklim/ betiklerini gömerek notebooks/iklim_risk_colab.ipynb üretir.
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
# KentGözü – İklim risk modelleri (bozulma + sel)

İki model eğitilir:
1. **Bozulma riski:** yağış, kar ve **donma-çözülme döngülerinden** önümüzdeki 7 günde çukur
   ihbarlarının normale göre ne kadar artacağı.
2. **Sel riski:** günlük ve saatlik yağış tahmininden o gün ve ertesi gün **sokakta su birikmesi**
   ihbarlarının normale göre ne kadar artacağı ("sağanaktan önce mazgalları açın" uyarısı).

**Çalışma zamanı → Çalışma zamanı türünü değiştir → T4 GPU** seçilebilir. Bu modeller (gradient
boosting, tablo verisi) GPU kullanmaz, CPU'da da aynı sürede biter; T4 seçmek zarar vermez.

| Adım | Ne yapar | Süre |
|---|---|---|
| 1 | Kurulum + Drive | 1 dk |
| 2 | Betikleri yaz | anında |
| 3 | Veriyi indir | 2–4 dk |
| 4 | Bozulma modelini eğit | 1–2 dk |
| 5 | Sel modelini eğit | 1 dk |
| 6 | Grafikler | anında |
| 7 | Karabük için bugünkü risk (canlı hava tahmini) | anında |
| 8 | Modelleri Drive'a kaydet / indir | anında |

**Veri kaynakları** (açık veri, anahtar gerekmez):
- Chicago 311 çukur ihbarları, 2011–bugün (~990 bin ihbar): City of Chicago Data Portal,
  `7as2-ds3y` (2011–2018) ve `v6vf-nfxy` (2018–bugün, *Pothole in Street Complaint*).
- Chicago 311 sokakta su birikmesi ihbarları, 2018–bugün (~83 bin): `v6vf-nfxy`, *Water On Street Complaint*.
- Günlük ve saatlik hava: Open-Meteo Historical Weather API (ERA5, CC BY 4.0).
- Karabük tahmini: Open-Meteo Forecast API.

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
for f in ["iklim/ozellikler.py", "iklim/veri_indir.py", "iklim/egit.py", "iklim/egit_sel.py", "iklim/risk.py"]:
    embed(f)

md("## 3) Veriyi indir")
code("""
%cd /content/proje
!python iklim/veri_indir.py
""")

md("## 4) Bozulma modeli\n2011–2021 ile eğitilir, 2022 ve sonrasında test edilir. Sonuç `iklim/sonuc.md` dosyasına da yazılır.")
code("""
%cd /content/proje/iklim
!python egit.py
""")

md("## 5) Sel modeli\n2019–2023 ile eğitilir, 2024 ve sonrasında test edilir. Sonuç `iklim/sonuc_sel.md`.")
code("""
%cd /content/proje/iklim
!python egit_sel.py
""")

md("## 6) Grafik: test döneminde bozulma tahmini ve gerçek")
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

md("## 7) Karabük için bugünkü risk (canlı)\nOpen-Meteo'dan son 92 gün + 16 günlük tahmin alınır, iki model çalıştırılır.")
code("""
import sys, importlib; sys.path.insert(0, '/content/proje')
from iklim import risk; importlib.reload(risk)
s = risk.konum_riski()
b, l = s['bozulma'], s['sel']
print('Bozulma bugün:', b['bugun'], '\\nNedenler:', b['nedenler'])
print('Sonraki günler:', [(g['tarih'][5:], g['seviye']) for g in b['gunler']])
print('\\nSel, 3 gün içinde uyarı:', l['uc_gun_icinde_uyari'], '| en kötü gün:', l['en_kotu_gun'])
""")

md("## 8) Modelleri kaydet\nBilgisayarda `hackathon_proje_1/models/` altına koyun: `bozulma_risk.joblib`, `sel_risk.joblib`.")
code("""
!mkdir -p $DRIVE/models && cp /content/proje/models/bozulma_risk.joblib /content/proje/models/sel_risk.joblib $DRIVE/models/
!cp /content/proje/iklim/sonuc.md $DRIVE/models/bozulma_risk_sonuc.md && cp /content/proje/iklim/sonuc_sel.md $DRIVE/models/sel_risk_sonuc.md
print('Drive:', DRIVE + '/models/')
from google.colab import files
files.download('/content/proje/models/bozulma_risk.joblib'); files.download('/content/proje/models/sel_risk.joblib')
""")

nb = {"nbformat": 4, "nbformat_minor": 5, "cells": cells,
      "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                   "kernelspec": {"name": "python3", "display_name": "Python 3"}}}
out = ROOT / "notebooks" / "iklim_risk_colab.ipynb"
out.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
print("yazıldı:", out)
