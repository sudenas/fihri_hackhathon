// Backend ile tek temas noktası (backend/app/main.py):
//   Vatandaş: POST /ihbar                       -> kısa onay {ihbar_no, durum, kategori, birim, mesaj}
//   Panel:    GET  /panel/kumeler?birim=        -> küme listesi (gis/sorgular.py > kumeleri_listele)
//             GET  /panel/kume/{id}             -> küme + ihbarlar + en_yakin_kritik_nokta (kume_detay)
//             GET  /panel/foto/{dosya}          -> fotoğraf (X-Panel-Anahtari başlığı ister)
// VITE_USE_MOCK=true iken aynı şekilde sahte veriyle çalışır.
import ornekKumeler from './mock/kumeler.json';

export const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '');
export const MOCK = import.meta.env.VITE_USE_MOCK !== 'false';
export const HARITA_MERKEZI = (import.meta.env.VITE_HARITA_MERKEZI || '41.2045,32.6225').split(',').map(Number);

/* ---------------- panel anahtarı ----------------
   Backend .env'deki PANEL_ANAHTARI. Panelde bir kez girilir, sekme kapanana dek sessionStorage'da durur. */
const ANAHTAR_KAYDI = 'fihri_panel_anahtari';
export const panelAnahtari = () => sessionStorage.getItem(ANAHTAR_KAYDI) || import.meta.env.VITE_PANEL_ANAHTARI || '';
export const panelAnahtariKaydet = (a) => (a ? sessionStorage.setItem(ANAHTAR_KAYDI, a) : sessionStorage.removeItem(ANAHTAR_KAYDI));

export class YetkiHatasi extends Error {}

async function istek(yol, secenek = {}, panel = false) {
  const headers = { ...(secenek.headers || {}) };
  if (panel && panelAnahtari()) headers['X-Panel-Anahtari'] = panelAnahtari();
  let r;
  try {
    r = await fetch(`${API_URL}${yol}`, { ...secenek, headers });
  } catch {
    throw new Error(`Backend'e ulaşılamadı (${API_URL})`);
  }
  if (r.status === 401) throw new YetkiHatasi('Panel anahtarı eksik ya da yanlış.');
  if (!r.ok) {
    let detay = '';
    try { const j = await r.json(); detay = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail); } catch { /* boş */ }
    throw new Error(detay || `${r.status} ${r.statusText}`);
  }
  return r;
}

/* ---------------- fotoğraf ----------------
   /panel/foto başlık istediği için <img src> doğrudan kullanılamaz: fetch -> blob URL. */
const fotoOnbellek = new Map();
export async function fotoGetir(yol) {
  if (!yol) return null;
  if (/^(https?:|blob:|data:)/.test(yol) || yol.startsWith('/mock/')) return yol;
  const tam = yol.startsWith('/') ? yol : `/${yol}`;
  if (!fotoOnbellek.has(tam)) {
    const p = istek(tam, {}, true).then(async (r) => URL.createObjectURL(await r.blob()));
    p.catch(() => fotoOnbellek.delete(tam));
    fotoOnbellek.set(tam, p);
  }
  return fotoOnbellek.get(tam);
}

/* ---------------- gelen veriyi panelin şekline çevirme ----------------
   İki kaynak var: backend/app/sahte.py (GIS gelmeden) ve gis/sorgular.py (PostGIS). Alan adları
   biraz farklı; ikisi de buradan geçer. Uyuşmazlıklar konsola "[sözleşme]" diye bir kez yazılır. */
