// Backend ile tek temas noktası. VITE_USE_MOCK=true iken sahte veriyle çalışır;
// backend hazır olunca .env'de VITE_USE_MOCK=false yapmak yeterli.
import ornekKumeler from './mock/kumeler.json';

export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
export const MOCK = import.meta.env.VITE_USE_MOCK !== 'false';
export const HARITA_MERKEZI = (import.meta.env.VITE_HARITA_MERKEZI || '40.9905,29.029').split(',').map(Number);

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

/* ---------------- Gelen veriyi düzeltme ----------------
   Diğer modüllerden gelen JSON'daki küçük farklar (alan adı, birim yazımı, string sayı)
   paneli çökertmesin diye her backend yanıtı buradan geçer. Düzeltilen her fark konsola yazılır. */
const KANONIK_BIRIM = [
  [/fen/i, 'Fen İşleri Müdürlüğü'],
  [/su|ski|kanal/i, 'Su ve Kanalizasyon İdaresi'],
  [/elektrik|aydınlatma|aydinlatma/i, 'Elektrik / Aydınlatma Birimi'],
];
export function birimDuzelt(b) {
  if (!b) return b;
  const eslesen = KANONIK_BIRIM.find(([re]) => re.test(b));
  return eslesen ? eslesen[1] : b;
}
const seviyeHesapla = (s) => (s >= 75 ? 'P1' : s >= 50 ? 'P2' : 'P3');
const uyarilan = new Set();
function uyar(mesaj) {
  if (uyarilan.has(mesaj)) return;
  uyarilan.add(mesaj);
  console.warn(`[sözleşme] ${mesaj}`);
}

export function kumeDuzelt(k) {
  if (!k || typeof k !== 'object') return null;
  const tespitler = k.tespitler || k.analiz?.tespitler || (k.tespit ? [k.tespit] : []);
  const enlem = Number(k.enlem ?? k.lat ?? k.merkez?.enlem ?? k.merkez?.lat);
  const boylam = Number(k.boylam ?? k.lon ?? k.lng ?? k.merkez?.boylam ?? k.merkez?.lon);
  if (k.enlem == null) uyar('kümede "enlem"/"boylam" yok; başka adlardan okunmaya çalışıldı');
  const skor = Number(k.oncelik_skoru ?? 0);
  const birim = birimDuzelt(k.birim || tespitler[0]?.birim);
  if (k.birim && birim !== k.birim) uyar(`birim adı "${k.birim}" → "${birim}" olarak düzeltildi`);
  return {
    ...k,
    kume_id: k.kume_id ?? k.id,
    enlem, boylam, birim,
    sinif: k.sinif || tespitler[0]?.sinif,
    tespitler,
    oncelik_skoru: skor,
    oncelik_seviyesi: ['P1', 'P2', 'P3'].includes(k.oncelik_seviyesi) ? k.oncelik_seviyesi : seviyeHesapla(skor),
    bildirim_sayisi: Number(k.bildirim_sayisi ?? 1),
    bildirim_gonder: Boolean(k.bildirim_gonder),
    kok_neden_uyarilari: k.kok_neden_uyarilari || [],
  };
}

function listeDuzelt(veri) {
  const liste = Array.isArray(veri) ? veri : veri?.kumeler || veri?.items || [];
  if (!Array.isArray(veri)) uyar('GET /kumeler dizi döndürmedi; "kumeler" alanından okundu');
  return liste.map(kumeDuzelt).filter((k) => {
    if (!k || k.kume_id == null) { uyar(`kume_id'si olmayan kayıt atlandı: ${JSON.stringify(k)?.slice(0, 120)}`); return false; }
    if (!konumluMu(k)) uyar(`küme #${k.kume_id} konumsuz: listede kalır, haritada gösterilmez`);
    return true;
  });
}

export const konumluMu = (k) => Number.isFinite(k.enlem) && Number.isFinite(k.boylam);

// POST /ihbar yanıtı: { ihbar_id, analiz, aciliyet, kume } bekleniyor; düz gelirse de okunur.
function ihbarDuzelt(y) {
  const kume = y.kume || y;
  if (!y.kume) uyar('POST /ihbar yanıtında "kume" alanı yok; üst düzey alanlardan okundu');
  const tespitler = y.analiz?.tespitler || y.tespitler || [];
  return {
    ...y,
    ihbar_id: y.ihbar_id ?? y.id ?? kume.kume_id,
    analiz: { tespitler },
    aciliyet: y.aciliyet || {},
    kume: { ...kume, birim: birimDuzelt(kume.birim || tespitler[0]?.birim) },
  };
}

/* ---------------- Belediye paneli ---------------- */

/** GET /kumeler?birim= : birimin kümeleri, öncelik sırasıyla. birim boşsa hepsi. */
export async function getKumeler(birim = '') {
  if (MOCK) return siraliOncelik(mockOku().filter((k) => !birim || k.birim === birim));
  const q = birim ? `?birim=${encodeURIComponent(birim)}` : '';
  return siraliOncelik(listeDuzelt(await istek(`/kumeler${q}`)));
}

