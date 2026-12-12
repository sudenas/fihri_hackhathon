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
  tikali_mazgal: 'Tıkalı mazgal',
};

export const SEVIYE_RENK = { P1: '#d32f2f', P2: '#f57c00', P3: '#f2b705' };

// API'de öncelik kodu P1/P2/P3 olarak kalır (gis/SOZLESME.md); panelde çalışanın anlayacağı adlar gösterilir.
export const SEVIYE = {
  P1: { ad: 'Acil müdahale', kisa: 'Acil', aciklama: 'Hemen ekip yönlendirilmeli', aralik: '75–100' },
  P2: { ad: 'Öncelikli', kisa: 'Öncelikli', aciklama: 'Kısa sürede ele alınmalı', aralik: '50–74' },
  P3: { ad: 'Planlı', kisa: 'Planlı', aciklama: 'İş programına alınabilir', aralik: '0–49' },
};
// İklim riski seviyeleri (iklim/risk.py: dusuk | orta | yuksek)
export const RISK_AD = { dusuk: 'Düşük', orta: 'Orta', yuksek: 'Yüksek' };
export const seviyeAdi = (p) => SEVIYE[p]?.ad || p || '—';
export const seviyeKisa = (p) => SEVIYE[p]?.kisa || p || '—';

export const sinifAdi = (s) => SINIF_ADI[s] || s || 'Bilinmiyor';
