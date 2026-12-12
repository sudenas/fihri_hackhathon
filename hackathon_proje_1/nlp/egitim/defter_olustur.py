"""aciliyet_egitim.ipynb üretir."""
import json
cells = []
def md(t): cells.append({"cell_type": "markdown", "metadata": {}, "source": t.strip("\n").splitlines(True)})
def code(t): cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": t.strip("\n").splitlines(True)})

md("""
# Aciliyet modeli – BERTurk ince ayarı (Kişi 2)

Vatandaşın yazdığı ihbar metninden iki şey öğrenir:
- **aciliyet**: düşük / orta / yüksek → 0–15 puana çevrilir
- **kategori**: çukur / su / elektrik / kaldırım-tabela → fotoğrafla çelişki kontrolü

**Başlamadan:** Çalışma zamanı → Çalışma zamanı türünü değiştir → **T4 GPU**. Sonra hücreleri sırayla çalıştır (▶).

| Hücre | Süre |
|---|---|
| 1 Kurulum | 1–2 dk |
| 2 Veri | anında |
| 3 Model | 1 dk |
| 4 Eğitim | 10–15 dk |
| 5 Değerlendirme | anında |
| 6 Gerçek test | anında |
| 7 Deneme | anında |
| 8 Kaydet | 1 dk |
""")

md("## 1) Kurulum ve Google Drive")
code("""
!nvidia-smi -L
!pip -q install -U transformers scikit-learn
import os, json, random, numpy as np, torch
from google.colab import drive
try:
    drive.mount('/content/drive')
    CIKTI = '/content/drive/MyDrive/hackathon_proje_1/models/aciliyet_berturk'
except Exception as e:
    print('Drive bağlanamadı, model Colab diskine kaydedilecek (sonda indir):', e)
    CIKTI = '/content/aciliyet_berturk'
os.makedirs(CIKTI, exist_ok=True)
CIHAZ = 'cuda' if torch.cuda.is_available() else 'cpu'
print('Cihaz:', CIHAZ, '| Model klasörü:', CIKTI)
random.seed(42); np.random.seed(42); torch.manual_seed(42)
""")

md("## 2) Veri\nDrive'da `hackathon_proje_1/nlp/sikayet_veri.csv` varsa oradan okunur; yoksa dosya seçme penceresi açılır.")
code("""
import pandas as pd
DRIVE_CSV = '/content/drive/MyDrive/hackathon_proje_1/nlp/sikayet_veri.csv'
if os.path.exists(DRIVE_CSV):
    df = pd.read_csv(DRIVE_CSV, encoding='utf-8-sig')
else:
    from google.colab import files
    yuklenen = files.upload()               # sikayet_veri.csv seç
    df = pd.read_csv(list(yuklenen)[0], encoding='utf-8-sig')

df = df.dropna(subset=['metin', 'aciliyet', 'kategori'])
ACILIYET = ['dusuk', 'orta', 'yuksek']
KATEGORI = ['cukur', 'su', 'elektrik', 'kaldirim_tabela']
df = df[df.aciliyet.isin(ACILIYET) & df.kategori.isin(KATEGORI)]
df['y_acil'] = df.aciliyet.map(ACILIYET.index)
df['y_kat'] = df.kategori.map(KATEGORI.index)
egitim, dogrulama = df[df.bolum == 'train'], df[df.bolum == 'val']
print(f'Toplam {len(df)} | eğitim {len(egitim)} | doğrulama {len(dogrulama)}')
print(pd.crosstab(df.kategori, df.aciliyet))
""")

md("## 3) Model\nBERTurk gövdesi + iki sınıflandırma başı (aciliyet ve kategori). İki görev birlikte öğrenilir.")
code("""
import torch.nn as nn
from transformers import AutoTokenizer, AutoModel, get_linear_schedule_with_warmup

TEMEL = 'dbmdz/bert-base-turkish-cased'
MAX_UZUNLUK = 96
tok = AutoTokenizer.from_pretrained(TEMEL)

class AciliyetModel(nn.Module):
    def __init__(self, govde):
        super().__init__()
        self.govde = govde
        h = govde.config.hidden_size
        self.birak = nn.Dropout(0.2)
        self.bas_acil = nn.Linear(h, len(ACILIYET))
        self.bas_kat = nn.Linear(h, len(KATEGORI))
    def forward(self, input_ids, attention_mask):
        cls = self.govde(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state[:, 0]
        cls = self.birak(cls)
        return self.bas_acil(cls), self.bas_kat(cls)

model = AciliyetModel(AutoModel.from_pretrained(TEMEL)).to(CIHAZ)

def kodla(metinler):
    return tok(list(metinler), padding=True, truncation=True, max_length=MAX_UZUNLUK, return_tensors='pt')

def yiginlar(d, boyut, karistir):
    idx = np.arange(len(d))
    if karistir: np.random.shuffle(idx)
    for i in range(0, len(idx), boyut):
        p = d.iloc[idx[i:i + boyut]]
        k = kodla(p.metin)
        yield (k['input_ids'].to(CIHAZ), k['attention_mask'].to(CIHAZ),
               torch.tensor(p.y_acil.values, device=CIHAZ), torch.tensor(p.y_kat.values, device=CIHAZ))
print('Model hazır:', sum(p.numel() for p in model.parameters()) // 1_000_000, 'M parametre')
""")