const KANONIK_BIRIM = [
  [/fen/i, 'Fen İşleri Müdürlüğü'],
  [/su|ski|kanal/i, 'Su ve Kanalizasyon İdaresi'],
  [/elektrik|aydınlatma|aydinlatma/i, 'Elektrik / Aydınlatma Birimi'],
];
export function birimDuzelt(b) {
  if (!b) return b;
  const e = KANONIK_BIRIM.find(([re]) => re.test(b));
  return e ? e[1] : b;
}
const ANINDA = new Set(['elektrik_arizasi', 'cukur_derin_cokme']);
const seviyeHesapla = (s) => (s >= 75 ? 'P1' : s >= 50 ? 'P2' : 'P3');
const sayi = (v, varsayilan = 0) => (Number.isFinite(Number(v)) && v !== null && v !== '' ? Number(v) : varsayilan);
const uyarilan = new Set();
function uyar(m) {
  if (!uyarilan.has(m)) { uyarilan.add(m); console.warn(`[sözleşme] ${m}`); }
}
export const konumluMu = (k) => Number.isFinite(k.enlem) && Number.isFinite(k.boylam);

const KRITIK_TUR = { hastane: 'Hastane', okul: 'Okul', itfaiye: 'İtfaiye', ana_yol: 'Ana yol' };

export function kumeDuzelt(k) {
  if (!k || typeof k !== 'object') return null;
  const ihbarlar = (k.ihbarlar || []).map((i) => ({ ...i, foto_url: i.foto_url || i.foto_yolu }));
  const foto = k.foto_url || k.foto_yolu;
  // Kartta gösterilecek ihbar: küme fotoğrafına ait olan, yoksa en ağır hasarlı, eşitse en yenisi.
  const temsilci = ihbarlar.find((i) => foto && i.foto_url === foto)
    || [...ihbarlar].sort((a, b) => sayi(b.hasar_siddeti_puani) - sayi(a.hasar_siddeti_puani)
      || String(b.olusturma_zamani).localeCompare(String(a.olusturma_zamani)))[0];

  const n = sayi(k.bildirim_sayisi, ihbarlar.length || 1);
  const skor = sayi(k.oncelik_skoru);
  const sinif = k.sinif || temsilci?.sinif;
  const birim = birimDuzelt(k.birim);
  if (k.birim && birim !== k.birim) uyar(`birim adı "${k.birim}" → "${birim}"`);

  const tespit = temsilci
    ? [{ sinif: temsilci.sinif, guven: temsilci.guven, bbox: temsilci.bbox, alan_orani: temsilci.alan_orani,
      tadilat_talimati: temsilci.tadilat_talimati || k.tadilat_talimati, derinlik: temsilci.derinlik || k.derinlik }]
    : (k.tespitler || (k.derinlik || k.tadilat_talimati ? [{ sinif, tadilat_talimati: k.tadilat_talimati, derinlik: k.derinlik }] : []));

  const supheliIhbar = ihbarlar.filter((i) => supheliMi(i.sahte_kontrol)).length;
  const riskler = [...new Set(ihbarlar.flatMap((i) => i.risk_ifadeleri || []))];
  const celiskili = ihbarlar.filter((i) => i.celiski);
  // Backend (moduller.py) listede de verir: celiskili_ihbar_sayisi, inceleme_gerekli
  const celiskiSayisi = sayi(k.celiskili_ihbar_sayisi, celiskili.length);
  const inceleme = k.inceleme_gerekli ?? celiskiSayisi > 0;
  const kn = k.en_yakin_kritik_nokta;

  return {
    ...k,
    kume_id: k.kume_id ?? k.id,
    enlem: sayi(k.enlem, NaN),
    boylam: sayi(k.boylam, NaN),
    sinif, birim,
    bildirim_sayisi: n,
    oncelik_skoru: skor,
    oncelik_seviyesi: ['P1', 'P2', 'P3'].includes(k.oncelik_seviyesi) ? k.oncelik_seviyesi : seviyeHesapla(skor),
    // Liste ucu bu alanı döndürmüyor; kural gis/SOZLESME.md ile aynı.
    bildirim_gonder: k.bildirim_gonder ?? (skor >= 75 || ANINDA.has(sinif) || Boolean(k.aninda_bildirim)),
    skor_bilesenleri: k.skor_bilesenleri || {
      hasar_siddeti: sayi(k.hasar_siddeti_puani),
      tekrar: Math.min(25, (n - 1) * 5),
      kritik_yakinlik: sayi(k.kritik_yakinlik_puani),
      aciliyet: sayi(k.aciliyet_puani),
    },
    kok_neden_uyarilari: k.kok_neden_uyarilari || [],
    kritik_nokta: kn ? `${kn.ad || KRITIK_TUR[kn.tur] || kn.tur} (${(KRITIK_TUR[kn.tur] || kn.tur).toLocaleLowerCase('tr')}) · ${kn.mesafe_m} m` : k.kritik_nokta,
    foto_url: foto || temsilci?.foto_url,
    tespitler: tespit,
    aciliyet: k.aciliyet || {
      aciliyet_puani: sayi(k.aciliyet_puani),
      risk_ifadeleri: riskler,
      celiski: inceleme,
      celiski_aciklama: inceleme
        ? (celiskili[0]?.celiski_aciklama
          || `${celiskiSayisi || 'Bazı'} bildirimde açıklama ile fotoğraf uyuşmuyor; inceleme gerekli.`)
        : '',
    },
    celiskili_ihbar_sayisi: celiskiSayisi,
    inceleme_gerekli: inceleme,
    supheli_ihbar_sayisi: supheliIhbar,
    aciklama: k.aciklama || [...ihbarlar].reverse().find((i) => i.aciklama)?.aciklama,
    ihbarlar,
    son_bildirim: k.guncelleme_zamani || k.son_bildirim,
  };
}

