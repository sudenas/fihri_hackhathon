// Backend ile tek temas noktası. VITE_USE_MOCK=true iken sahte veriyle çalışır;
// backend hazır olunca .env'de VITE_USE_MOCK=false yapmak yeterli.
import ornekKumeler from './mock/kumeler.json';

export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
export const MOCK = import.meta.env.VITE_USE_MOCK !== 'false';

async function istek(yol, secenek) {
  const r = await fetch(`${API_URL}${yol}`, secenek);
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}: ${yol}`);
  return r.json();
}

// Backend göreli yol dönerse (/fotolar/12.jpg) API adresini başına ekle.
export function fotoAdresi(url) {
  if (!url) return null;
  if (/^(https?:|blob:|data:)/.test(url) || url.startsWith('/mock/')) return url;
  return `${API_URL}${url.startsWith('/') ? '' : '/'}${url}`;
}

const siraliOncelik = (liste) => [...liste].sort((a, b) => b.oncelik_skoru - a.oncelik_skoru);

/** GET /kumeler?birim= : birimin kümeleri, öncelik sırasıyla. birim boşsa hepsi. */
export async function getKumeler(birim = '') {
  if (MOCK) return siraliOncelik(mockKumeler.filter((k) => !birim || k.birim === birim));
  const q = birim ? `?birim=${encodeURIComponent(birim)}` : '';
  return siraliOncelik(await istek(`/kumeler${q}`));
}

/** GET /kume/{id} : iş emri kartı. */
export async function getKume(id) {
  if (MOCK) return structuredClone(mockKumeler.find((k) => k.kume_id === id));
  return istek(`/kume/${id}`);
}

/** POST /ihbar : multipart (foto, aciklama, enlem, boylam). */
export async function postIhbar({ foto, aciklama, enlem, boylam }) {
  if (MOCK) return mockIhbar({ foto, aciklama, enlem, boylam });
  const fd = new FormData();
  fd.append('foto', foto);
  fd.append('aciklama', aciklama);
  fd.append('enlem', String(enlem));
  fd.append('boylam', String(boylam));
  return istek('/ihbar', { method: 'POST', body: fd });
}

/** POST /ihbar yanıtını iş emri kartının beklediği küme şekline çevirir. */
export function ihbarSonucuKume(sonuc) {
  const tespitler = sonuc.analiz?.tespitler || [];
  return {
    ...sonuc.kume,
    sinif: tespitler[0]?.sinif,
    enlem: sonuc.enlem,
    boylam: sonuc.boylam,
    aciklama: sonuc.aciklama,
    foto_url: sonuc.foto_url,
    tespitler,
    aciliyet: sonuc.aciliyet,
  };
}

/* ---------------- Sahte (mock) backend ---------------- */
let mockKumeler = structuredClone(ornekKumeler);

const TALIMAT = {
  cukur_yuzeysel: 'Soğuk Asfalt Yaması',
  cukur_orta: 'Sıcak Asfalt Kesme ve Silindir Sıkıştırma',
  cukur_derin_cokme: 'Zemin Etüdü / Altyapı Kontrolü + Sıcak Asfalt',
};
const BIRIM = {
  su_arizasi: 'Su ve Kanalizasyon İdaresi',
  elektrik_arizasi: 'Elektrik / Aydınlatma Birimi',
};
const SIDDET = { cukur_yuzeysel: 15, cukur_orta: 25, cukur_derin_cokme: 38, su_arizasi: 34, elektrik_arizasi: 40, kaldirim_tabela_hasari: 18 };
const RISK = { 'kıvılcım': 5, 'açık kablo': 5, 'su fışkırıyor': 4, 'araç battı': 5, 'okul önü': 4, 'yaşlı düştü': 4, 'hastane': 4, 'çocuk': 3 };

function tahminSinif(metin) {
  const t = metin.toLocaleLowerCase('tr');
  if (/kıvılcım|kablo|elektrik|direk|lamba|trafo/.test(t)) return 'elektrik_arizasi';
  if (/su |su$|boru|patla|kanal|mazgal|fışkır|sızı/.test(t)) return 'su_arizasi';
  if (/kaldırım|tabela/.test(t)) return 'kaldirim_tabela_hasari';
  if (/derin|çök|battı/.test(t)) return 'cukur_derin_cokme';
  if (/küçük|hafif/.test(t)) return 'cukur_yuzeysel';
  return 'cukur_orta';
}

function metreFark(a, b) {
  const R = 6371000, r = Math.PI / 180;
  const dLat = (b.enlem - a.enlem) * r, dLon = (b.boylam - a.boylam) * r;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.enlem * r) * Math.cos(b.enlem * r) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}
const anaKategori = (s) => (s.startsWith('cukur') ? 'cukur' : s);
const seviye = (s) => (s >= 75 ? 'P1' : s >= 50 ? 'P2' : 'P3');

async function mockIhbar({ foto, aciklama, enlem, boylam }) {
  await new Promise((r) => setTimeout(r, 900)); // model çalışıyormuş gibi
  const sinif = tahminSinif(aciklama);
  const birim = BIRIM[sinif] || 'Fen İşleri Müdürlüğü';
  let w = 640, h = 480;
  try { const bmp = await createImageBitmap(foto); w = bmp.width; h = bmp.height; } catch { /* yoksay */ }
  const bbox = [w * 0.3, h * 0.45, w * 0.7, h * 0.8].map((v) => Math.round(v));
  const tespit = {
    sinif, guven: 0.78, bbox, alan_orani: 0.14,
    ...(TALIMAT[sinif] && { tadilat_talimati: TALIMAT[sinif] }),
    birim, hasar_siddeti_puani: SIDDET[sinif],
    ...(sinif.startsWith('cukur') && { derinlik: { goreli: 0.55, seviye: 'orta', malzeme_kg: 70 } }),
  };
  const t = aciklama.toLocaleLowerCase('tr');
  const risk = Object.keys(RISK).filter((k) => t.includes(k));
  const aciliyetPuani = Math.min(15, 3 + risk.reduce((s, k) => s + RISK[k], 0));

  const yeni = { enlem, boylam };
  const mevcut = mockKumeler.find((k) => anaKategori(k.sinif) === anaKategori(sinif) && metreFark(k, yeni) <= 15);
  let kume;
  if (mevcut) {
    mevcut.bildirim_sayisi += 1;
    mevcut.skor_bilesenleri.tekrar = Math.min(25, mevcut.skor_bilesenleri.tekrar + 5);
    const b = mevcut.skor_bilesenleri;
    mevcut.oncelik_skoru = b.hasar_siddeti + b.tekrar + b.kritik_yakinlik + b.aciliyet;
    mevcut.oncelik_seviyesi = seviye(mevcut.oncelik_skoru);
    kume = mevcut;
  } else {
    const yakinlik = 8;
    const skor = SIDDET[sinif] + 0 + yakinlik + aciliyetPuani;
    kume = {
      kume_id: Math.max(...mockKumeler.map((k) => k.kume_id)) + 1,
      sinif, birim, enlem, boylam, bildirim_sayisi: 1,
      oncelik_skoru: skor, oncelik_seviyesi: seviye(skor),
      skor_bilesenleri: { hasar_siddeti: SIDDET[sinif], tekrar: 0, kritik_yakinlik: yakinlik, aciliyet: aciliyetPuani },
      kritik_yakinlik_puani: yakinlik, kritik_nokta: '—', kok_neden_uyarilari: [],
      foto_url: URL.createObjectURL(foto), tespitler: [tespit],
      aciliyet: { aciliyet_puani: aciliyetPuani, risk_ifadeleri: risk, celiski: false, celiski_aciklama: '' },
      aciklama, son_bildirim: new Date().toISOString(),
    };
    mockKumeler.push(kume);
  }
  kume.bildirim_gonder = kume.oncelik_skoru >= 75 || sinif === 'elektrik_arizasi' || sinif === 'cukur_derin_cokme';

  return {
    ihbar_id: Date.now(), foto_url: URL.createObjectURL(foto), enlem, boylam, aciklama,
    analiz: { tespitler: [tespit] },
    aciliyet: { aciliyet_puani: aciliyetPuani, risk_ifadeleri: risk, celiski: false, celiski_aciklama: '' },
    kume: {
      kume_id: kume.kume_id, yeni_mi: !mevcut, bildirim_sayisi: kume.bildirim_sayisi,
      kritik_yakinlik_puani: kume.kritik_yakinlik_puani, kok_neden_uyarilari: kume.kok_neden_uyarilari,
      oncelik_skoru: kume.oncelik_skoru, oncelik_seviyesi: kume.oncelik_seviyesi,
      birim: kume.birim, bildirim_gonder: kume.bildirim_gonder, skor_bilesenleri: kume.skor_bilesenleri,
    },
  };
}