md("## 4) Eğitim\nHer epoch sonunda doğrulama doğruluğu yazılır; en iyi epoch saklanır.")
code("""
EPOCH, YIGIN, OGRENME = 4, 32, 3e-5
opt = torch.optim.AdamW(model.parameters(), lr=OGRENME, weight_decay=0.01)
adim = EPOCH * ((len(egitim) + YIGIN - 1) // YIGIN)
plan = get_linear_schedule_with_warmup(opt, int(0.1 * adim), adim)
kayip_fn = nn.CrossEntropyLoss()
olcek = torch.cuda.amp.GradScaler(enabled=(CIHAZ == 'cuda'))

@torch.no_grad()
def tahmin_et(d):
    model.eval(); pa, pk = [], []
    for ids, mask, _, _ in yiginlar(d, 64, False):
        with torch.autocast(device_type='cuda', enabled=(CIHAZ == 'cuda')):
            a, k = model(ids, mask)
        pa.append(torch.softmax(a.float(), -1).cpu()); pk.append(torch.softmax(k.float(), -1).cpu())
    return torch.cat(pa).numpy(), torch.cat(pk).numpy()

en_iyi, en_iyi_durum = -1, None
for ep in range(1, EPOCH + 1):
    model.train(); toplam = 0
    for ids, mask, ya, yk in yiginlar(egitim, YIGIN, True):
        opt.zero_grad()
        with torch.autocast(device_type='cuda', enabled=(CIHAZ == 'cuda')):
            a, k = model(ids, mask)
            kayip = kayip_fn(a, ya) + 0.5 * kayip_fn(k, yk)
        olcek.scale(kayip).backward()
        olcek.unscale_(opt); nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        olcek.step(opt); olcek.update(); plan.step()
        toplam += kayip.item()
    pa, pk = tahmin_et(dogrulama)
    acc_a = (pa.argmax(1) == dogrulama.y_acil.values).mean()
    acc_k = (pk.argmax(1) == dogrulama.y_kat.values).mean()
    print(f'Epoch {ep}: kayıp {toplam:.1f} | doğrulama aciliyet %{100*acc_a:.1f} | kategori %{100*acc_k:.1f}')
    if acc_a + acc_k > en_iyi:
        en_iyi = acc_a + acc_k
        en_iyi_durum = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
model.load_state_dict(en_iyi_durum)
print('En iyi epoch yüklendi.')
""")

md("## 5) Değerlendirme (doğrulama seti)\nDoğrulamadaki arıza ifadeleri eğitimde hiç geçmez; bu skor ezberi değil genellemeyi ölçer. Grafik Drive'a da kaydedilir (sunum için).")
code("""
from sklearn.metrics import classification_report, confusion_matrix, ConfusionMatrixDisplay
import matplotlib.pyplot as plt
pa, pk = tahmin_et(dogrulama)
print('ACİLİYET\\n', classification_report(dogrulama.y_acil, pa.argmax(1), target_names=ACILIYET, digits=3))
print('KATEGORİ\\n', classification_report(dogrulama.y_kat, pk.argmax(1), target_names=KATEGORI, digits=3))
fig, ax = plt.subplots(1, 2, figsize=(12, 5))
ConfusionMatrixDisplay(confusion_matrix(dogrulama.y_acil, pa.argmax(1), normalize='true'),
                       display_labels=ACILIYET).plot(ax=ax[0], cmap='Blues', values_format='.2f', colorbar=False)
ax[0].set_title('Aciliyet'); ax[0].set_xlabel('Tahmin'); ax[0].set_ylabel('Gerçek')
ConfusionMatrixDisplay(confusion_matrix(dogrulama.y_kat, pk.argmax(1), normalize='true'),
                       display_labels=KATEGORI).plot(ax=ax[1], cmap='Greens', values_format='.2f', colorbar=False)
ax[1].set_title('Kategori'); ax[1].set_xlabel('Tahmin'); ax[1].set_ylabel('Gerçek')
plt.tight_layout(); plt.savefig(f'{CIKTI}/dogrulama_matrisi.png', dpi=150); plt.show()
""")