/** GET /kume/{id} : iş emri kartı. */
export async function getKume(id) {
  if (MOCK) return mockOku().find((k) => k.kume_id === id);
  return kumeDuzelt(await istek(`/kume/${id}`));
}

/* ---------------- Vatandaş uygulaması ---------------- */

/** POST /ihbar : multipart (foto, aciklama, enlem, boylam). */
export async function postIhbar({ foto, aciklama, enlem, boylam }) {
  if (MOCK) return mockIhbar({ foto, aciklama, enlem, boylam });
  const fd = new FormData();
  fd.append('foto', foto);
  fd.append('aciklama', aciklama);
  fd.append('enlem', String(enlem));
  fd.append('boylam', String(boylam));
  return ihbarDuzelt(await istek('/ihbar', { method: 'POST', body: fd }));
}

/* ---------------- Sahte (mock) backend ----------------
   Veri localStorage'da tutulur; böylece vatandaş sekmesinden gönderilen ihbar
   aynı tarayıcıdaki panel sekmesinde de görünür (demo için). */
const ANAHTAR = 'fihri_mock_kumeler';

function mockOku() {
  try {
    const s = localStorage.getItem(ANAHTAR);
    if (s) return JSON.parse(s);
  } catch { /* bozuksa sıfırdan başla */ }
  return structuredClone(ornekKumeler);
}
function mockYaz(liste) {
  localStorage.setItem(ANAHTAR, JSON.stringify(liste));
}
export function mockSifirla() {
  localStorage.removeItem(ANAHTAR);
}

// Fotoğrafı küçültüp data URL yapar (blob URL başka sekmede açılmaz).
async function kucukFoto(dosya, enFazla = 800) {
  const bmp = await createImageBitmap(dosya);
  const o = Math.min(1, enFazla / Math.max(bmp.width, bmp.height));
  const c = document.createElement('canvas');
  c.width = Math.round(bmp.width * o);
  c.height = Math.round(bmp.height * o);
  c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
  return { url: c.toDataURL('image/jpeg', 0.75), w: c.width, h: c.height };
}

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
  const liste = mockOku();
  const sinif = tahminSinif(aciklama);
  const birim = BIRIM[sinif] || 'Fen İşleri Müdürlüğü';
  const { url: fotoUrl, w, h } = await kucukFoto(foto);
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
  const aciliyet = { aciliyet_puani: aciliyetPuani, risk_ifadeleri: risk, celiski: false, celiski_aciklama: '' };

  const yeni = { enlem, boylam };
  const mevcut = liste.find((k) => anaKategori(k.sinif) === anaKategori(sinif) && metreFark(k, yeni) <= 15);
  let kume;
  if (mevcut) {
    mevcut.bildirim_sayisi += 1;
    mevcut.skor_bilesenleri.tekrar = Math.min(25, mevcut.skor_bilesenleri.tekrar + 5);
    const b = mevcut.skor_bilesenleri;
    mevcut.oncelik_skoru = b.hasar_siddeti + b.tekrar + b.kritik_yakinlik + b.aciliyet;
    mevcut.oncelik_seviyesi = seviye(mevcut.oncelik_skoru);
    mevcut.son_bildirim = new Date().toISOString();
    kume = mevcut;
  } else {
    const yakinlik = 8;
    const skor = SIDDET[sinif] + yakinlik + aciliyetPuani;
    kume = {
      kume_id: Math.max(...liste.map((k) => k.kume_id)) + 1,
      sinif, birim, enlem, boylam, bildirim_sayisi: 1,
      oncelik_skoru: skor, oncelik_seviyesi: seviye(skor),
      skor_bilesenleri: { hasar_siddeti: SIDDET[sinif], tekrar: 0, kritik_yakinlik: yakinlik, aciliyet: aciliyetPuani },
      kritik_yakinlik_puani: yakinlik, kritik_nokta: '—', kok_neden_uyarilari: [],
      foto_url: fotoUrl, tespitler: [tespit], aciliyet, aciklama,
      son_bildirim: new Date().toISOString(),
    };
    liste.push(kume);
  }
  kume.bildirim_gonder = kume.oncelik_skoru >= 75 || sinif === 'elektrik_arizasi' || sinif === 'cukur_derin_cokme';
  mockYaz(liste);

  return {
    ihbar_id: Date.now() % 100000, foto_url: fotoUrl, enlem, boylam, aciklama,
    analiz: { tespitler: [tespit] },
    aciliyet,
    kume: {
      kume_id: kume.kume_id, yeni_mi: !mevcut, bildirim_sayisi: kume.bildirim_sayisi,
      kritik_yakinlik_puani: kume.kritik_yakinlik_puani, kok_neden_uyarilari: kume.kok_neden_uyarilari,
      oncelik_skoru: kume.oncelik_skoru, oncelik_seviyesi: kume.oncelik_seviyesi,
      birim: kume.birim, bildirim_gonder: kume.bildirim_gonder, skor_bilesenleri: kume.skor_bilesenleri,
    },
  };
}