function listeDuzelt(veri) {
  if (!Array.isArray(veri)) throw new Error('GET /panel/kumeler dizi döndürmedi');
  return veri.map(kumeDuzelt).filter((k) => {
    if (!k || k.kume_id == null) { uyar('kume_id/id olmayan kayıt atlandı'); return false; }
    if (!konumluMu(k)) uyar(`küme #${k.kume_id} konumsuz: listede kalır, haritada gösterilmez`);
    return true;
  });
}

const siraliOncelik = (liste) => [...liste].sort((a, b) => b.oncelik_skoru - a.oncelik_skoru);

/* ---------------- Belediye paneli ---------------- */

/** Tüm açık kümeler (birim boşsa hepsi), öncelik sırasıyla. */
export async function getKumeler(birim = '') {
  if (MOCK) {
    // Liste ucu gibi: ihbarlar olmadan, çelişki sayısı backend/app/sahte.py > _ozet gibi eklenir.
    const liste = mockOku().map(({ ihbarlar, en_yakin_kritik_nokta: _kn, ...k }) => {
      const n = ihbarlar.filter((i) => i.celiski).length;
      return kumeDuzelt({ ...k, celiskili_ihbar_sayisi: n, inceleme_gerekli: n > 0 });
    });
    return siraliOncelik(liste.filter((k) => !birim || k.birim === birim));
  }
  const q = birim ? `?birim=${encodeURIComponent(birim)}` : '';
  return siraliOncelik(listeDuzelt(await (await istek(`/panel/kumeler${q}`, {}, true)).json()));
}

/** İş emri kartı. */
export async function getKume(id) {
  if (MOCK) return kumeDuzelt(mockOku().find((k) => k.kume_id === id));
  return kumeDuzelt(await (await istek(`/panel/kume/${id}`, {}, true)).json());
}

/** GET /panel/inceleme : kümeye düşmeyen ihbarlar (fotoğrafta tespit yok ya da kayıt hatası), en yeni önce. */
export async function getInceleme() {
  const v = MOCK ? mockIncelemeOku() : await (await istek('/panel/inceleme', {}, true)).json();
  if (!Array.isArray(v)) throw new Error('GET /panel/inceleme dizi döndürmedi');
  return v.map((i) => ({
    ...i,
    enlem: sayi(i.enlem, NaN),
    boylam: sayi(i.boylam, NaN),
    aciliyet: i.aciliyet || {},
  })).sort((a, b) => String(b.zaman).localeCompare(String(a.zaman)));
}

/**
 * nlp/sahte_ihbar.py > kontrol çıktısından panel rozetleri.
 * EXIF yoksa ("dogrulanamadi") ihbar cezalandırılmaz: yalnızca soluk bilgi rozeti.
 */
