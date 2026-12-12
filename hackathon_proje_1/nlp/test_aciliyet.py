"""Aciliyet modülü test seti ve sonuç tablosu.

  python test_aciliyet.py             # BERTurk varsa hibrit, yoksa kural modu
  ACILIYET_BERT=0 python test_aciliyet.py   # yalnız kural modu
  (proje kökünden: python -m nlp.test_aciliyet)

Seviye: yüksek = 11-15, orta = 6-10, düşük = 0-5. Sonuç sonuclar.md dosyasına da yazılır.
Not: bu cümlelerin bir kısmı kural katmanı yazılırken kullanıldı; asıl ölçüt takımın yazdığı
cümlelerle yapılan gerçek testtir (egitim/aciliyet_egitim.ipynb, 6. hücre).
"""
from aciliyet import _yukle, aciliyet

# (açıklama, YOLO sınıfı, beklenen seviye, beklenen çelişki)
ORNEKLER = [
    # --- elektrik
    ("Okul önünde elektrik kablosu kopmuş, kıvılcım çıkıyor!", "elektrik_arizasi", "yuksek", False),
    ("Direk yola doğru eğilmiş, teller sarkıyor", "elektrik_arizasi", "yuksek", False),
    ("Sokak lambaları 3 gündür yanmıyor, gece çok karanlık", "elektrik_arizasi", "orta", False),
    ("TRAFODAN DUMAN ÇIKIYOR ACİL", "elektrik_arizasi", "yuksek", False),
    ("sokak lambasi yanmiyor", "elektrik_arizasi", "orta", False),
    # --- su
    ("Ana borudan su fışkırıyor, cadde göle döndü", "su_arizasi", "yuksek", False),
    ("Rögar kapağı yok, gece biri düşebilir", "su_arizasi", "yuksek", False),
    ("Kaldırım kenarından sürekli su akıyor, kaçak var galiba", "su_arizasi", "orta", False),
    ("Mazgal tıkalı, yağmurda su taşıyor", "su_arizasi", "orta", False),
    ("boru patladi her yer su", "su_arizasi", "yuksek", False),
    # --- çukur
    ("Yol çöktü, bir araç çukura battı", "cukur_derin_cokme", "yuksek", False),
    ("Hastane girişinde derin bir çukur var, ambulanslar zorlanıyor", "cukur_orta", "yuksek", False),
    ("Yolda orta büyüklükte bir çukur oluşmuş", "cukur_orta", "orta", False),
    ("Asfaltta küçük bir çukur var", "cukur_yuzeysel", "dusuk", False),
    ("Yaşlı bir teyze çukura takılıp düştü", "cukur_orta", "yuksek", False),
    ("Çukura girince lastiğim patladı", "cukur_orta", "orta", False),
    ("Yolda ufak bir çatlak var, bilginize", "cukur_yuzeysel", "dusuk", False),
    # --- kaldırım / tabela
    ("Kaldırım taşları kırık, yürürken takılıyoruz", "kaldirim_tabela_hasari", "dusuk", False),
    ("Kavşaktaki dur tabelası yıkılmış, sürücüler görmüyor", "kaldirim_tabela_hasari", "orta", False),
    ("Tabela biraz eğilmiş", "kaldirim_tabela_hasari", "dusuk", False),
    # --- çelişkiler
    ("Kablolar yerde, kıvılcım var", "cukur_orta", "yuksek", True),
    ("Borudan su fışkırıyor", "kaldirim_tabela_hasari", "yuksek", True),
    ("Yolda kocaman çukur var", "elektrik_arizasi", "orta", True),
    ("Rögar taşıyor, lağım kokuyor", None, "orta", True),
    # --- açıklama yok / belirsiz
    ("", "cukur_derin_cokme", "orta", False),
    ("", "cukur_yuzeysel", "dusuk", False),
    ("Lütfen ilgilenin", "su_arizasi", "orta", False),
    # --- sözlükte olmayan ifade (BERTurk'ün işi)
    ("Adam az kalsın ölüyordu, biri buna baksın artık", "elektrik_arizasi", "yuksek", False),
]


def seviye(p):
    return "yuksek" if p >= 11 else ("orta" if p >= 6 else "dusuk")


def main():
    mod = "BERTurk + kural" if _yukle() is not None else "yalnız kural (model yok)"
    satirlar, dogru_sev, dogru_cel = [], 0, 0
    for metin, yolo, bek_sev, bek_cel in ORNEKLER:
        r = aciliyet(metin, yolo)
        s_ok = seviye(r["aciliyet_puani"]) == bek_sev
        c_ok = r["celiski"] == bek_cel
        dogru_sev += s_ok
        dogru_cel += c_ok
        satirlar.append(
            f"| {metin or '(boş)'} | {yolo or '(yok)'} | {r['aciliyet_puani']} | {bek_sev} | "
            f"{'✓' if s_ok else '✗'} | {'evet' if r['celiski'] else 'hayır'} | {'✓' if c_ok else '✗'} |")
    n = len(ORNEKLER)
    cikti = "\n".join([
        f"# Aciliyet modülü test sonuçları ({mod})", "",
        f"- Aciliyet seviyesi doğruluğu: **{dogru_sev}/{n}** (%{100 * dogru_sev / n:.0f})",
        f"- Çelişki tespiti doğruluğu: **{dogru_cel}/{n}** (%{100 * dogru_cel / n:.0f})", "",
        "| Açıklama | YOLO sınıfı | Puan | Beklenen | Seviye | Çelişki | Doğru |",
        "|---|---|---|---|---|---|---|", *satirlar])
    print(cikti)
    with open("sonuclar.md", "w", encoding="utf-8") as f:
        f.write(cikti + "\n")


if __name__ == "__main__":
    main()
