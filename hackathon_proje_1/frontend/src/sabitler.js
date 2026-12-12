// Birim adları scripts/cukur_karar.py > BIRIM ile birebir aynı olmalı.
export const BIRIMLER = [
  { ad: '', etiket: 'Tümü' },
  { ad: 'Fen İşleri Müdürlüğü', etiket: 'Fen İşleri' },
  { ad: 'Su ve Kanalizasyon İdaresi', etiket: 'Su İdaresi' },
  { ad: 'Elektrik / Aydınlatma Birimi', etiket: 'Elektrik' },
];

export const SINIF_ADI = {
  cukur_yuzeysel: 'Çukur (yüzeysel)',
  cukur_orta: 'Çukur (orta)',
  cukur_derin_cokme: 'Çukur (derin / çökme)',
  su_arizasi: 'Su arızası',
  elektrik_arizasi: 'Elektrik arızası',
  kaldirim_tabela_hasari: 'Kaldırım / tabela hasarı',
};

export const SEVIYE_RENK = { P1: '#d32f2f', P2: '#f57c00', P3: '#f2b705' };

export const sinifAdi = (s) => SINIF_ADI[s] || s || 'Bilinmiyor';