export function sahteRozetleri(sk) {
  if (!sk) return [];
  const r = [];
  if (sk.konum_dogrulama === 'uyumsuz') {
    r.push({ tur: 'uyari', metin: `📍 Konum uyumsuz${sk.exif_mesafe_m != null ? ` (${Math.round(sk.exif_mesafe_m)} m)` : ''}`,
      aciklama: 'Fotoğrafın EXIF konumu ile gönderilen konum farklı.' });
  } else if (sk.konum_dogrulama === 'uyumlu') {
    r.push({ tur: 'iyi', metin: '📍 Konum doğrulandı', aciklama: 'Fotoğrafın EXIF konumu gönderilen konumla uyumlu.' });
  } else if (sk.konum_dogrulama === 'dogrulanamadi') {
    r.push({ tur: 'bilgi', metin: '📍 Konum doğrulanamadı', aciklama: 'Fotoğrafta EXIF konumu yok (WhatsApp vb. siler). Ceza değil, bilgi.' });
  }
  if (sk.tekrar_foto) r.push({ tur: 'uyari', metin: '🔁 Aynı fotoğraf daha önce gönderildi', aciklama: 'Algısal özet (dHash) önceki bir ihbarla eşleşti.' });
  if (sk.eski_foto) r.push({ tur: 'uyari', metin: `🕓 Eski fotoğraf${sk.foto_tarihi ? ` (${String(sk.foto_tarihi).slice(0, 10).replaceAll(':', '.')})` : ''}`, aciklama: 'Fotoğrafın çekim tarihi eski.' });
  return r;
}
export const supheliMi = (sk) => Boolean(sk && (sk.konum_dogrulama === 'uyumsuz' || sk.tekrar_foto || sk.eski_foto));

/** Harita katmanları: yoğun arıza bölgeleri (gis/yogun_bolgeler.py, DBSCAN) ve kritik noktalar (OSM). GeoJSON. */
const BOS_GEOJSON = { type: 'FeatureCollection', features: [] };
export async function getYogunBolgeler(birim = '') {
  if (MOCK) return mockYogunBolgeler(birim);
  const q = birim ? `?birim=${encodeURIComponent(birim)}` : '';
  const v = await (await istek(`/panel/yogun-bolgeler${q}`, {}, true)).json();
  return v?.features ? v : BOS_GEOJSON;
}
export async function getKritikNoktalar() {
  if (MOCK) return MOCK_KRITIK;
  const v = await (await istek('/panel/kritik-noktalar', {}, true)).json();
  return v?.features ? v : BOS_GEOJSON;
}

/* ---------------- Vatandaş uygulaması ---------------- */

/** POST /ihbar (multipart: foto, aciklama, enlem, boylam) -> {ihbar_no, durum, kategori?, birim?, mesaj} */
export async function postIhbar({ foto, aciklama, enlem, boylam }) {
  if (MOCK) return mockIhbar({ foto, aciklama, enlem, boylam });
  const fd = new FormData();
  fd.append('foto', foto);
  fd.append('aciklama', aciklama);
  fd.append('enlem', String(enlem));
  fd.append('boylam', String(boylam));
  return (await istek('/ihbar', { method: 'POST', body: fd })).json();
}

/* ---------------- Sahte (mock) backend ----------------
   Veri gis/sorgular.py > kume_detay() şeklinde localStorage'da tutulur; vatandaş sekmesinden
   gönderilen ihbar aynı tarayıcıdaki panel sekmesinde de görünür (demo için). */
const ANAHTAR = 'fihri_mock_kumeler_v4';

function mockOku() {
  try {
    const s = localStorage.getItem(ANAHTAR);
    if (s) return JSON.parse(s);
  } catch { /* bozuksa sıfırdan başla */ }
  return structuredClone(ornekKumeler);
}
const mockYaz = (liste) => localStorage.setItem(ANAHTAR, JSON.stringify(liste));