md("""
## 6) Gerçek test (takımın yazdığı cümleler)
Takım arkadaşlarının veriyi görmeden yazdığı cümleleri aşağıdaki listeye ekle: `(cümle, aciliyet, kategori)`.
Örnekler yer tutucu; kendi cümlelerinizle değiştirin. **Jüriye söylenecek asıl başarı rakamı bu hücreden çıkar.**
""")
code("""
GERCEK_TEST = [
    ("Okulun önündeki direkten kıvılcım çıkıyor, çocuklar korkuyor", "yuksek", "elektrik"),
    ("Sokağın başında küçük bir çukur var, acil değil", "dusuk", "cukur"),
    ("Mazgal tıkandı, yağmur yağınca yol göl oluyor", "orta", "su"),
    ("Dur tabelası yere devrilmiş, kavşakta araçlar durmuyor", "yuksek", "kaldirim_tabela"),
    # ↓ takımın cümlelerini buraya ekleyin
]
gt = pd.DataFrame(GERCEK_TEST, columns=['metin', 'aciliyet', 'kategori'])
gt['y_acil'] = gt.aciliyet.map(ACILIYET.index); gt['y_kat'] = gt.kategori.map(KATEGORI.index)
pa, pk = tahmin_et(gt)
gt['tahmin_acil'] = [ACILIYET[i] for i in pa.argmax(1)]
gt['tahmin_kat'] = [KATEGORI[i] for i in pk.argmax(1)]
print(f'Gerçek test ({len(gt)} cümle): aciliyet %{100*(gt.tahmin_acil == gt.aciliyet).mean():.0f} | '
      f'kategori %{100*(gt.tahmin_kat == gt.kategori).mean():.0f}')
gt[['metin', 'aciliyet', 'tahmin_acil', 'kategori', 'tahmin_kat']]
""")

md("## 7) Deneme\nİstediğin cümleyi yaz; 0–15 aciliyet puanı ve kategori çıkar. Demo / video için.")
code("""
PUAN = np.array([2.0, 8.0, 14.0])   # düşük / orta / yüksek merkezleri -> 0-15 puan

def dene(metin):
    pa, pk = tahmin_et(pd.DataFrame({'metin': [metin], 'y_acil': [0], 'y_kat': [0]}))
    puan = int(round(float(pa[0] @ PUAN)))
    return {'aciliyet_puani': puan, 'seviye': ACILIYET[pa[0].argmax()],
            'olasiliklar': {s: round(float(p), 2) for s, p in zip(ACILIYET, pa[0])},
            'kategori': KATEGORI[pk[0].argmax()], 'kategori_guven': round(float(pk[0].max()), 2)}

for m in ["Teller cızırdıyor, çocuklarımı dışarı çıkaramıyorum",
          "Yolda ufak bir çatlak var, bilginize",
          "Rögar kapağı yok, gece biri düşerse ölebilir"]:
    print(m, '->', dene(m))
""")
code("""
dene("Buraya kendi cümleni yaz")
""")

md("## 8) Kaydet\nModel Drive'daki `hackathon_proje_1/models/aciliyet_berturk/` klasörüne yazılır. Kişi 1 (backend) oradan alır; `aciliyet.py` bu klasörü okur.")
code("""
model.govde.save_pretrained(CIKTI)
tok.save_pretrained(CIKTI)
torch.save({'bas_acil': model.bas_acil.state_dict(), 'bas_kat': model.bas_kat.state_dict()}, f'{CIKTI}/baslar.pt')
json.dump({'temel': TEMEL, 'aciliyet': ACILIYET, 'kategori': KATEGORI, 'max_uzunluk': MAX_UZUNLUK,
           'puan_merkezleri': PUAN.tolist()}, open(f'{CIKTI}/etiketler.json', 'w'), ensure_ascii=False, indent=2)
!ls -la {CIKTI}
# Drive bağlı değilse zip'leyip indir:
if not CIKTI.startswith('/content/drive'):
    !cd /content && zip -qr aciliyet_berturk.zip aciliyet_berturk
    from google.colab import files; files.download('/content/aciliyet_berturk.zip')
""")

nb = {"cells": cells, "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
      "kernelspec": {"name": "python3", "display_name": "Python 3"}, "language_info": {"name": "python"}},
      "nbformat": 4, "nbformat_minor": 0}
json.dump(nb, open("aciliyet_egitim.ipynb", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("aciliyet_egitim.ipynb yazıldı,", len(cells), "hücre")