// Sahte kritik noktalar (gis/sorgular.py > kritik_noktalar şekli; Karabük demo verisine yakın)
const nokta = (tur, ad, enlem, boylam) => ({ type: 'Feature', properties: { tur, ad }, geometry: { type: 'Point', coordinates: [boylam, enlem] } });
const MOCK_KRITIK = { type: 'FeatureCollection', features: [
  nokta('hastane', 'KBÜ Eğitim ve Araştırma Hastanesi', 41.20460, 32.62750),
  nokta('okul', 'Karabük Anadolu Lisesi', 41.20850, 32.61920),
  nokta('okul', 'Atatürk İlkokulu', 41.20640, 32.62560),
  nokta('okul', 'Cumhuriyet Ortaokulu', 41.20380, 32.63600),
] };

// Sahte yoğun bölgeler: gis/yogun_bolgeler.py'ye benzer (75 m içinde en az 3 açık küme -> çokgen).
function mockYogunBolgeler(birim) {
  const ks = mockOku().filter((k) => k.durum === 'acik' && (!birim || k.birim === birim));
  const kalan = new Set(ks.map((k) => k.id));
  const bolgeler = [];
  for (const k of ks) {
    if (!kalan.has(k.id)) continue;
    const grup = ks.filter((x) => kalan.has(x.id) && metreFark(k, x) <= 75);
    if (grup.length < 3) continue;
    grup.forEach((x) => kalan.delete(x.id));
    const me = grup.reduce((s, x) => s + x.enlem, 0) / grup.length;
    const mb = grup.reduce((s, x) => s + x.boylam, 0) / grup.length;
    const r = 20 + Math.max(...grup.map((x) => metreFark({ enlem: me, boylam: mb }, x)));
    const halka = Array.from({ length: 25 }, (_, i) => {
      const a = (i / 24) * 2 * Math.PI;
      return [mb + (r * Math.cos(a)) / (111320 * Math.cos((me * Math.PI) / 180)), me + (r * Math.sin(a)) / 110540];
    });
    bolgeler.push({ type: 'Feature', geometry: { type: 'Polygon', coordinates: [halka] }, properties: {
      bolge_id: bolgeler.length + 1, ariza_sayisi: grup.length,
      bildirim_sayisi: grup.reduce((s, x) => s + x.bildirim_sayisi, 0),
      en_yuksek_oncelik_skoru: Math.max(...grup.map((x) => x.oncelik_skoru)),
      p1_sayisi: grup.filter((x) => x.oncelik_seviyesi === 'P1').length,
      kume_idler: grup.map((x) => x.id),
    } });
  }
  return { type: 'FeatureCollection', features: bolgeler };
}
export function mockSifirla() { localStorage.removeItem(ANAHTAR); localStorage.removeItem(INCELEME_ANAHTARI); }

// Sahte inceleme listesi (GET /panel/inceleme şekli)
const INCELEME_ANAHTARI = 'fihri_mock_inceleme_v1';
const dakikaOnce = (d) => new Date(Date.now() - d * 60e3).toISOString();
function mockIncelemeOku() {
  try {
    const s = localStorage.getItem(INCELEME_ANAHTARI);
    if (s) return JSON.parse(s);
  } catch { /* boş */ }
  return [
    { ihbar_id: 'b41c9e2a7d10', zaman: dakikaOnce(25), enlem: 41.20710, boylam: 32.62180,
      aciklama: 'Borudan su fışkırıyor, yol göle döndü', foto_url: '/mock/su.svg', inceleme_nedeni: 'tespit_yok',
      aciliyet: { aciliyet_puani: 12, seviye: 'yuksek', risk_ifadeleri: ['su fışkırıyor'], celiski: true,
        celiski_aciklama: 'Açıklama su arızası bildiriyor ama fotoğrafta arıza tespit edilmedi. İnceleme gerekli.' },
      sahte_kontrol: { konum_dogrulama: 'uyumlu', exif_mesafe_m: 18.4, foto_tarihi: null, eski_foto: false, tekrar_foto: false } },
    { ihbar_id: '7f02d1c88e3b', zaman: dakikaOnce(70), enlem: 41.19930, boylam: 32.63010,
      aciklama: 'Burada bir sorun var', foto_url: '/mock/kaldirim.svg', inceleme_nedeni: 'tespit_yok',
      aciliyet: { aciliyet_puani: 0, seviye: 'dusuk', risk_ifadeleri: [], celiski: false, celiski_aciklama: '' },
      sahte_kontrol: { konum_dogrulama: 'uyumsuz', exif_mesafe_m: 2350, foto_tarihi: '2025:06:14 10:22:05', eski_foto: true, tekrar_foto: true } },
  ];
}
const mockIncelemeYaz = (l) => localStorage.setItem(INCELEME_ANAHTARI, JSON.stringify(l));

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

const KATEGORI = { cukur_yuzeysel: 'cukur', cukur_orta: 'cukur', cukur_derin_cokme: 'cukur', su_arizasi: 'su', elektrik_arizasi: 'elektrik', kaldirim_tabela_hasari: 'kaldirim_tabela' };
const BIRIM = { cukur: 'Fen İşleri Müdürlüğü', kaldirim_tabela: 'Fen İşleri Müdürlüğü', su: 'Su ve Kanalizasyon İdaresi', elektrik: 'Elektrik / Aydınlatma Birimi' };
const KATEGORI_ADI = { cukur: 'Yol çukuru', su: 'Su arızası', elektrik: 'Elektrik / aydınlatma arızası', kaldirim_tabela: 'Kaldırım / tabela hasarı' };
const TALIMAT = { cukur_yuzeysel: 'Soğuk Asfalt Yaması', cukur_orta: 'Sıcak Asfalt Kesme ve Silindir Sıkıştırma', cukur_derin_cokme: 'Zemin Etüdü / Altyapı Kontrolü + Sıcak Asfalt' };
const SIDDET = { cukur_yuzeysel: 15, cukur_orta: 25, cukur_derin_cokme: 38, su_arizasi: 34, elektrik_arizasi: 40, kaldirim_tabela_hasari: 18 };
const RISK = { 'kıvılcım': 6, 'açık kablo': 6, 'kablo sark': 5, 'su fışkır': 5, 'patla': 4, 'araç battı': 5, 'kaza': 5, 'düştü': 4, 'okul': 3, 'hastane': 3, 'çocuk': 3, 'yaşlı': 3, 'gece': 2, 'acil': 2 };

function tahminSinif(metin) {
  const t = metin.toLocaleLowerCase('tr');
  if (/kıvılcım|kablo|elektrik|direk|lamba|trafo/.test(t)) return 'elektrik_arizasi';
  if (/(^|\s)su(\s|$)|boru|patla|kanal|mazgal|fışkır|sızı/.test(t)) return 'su_arizasi';
  if (/kaldırım|tabela/.test(t)) return 'kaldirim_tabela_hasari';
  if (/derin|çök|battı/.test(t)) return 'cukur_derin_cokme';
  if (/küçük|hafif/.test(t)) return 'cukur_yuzeysel';
  if (/çukur|asfalt|yol|göçük/.test(t)) return 'cukur_orta';
  return null; // ipucu yok: gerçek backend'deki "fotoğrafta tespit yok" durumu gibi inceleme listesine düşer
}
function metreFark(a, b) {
  const R = 6371000, r = Math.PI / 180;
  const dLat = (b.enlem - a.enlem) * r, dLon = (b.boylam - a.boylam) * r;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.enlem * r) * Math.cos(b.enlem * r) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

async function mockIhbar({ foto, aciklama, enlem, boylam }) {
  await new Promise((r) => setTimeout(r, 900)); // model çalışıyormuş gibi
  const liste = mockOku();
  const sinif = tahminSinif(aciklama);
  const kategori = KATEGORI[sinif];
  const { url, w, h } = await kucukFoto(foto);
  const t = aciklama.toLocaleLowerCase('tr');
  const risk = Object.keys(RISK).filter((k) => t.includes(k));
  const ap = Math.min(15, risk.reduce((s, k) => s + RISK[k], 0));
  const simdi = new Date().toISOString();
  const ihbarNo = Math.random().toString(16).slice(2, 14);
  // Tarayıcıda küçültülen fotoğrafın EXIF'i yok: gerçek backend'de de bu durumda "dogrulanamadi" döner.
  const sahteKontrol = { konum_dogrulama: 'dogrulanamadi', exif_mesafe_m: null, foto_tarihi: null, eski_foto: false, tekrar_foto: false };

  if (!sinif) {
    const l = mockIncelemeOku();
    l.unshift({ ihbar_id: ihbarNo, zaman: simdi, enlem, boylam, aciklama, foto_url: url, inceleme_nedeni: 'tespit_yok',
      aciliyet: { aciliyet_puani: ap, seviye: ap >= 11 ? 'yuksek' : ap >= 6 ? 'orta' : 'dusuk', risk_ifadeleri: risk, celiski: false, celiski_aciklama: '' },
      sahte_kontrol: sahteKontrol });
    mockIncelemeYaz(l);
    return { ihbar_no: ihbarNo, durum: 'inceleme',
      mesaj: 'İhbarınız alındı. Fotoğrafta arıza otomatik tespit edilemedi; ekiplerimiz elle inceleyecek.' };
  }
  const ihbar = {
    id: Date.now() % 1e6, foto_yolu: url, aciklama, sinif, guven: 0.78,
    bbox: [w * 0.3, h * 0.45, w * 0.7, h * 0.8].map(Math.round), alan_orani: 0.14,
    tadilat_talimati: TALIMAT[sinif] || null, hasar_siddeti_puani: SIDDET[sinif], aciliyet_puani: ap,
    risk_ifadeleri: risk, celiski: false, enlem, boylam, olusturma_zamani: simdi, sahte_kontrol: sahteKontrol,
    ...(kategori === 'cukur' && { derinlik: { goreli: 0.55, z_skoru: 3.3, seviye: 'orta', tahmini_derinlik_cm: 6, alan_m2: 0.5, malzeme_kg: 79 } }),
  };
  let k = liste.find((x) => x.kategori === kategori && x.durum === 'acik' && metreFark(x, ihbar) <= 15);
  if (k) {
    const n = k.bildirim_sayisi;
    k.enlem = (k.enlem * n + enlem) / (n + 1);
    k.boylam = (k.boylam * n + boylam) / (n + 1);
    k.bildirim_sayisi = n + 1;
    if (ihbar.hasar_siddeti_puani > k.hasar_siddeti_puani) {
      Object.assign(k, { sinif, hasar_siddeti_puani: ihbar.hasar_siddeti_puani, tadilat_talimati: ihbar.tadilat_talimati });
    }
    k.aciliyet_puani = Math.max(k.aciliyet_puani, ap);
    k.ihbarlar.push(ihbar);
  } else {
    const id = Math.max(0, ...liste.map((x) => x.id)) + 1;
    k = {
      id, kume_id: id, kategori, sinif, birim: BIRIM[kategori], enlem, boylam, bildirim_sayisi: 1,
      hasar_siddeti_puani: SIDDET[sinif], aciliyet_puani: ap, kritik_yakinlik_puani: 8,
      tadilat_talimati: ihbar.tadilat_talimati, kok_neden_uyarilari: [], durum: 'acik',
      olusturma_zamani: simdi, ihbarlar: [ihbar], en_yakin_kritik_nokta: null,
    };
    liste.push(k);
  }
  k.guncelleme_zamani = simdi;
  k.oncelik_skoru = Math.min(100, k.hasar_siddeti_puani + Math.min(25, (k.bildirim_sayisi - 1) * 5) + k.kritik_yakinlik_puani + k.aciliyet_puani);
  k.oncelik_seviyesi = seviyeHesapla(k.oncelik_skoru);
  mockYaz(liste);
  return {
    ihbar_no: ihbarNo, durum: 'iletildi',
    kategori: KATEGORI_ADI[kategori], birim: k.birim,
    mesaj: `İhbarınız alındı ve ${k.birim}'ne iletildi. Teşekkür ederiz.`,
  };
}
