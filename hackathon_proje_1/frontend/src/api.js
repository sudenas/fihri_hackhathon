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
export const panelAnahtari = () => sessionStorage.getItem(ANAHTAR_KAYDI) || '';

/* ---------------- oturumlar ----------------
   Personel: /panel/giris -> belirteç, sekme kapanınca biter (sessionStorage).
   Vatandaş: /hesap/giris | /hesap/kayit -> belirteç, telefonda kalır (localStorage, 30 gün). */
const PERSONEL_KAYDI = 'kentgozu_personel_oturum';
const VATANDAS_KAYDI = 'kentgozu_vatandas_oturum';
const oku = (depo, k) => { try { return JSON.parse(depo.getItem(k)); } catch { return null; } };
const yazKayit = (depo, k, v) => { try { if (v) depo.setItem(k, JSON.stringify(v)); else depo.removeItem(k); } catch { /* özel pencere */ } };
export const personelOturumu = () => oku(sessionStorage, PERSONEL_KAYDI);
export const vatandasOturumu = () => oku(localStorage, VATANDAS_KAYDI);
export const personelCikis = () => yazKayit(sessionStorage, PERSONEL_KAYDI, null);
export const vatandasCikis = () => yazKayit(localStorage, VATANDAS_KAYDI, null);
export const panelAnahtariKaydet = (a) => (a ? sessionStorage.setItem(ANAHTAR_KAYDI, a) : sessionStorage.removeItem(ANAHTAR_KAYDI));

export class YetkiHatasi extends Error {}

async function istek(yol, secenek = {}, panel = false, vatandas = false) {
  const headers = { ...(secenek.headers || {}) };
  const oturum = panel ? personelOturumu() : vatandas ? vatandasOturumu() : null;
  if (oturum?.belirtec) headers.Authorization = `Bearer ${oturum.belirtec}`;
  else if (panel && panelAnahtari()) headers['X-Panel-Anahtari'] = panelAnahtari();
  let r;
  try {
    r = await fetch(`${API_URL}${yol}`, { ...secenek, headers });
  } catch {
    throw new Error(`Backend'e ulaşılamadı (${API_URL})`);
  }
  if (r.status === 401) {
    let detay = '';
    try { detay = (await r.json()).detail; } catch { /* boş */ }
    throw new YetkiHatasi(typeof detay === 'string' && detay ? detay : 'Giriş gerekli.');
  }
  if (!r.ok) {
    let detay = '';
    try { const j = await r.json(); detay = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail); } catch { /* boş */ }
    const e = new Error(detay || `${r.status} ${r.statusText}`);
    e.status = r.status;
    e.rotaYok = r.status === 404 && (!detay || detay === 'Not Found'); // FastAPI: uç tanımlı değil
    throw e;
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
/** İhbar sahibi "düzeltilince SMS" istedi ve henüz gönderilmedi mi? */
export const smsBekliyor = (i) => Boolean((i.bildirim_izni || i.telefon_var) && !i.bildirim_gonderildi);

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
    durum: k.durum || 'acik',
    // Düzeltme ve geri bildirim (bkz. issue: cozuldu ucu, telefon). Backend vermezse ihbarlardan sayılır.
    // gis/sorgular.py telefonu döndürmez; ihbarda bildirim_izni + bildirim_gonderildi var.
    telefon_sayisi: sayi(k.telefon_sayisi, ihbarlar.filter((i) => smsBekliyor(i)).length),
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

/**
 * Kümeler (birim boşsa hepsi). durum: 'acik' (varsayılan, öncelik sırasıyla) ya da 'kapali' (düzeltilenler, en yeni önce).
 */
export async function getKumeler(birim = '', durum = 'acik') {
  let liste;
  if (MOCK) {
    // Liste ucu gibi: ihbarlar olmadan; çelişki ve telefon sayısı backend gibi eklenir.
    liste = mockOku().filter((k) => k.durum === durum).map(({ ihbarlar, en_yakin_kritik_nokta: _kn, ...k }) => {
      const n = ihbarlar.filter((i) => i.celiski).length;
      return kumeDuzelt({ ...k, celiskili_ihbar_sayisi: n, inceleme_gerekli: n > 0,
        telefon_sayisi: ihbarlar.filter((i) => i.telefon).length });
    }).filter((k) => !birim || k.birim === birim);
  } else {
    const q = new URLSearchParams({ ...(birim && { birim }), durum });
    liste = listeDuzelt(await (await istek(`/panel/kumeler?${q}`, {}, true)).json());
  }
  return durum === 'kapali'
    ? liste.sort((a, b) => String(b.cozulme_zamani).localeCompare(String(a.cozulme_zamani)))
    : siraliOncelik(liste);
}

/**
 * POST /panel/kume/{id}/cozuldu {not?}: belediye "Düzeltildi" işaretler. Küme kapanır (durum 'kapali'),
 * aynı noktaya sonra gelen ihbar yeni küme açar. Telefon bırakan vatandaşlar SMS kuyruğuna alınır.
 * Yanıt: {kume_id, durum: 'kapali', cozulme_zamani, sms_kuyruga_alinan}
 */
export async function kumeyiCoz(id, not = '') {
  // Backend iki adla da yazılmış oldu: POST /panel/kume/{id}/cozuldu {not} (şu anki main) ya da
  // /duzeltildi {cozum_notu}. Önce /cozuldu, uç yoksa /duzeltildi. Not iki adla da gönderilir.
  //   -> {kume_id, durum, cozulme_zamani, sms_kuyruga_alinan | bildirim_gonderilen, zaten_kapaliydi?}
  let r;
  if (MOCK) r = await mockKumeyiCoz(id, not);
  else {
    const secenek = { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ not: not || null, cozum_notu: not || null }) };
    try {
      r = await (await istek(`/panel/kume/${id}/cozuldu`, secenek, true)).json();
    } catch (e) {
      if (!e.rotaYok) throw e;
      r = await (await istek(`/panel/kume/${id}/duzeltildi`, secenek, true)).json();
    }
  }
  return { ...r, sms_sayisi: sayi(r.bildirim_gonderilen ?? r.sms_kuyruga_alinan, 0) };
}

/** İş emri kartı. */
export async function getKume(id) {
  if (MOCK) {
    // Backend gibi: numaralar panele verilmez, yalnızca kaç kişinin SMS istediği.
    const k = mockOku().find((x) => x.kume_id === id);
    if (!k) return null;
    const telefon_sayisi = k.ihbarlar.filter((i) => i.telefon).length;
    const olcum = Math.max(0, ...k.ihbarlar.map((i) => sayi(i.derinlik?.malzeme_kg, 0))) || null;
    return kumeDuzelt({ ...k, telefon_sayisi, karbon: karbonHesapla(k.sinif, olcum),
      ihbarlar: k.ihbarlar.map(({ telefon: _t, ...i }) => ({ ...i, telefon_var: Boolean(_t) })) });
  }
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
    r.push({ tur: 'uyari', ikon: 'konum', metin: `Konum uyumsuz${sk.exif_mesafe_m != null ? ` (${Math.round(sk.exif_mesafe_m)} m)` : ''}`,
      aciklama: 'Fotoğrafın EXIF konumu ile gönderilen konum farklı.' });
  } else if (sk.konum_dogrulama === 'uyumlu') {
    r.push({ tur: 'iyi', ikon: 'konum', metin: 'Konum doğrulandı', aciklama: 'Fotoğrafın EXIF konumu gönderilen konumla uyumlu.' });
  } else if (sk.konum_dogrulama === 'dogrulanamadi') {
    r.push({ tur: 'bilgi', ikon: 'konum', metin: 'Konum doğrulanamadı', aciklama: 'Fotoğrafta EXIF konumu yok (WhatsApp vb. siler). Ceza değil, bilgi.' });
  }
  if (sk.tekrar_foto) r.push({ tur: 'uyari', ikon: 'tekrar', metin: 'Aynı fotoğraf daha önce gönderildi', aciklama: 'Algısal özet (dHash) önceki bir ihbarla eşleşti.' });
  if (sk.eski_foto) r.push({ tur: 'uyari', ikon: 'saat', metin: `Eski fotoğraf${sk.foto_tarihi ? ` (${String(sk.foto_tarihi).slice(0, 10).replaceAll(':', '.')})` : ''}`, aciklama: 'Fotoğrafın çekim tarihi eski.' });
  return r;
}
export const supheliMi = (sk) => Boolean(sk && (sk.konum_dogrulama === 'uyumsuz' || sk.tekrar_foto || sk.eski_foto));

/* ---------------- İklim katmanı ----------------
   GET /panel/iklim[?senaryo=saganak] (Kişi 3, gis/iklim_katmani.py; modeller Kişi 1, iklim/risk.py)
   -> {bozulma: {bugun, gunler[16], nedenler, esik}, sel: {gunler, en_kotu_gun, uc_gun_icinde_uyari,
       oncelikli_noktalar}, senaryo, konum, guncelleme, hava_kaynagi}
   Uç henüz yoksa {yok: true} döner (kart gizlenir); 503 ise "İklim verisi alınamadı" hatası. */
export async function getIklim(senaryo = null) {
  if (MOCK) return mockIklim(senaryo);
  try {
    return await (await istek(`/panel/iklim${senaryo ? `?senaryo=${senaryo}` : ''}`, {}, true)).json();
  } catch (e) {
    if (e.rotaYok) return { yok: true };
    throw e;
  }
}

/** GET /panel/analiz?gun=7 (gis/analiz.py; iklim bölümü Kişi 3 Görev D, yoksa gösterilmez). */
export async function getAnaliz(gun = 7) {
  if (MOCK) return mockAnaliz(gun);
  return (await istek(`/panel/analiz?gun=${gun}`, {}, true)).json();
}

/* Karbon: gis/karbon.py > kume_karbonu ile aynı formül (sahte mod ve backend vermezse yedek).
   Katsayılar: sıcak asfalt yüzey tabakası 60 kg CO2e/t + serme 2,5 (Heidelberg Materials, Road to Net Zero:
   Asphalt); soğuk yama = sıcak x 0,6 (VARSAYIM, yayımlanmış EPD yok). Yoğunluk 2300 kg/m3, fire %15. */
const SICAK_KG_CO2E_TON = 60.0 + 2.5;
const SOGUK_KG_CO2E_TON = SICAK_KG_CO2E_TON * 0.6;
const ASFALT_YOGUNLUK = 2300, ASFALT_FIRE = 1.15;
const KARBON_DERINLIK_CM = { cukur_yuzeysel: 3, cukur_orta: 6, cukur_derin_cokme: 12 };
const KARBON_YONTEM = { cukur_yuzeysel: 'soguk', cukur_orta: 'sicak', cukur_derin_cokme: 'sicak' };
const malzemeKg = (sinif, alan) => alan * (KARBON_DERINLIK_CM[sinif] / 100) * ASFALT_YOGUNLUK * ASFALT_FIRE;
export function karbonHesapla(sinif, olcumKg = null) {
  if (!KARBON_DERINLIK_CM[sinif]) return null;
  const kg = olcumKg || malzemeKg(sinif, 0.5);
  const alan = kg / ((KARBON_DERINLIK_CM[sinif] / 100) * ASFALT_YOGUNLUK * ASFALT_FIRE);
  const co2 = (kg / 1000) * (KARBON_YONTEM[sinif] === 'soguk' ? SOGUK_KG_CO2E_TON : SICAK_KG_CO2E_TON);
  const derin = (malzemeKg('cukur_derin_cokme', alan) / 1000) * SICAK_KG_CO2E_TON;
  const y1 = (x) => Math.round(x * 10) / 10;
  return { malzeme_kg: Math.round(kg), yontem: KARBON_YONTEM[sinif], co2e_kg: y1(co2), beklerse_co2e_kg: y1(derin),
    erken_onarim_kazanci_kg: y1(Math.max(derin - co2, 0)),
    olcum: olcumKg ? 'derinlik modeli' : 'varsayılan alan (0,5 m²)',
    not: 'Yaklaşık; katsayılar kaynaklı, soğuk asfalt katsayısı varsayım.' };
}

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
// telefon: isteğe bağlı, yalnızca "düzeltildi" SMS'i için; bildirim_izni olmadan gönderilmez.
// Yanıt durum: 'iletildi' | 'inceleme' | 'soru' (yakında düzeltilmiş yer, bkz. ihbarYanitla) | 'eski_goruntu'
export async function postIhbar({ foto, aciklama, enlem, boylam, telefon, eposta, sorunTuru = 'otomatik' }) {
  if (MOCK) return mockIhbar({ foto, aciklama, enlem, boylam, telefon, sorunTuru });
  const fd = new FormData();
  fd.append('foto', foto);
  // 'tikali_mazgal': YOLO'da yok, sınıf vatandaşın seçimi; fotoğraf yalnızca kanıt (backend > sorun_turu)
  fd.append('sorun_turu', sorunTuru);
  fd.append('aciklama', aciklama);
  fd.append('enlem', String(enlem));
  fd.append('boylam', String(boylam));
  if (telefon) fd.append('telefon', telefon);
  if (eposta) fd.append('eposta', eposta);
  if (telefon || eposta) fd.append('bildirim_izni', 'true'); // KVKK onay kutusu işaretlenmeden gönderilmez
  return vatandasYanitDuzelt(await (await istek('/ihbar', { method: 'POST', body: fd }, false, true)).json());
}

/**
 * Vatandaş yanıtını tek şekle getirir (backend/app/main.py > ihbar_olustur, ihbar_yanit):
 *   durum: 'iletildi' | 'inceleme' | 'soru' (yakında düzeltilmiş yer) | 'eski_goruntu'
 *   soru ise: duzeltme_tarihi, soru (hazır metin), secenekler {evet, hayir, emin_degilim}
 */
const DURUM_ESLEME = { onay_gerekli: 'soru', kapandi: 'eski_goruntu' };
function vatandasYanitDuzelt(y) {
  return { ...y, durum: DURUM_ESLEME[y.durum] || y.durum, duzeltme_tarihi: y.duzeltme_tarihi || y.cozulme_zamani };
}

/**
 * POST /ihbar/{ihbar_no}/yanit {cevap}: "Bu yer X tarihinde düzeltildi; fotoğrafı bundan sonra mı çektiniz?"
 *   'evet'          -> yeniden bozulmuş: yeni iş (onceki_kume_id ile işaretli)
 *   'hayir'         -> eski görüntü: iş açılmaz ({durum: 'eski_goruntu'})
 *   'emin_degilim'  -> inceleme listesine
 */
export async function ihbarYanitla(ihbarNo, cevap) {
  if (MOCK) return vatandasYanitDuzelt(await mockIhbarYanitla(ihbarNo, cevap));
  const no = encodeURIComponent(ihbarNo);
  const gonder = (yol, govde) => istek(yol, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(govde) }).then((r) => r.json());
  const sonraMi = { evet: true, hayir: false, emin_degilim: null }[cevap];
  try {
    return vatandasYanitDuzelt(await gonder(`/ihbar/${no}/onay`, { sonra_mi: sonraMi }));
  } catch (e) {
    if (!e.rotaYok) throw e;
    return vatandasYanitDuzelt(await gonder(`/ihbar/${no}/yanit`, { cevap }));
  }
}

/** İnceleme kararı: POST /panel/inceleme/{id}/onayla (işe dönüştür) ya da /reddet. */
export async function incelemeKarar(ihbarId, karar) {
  if (MOCK) return mockIncelemeKarar(ihbarId, karar);
  return (await istek(`/panel/inceleme/${encodeURIComponent(ihbarId)}/${karar === 'onayla' ? 'onayla' : 'reddet'}`,
    { method: 'POST' }, true)).json();
}

/** E-posta -> küçük harf; geçersizse null (backend/app/bildirim.py > eposta_duzelt ile aynı kural). */
export function epostaDuzelt(girdi) {
  const e = String(girdi || '').trim().toLowerCase();
  return e.length <= 254 && /^[^@\s]{1,64}@[^@\s]{1,190}\.[a-z]{2,24}$/.test(e) ? e : null;
}

/** GET /kamu/karne?gun=30: herkese açık belediye karnesi (kişisel veri yok). */
export async function getKarne(gun = 30) {
  if (MOCK) return mockKarne(gun);
  return (await istek(`/kamu/karne?gun=${gun}`)).json();
}

function mockKarne(gun) {
  const bugun = new Date();
  const gunluk = Array.from({ length: gun }, (_, i) => {
    const d = new Date(bugun); d.setDate(d.getDate() - (gun - 1 - i));
    const gelen = 3 + ((i * 7) % 6), cozulen = Math.max(0, gelen - 1 - (i % 3));
    return { tarih: d.toISOString().slice(0, 10), gelen, cozulen };
  });
  const top = (a) => gunluk.reduce((s, g) => s + g[a], 0);
  return {
    donem_gun: gun, gelen_ihbar: top('gelen'), cozulen_is: top('cozulen'), acik_is: 22, ortalama_cozum_saat: 31.5,
    kamera_tespiti: 9, yapay_zeka_elenen: 2,
    birimler: [
      { birim: 'Fen İşleri Müdürlüğü', cozulen_is: 41, acik_is: 13, ortalama_cozum_saat: 36.2 },
      { birim: 'Su ve Kanalizasyon İdaresi', cozulen_is: 27, acik_is: 6, ortalama_cozum_saat: 22.8 },
      { birim: 'Elektrik / Aydınlatma Birimi', cozulen_is: 18, acik_is: 3, ortalama_cozum_saat: 12.4 },
    ],
    gunluk,
    son_duzeltilenler: [
      { tur: 'yol çukuru', birim: 'Fen İşleri Müdürlüğü', tarih: '12 Aralık' },
      { tur: 'su arızası', birim: 'Su ve Kanalizasyon İdaresi', tarih: '12 Aralık' },
      { tur: 'elektrik arızası', birim: 'Elektrik / Aydınlatma Birimi', tarih: '11 Aralık' },
    ],
    haftalik_cozum: [52, 47, 44, 39, 35, 31, 28, 24].map((h, i) => {
      const d = new Date(bugun); d.setDate(d.getDate() - d.getDay() + 1 - (7 - i) * 7);
      return { hafta_basi: d.toISOString().slice(0, 10), adet: 12 + i * 2, ortalama_saat: h };
    }),
    guncelleme: bugun.toISOString(), ornek: true,
  };
}

/** Türkiye cep numarası -> +905XXXXXXXXX; geçersizse null. */
export function telefonDuzelt(girdi) {
  const r = String(girdi || '').replace(/[\s()-]/g, '');
  const m = r.match(/^(?:\+?90|0)?(5\d{9})$/);
  return m ? `+90${m[1]}` : null;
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
export function mockSifirla() {
  ['fihri_mock_kumeler_v4', 'fihri_mock_inceleme_v1', 'fihri_mock_bekleyen_v1', 'fihri_mock_sms_kuyrugu_v1']
    .forEach((a) => localStorage.removeItem(a));
}
/** Demo: SMS kuyruğu (gerçek SMS gönderilmez). Gerçek modda backend'in SMS sağlayıcısı devreye girer. */
export function mockSmsKuyrugu() {
  try { return JSON.parse(localStorage.getItem('fihri_mock_sms_kuyrugu_v1')) || []; } catch { return []; }
}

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
async function mockIncelemeKarar(ihbarId, karar) {
  const l = mockIncelemeOku();
  const i = l.find((x) => x.ihbar_id === ihbarId);
  if (!i) throw new Error('İnceleme bekleyen böyle bir ihbar yok.');
  if (karar === 'onayla' && !i.ise_donusturulebilir) {
    throw new Error('Bu ihbar işe dönüştürülemiyor: fotoğrafta arıza tespit edilmemiş. Reddedebilirsiniz.');
  }
  mockIncelemeYaz(l.filter((x) => x.ihbar_id !== ihbarId));
  return { ihbar_id: ihbarId, durum: karar === 'onayla' ? 'onaylandi' : 'reddedildi' };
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

const KATEGORI = { cukur_yuzeysel: 'cukur', cukur_orta: 'cukur', cukur_derin_cokme: 'cukur', su_arizasi: 'su', elektrik_arizasi: 'elektrik', kaldirim_tabela_hasari: 'kaldirim_tabela', tikali_mazgal: 'mazgal' };
const BIRIM = { cukur: 'Fen İşleri Müdürlüğü', kaldirim_tabela: 'Fen İşleri Müdürlüğü', su: 'Su ve Kanalizasyon İdaresi', mazgal: 'Su ve Kanalizasyon İdaresi', elektrik: 'Elektrik / Aydınlatma Birimi' };
const KATEGORI_ADI = { cukur: 'Yol çukuru', su: 'Su arızası', mazgal: 'Tıkalı mazgal', elektrik: 'Elektrik / aydınlatma arızası', kaldirim_tabela: 'Kaldırım / tabela hasarı' };
const TALIMAT = { cukur_yuzeysel: 'Soğuk Asfalt Yaması', cukur_orta: 'Sıcak Asfalt Kesme ve Silindir Sıkıştırma', cukur_derin_cokme: 'Zemin Etüdü / Altyapı Kontrolü + Sıcak Asfalt', tikali_mazgal: 'Mazgal Izgarası ve Bağlantı Hattı Temizliği (vidanjör / kanal açma)' };
const SIDDET = { cukur_yuzeysel: 15, cukur_orta: 25, cukur_derin_cokme: 38, su_arizasi: 34, elektrik_arizasi: 40, kaldirim_tabela_hasari: 18, tikali_mazgal: 22 };
const RISK = { 'kıvılcım': 6, 'açık kablo': 6, 'kablo sark': 5, 'su fışkır': 5, 'patla': 4, 'araç battı': 5, 'kaza': 5, 'düştü': 4, 'okul': 3, 'hastane': 3, 'çocuk': 3, 'yaşlı': 3, 'gece': 2, 'acil': 2 };

function tahminSinif(metin) {
  const t = metin.toLocaleLowerCase('tr');
  if (/kıvılcım|kablo|elektrik|direk|lamba|trafo/.test(t)) return 'elektrik_arizasi';
  if (/(^|\s)su(\s|$)|boru|patla|kanal|fışkır|sızı/.test(t)) return 'su_arizasi';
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

const YAKIN_COZUM_GUN = 14;   // bu kadar gün içinde düzeltilmiş yer için vatandaşa sorulur
const YAKIN_COZUM_M = 15;     // aynı yer sayılan mesafe (kümelemeyle aynı)
const BEKLEYEN_ANAHTAR = 'fihri_mock_bekleyen_v1';
const SMS_ANAHTAR = 'fihri_mock_sms_kuyrugu_v1';
const jsonOku = (a, v) => { try { return JSON.parse(localStorage.getItem(a)) ?? v; } catch { return v; } };
const jsonYaz = (a, v) => localStorage.setItem(a, JSON.stringify(v));

async function mockIhbar({ foto, aciklama, enlem, boylam, telefon, sorunTuru }) {
  await new Promise((r) => setTimeout(r, 900)); // model çalışıyormuş gibi
  const vatandasSecimi = sorunTuru === 'tikali_mazgal'; // YOLO yok: sınıf seçimden, fotoğraf kanıt
  const sinif = vatandasSecimi ? 'tikali_mazgal' : tahminSinif(aciklama);
  const kategori = KATEGORI[sinif];
  const { url, w, h } = await kucukFoto(foto);
  const t = aciklama.toLocaleLowerCase('tr');
  const risk = Object.keys(RISK).filter((k) => t.includes(k));
  const ap = Math.min(15, risk.reduce((s, k) => s + RISK[k], 0));
  const simdi = new Date().toISOString();
  const ihbarNo = Math.random().toString(16).slice(2, 14);
  // Tarayıcıda küçültülen fotoğrafın EXIF'i yok: gerçek backend'de de bu durumda "dogrulanamadi" döner.
  const sahteKontrol = { konum_dogrulama: 'dogrulanamadi', exif_mesafe_m: null, foto_tarihi: null, eski_foto: false, tekrar_foto: false };

  if (!sinif) return mockIncelemeyeAl({ ihbarNo, simdi, enlem, boylam, aciklama, url, ap, risk, sahteKontrol, neden: 'tespit_yok', telefon });

  const ihbar = {
    id: Date.now() % 1e6, foto_yolu: url, aciklama, sinif, guven: vatandasSecimi ? null : 0.78,
    bbox: vatandasSecimi ? null : [w * 0.3, h * 0.45, w * 0.7, h * 0.8].map(Math.round), alan_orani: vatandasSecimi ? null : 0.14,
    tadilat_talimati: TALIMAT[sinif] || null, hasar_siddeti_puani: SIDDET[sinif], aciliyet_puani: ap,
    risk_ifadeleri: risk, celiski: false, enlem, boylam, olusturma_zamani: simdi, sahte_kontrol: sahteKontrol,
    ...(telefon && { telefon, bildirim_izni: true }),
    ...(kategori === 'cukur' && { derinlik: { goreli: 0.55, z_skoru: 3.3, seviye: 'orta', tahmini_derinlik_cm: 6, alan_m2: 0.5, malzeme_kg: 79 } }),
  };

  // Aynı noktada aynı türden açık iş yoksa ama yakın zamanda DÜZELTİLMİŞ bir iş varsa vatandaşa sor.
  const liste = mockOku();
  const acikVar = liste.some((x) => x.kategori === kategori && x.durum === 'acik' && metreFark(x, ihbar) <= YAKIN_COZUM_M);
  const sinir = Date.now() - YAKIN_COZUM_GUN * 864e5;
  const cozulen = !acikVar && liste
    .filter((x) => x.kategori === kategori && x.durum === 'kapali' && x.cozulme_zamani && Date.parse(x.cozulme_zamani) >= sinir
      && metreFark(x, ihbar) <= YAKIN_COZUM_M)
    .sort((a, b) => b.cozulme_zamani.localeCompare(a.cozulme_zamani))[0];
  if (cozulen) {
    const bekleyen = jsonOku(BEKLEYEN_ANAHTAR, {});
    bekleyen[ihbarNo] = { ihbar, kategori, onceki_kume_id: cozulen.id, cozulme_zamani: cozulen.cozulme_zamani,
      inceleme: { ihbarNo, simdi, enlem, boylam, aciklama, url, ap, risk, sahteKontrol, telefon } };
    jsonYaz(BEKLEYEN_ANAHTAR, bekleyen);
    return {
      // backend/app/main.py ile aynı şekil
      ihbar_no: ihbarNo, durum: 'soru', duzeltme_tarihi: cozulen.cozulme_zamani,
      soru: `Bu noktadaki ${SINIF_AD_KUCUK[cozulen.sinif] || 'arıza'} ${tarihUzun(cozulen.cozulme_zamani)} tarihinde düzeltildi. Fotoğrafı bu tarihten sonra mı çektiniz?`,
      secenekler: { evet: 'Evet, düzeltmeden sonra çektim', hayir: 'Hayır, daha önce çekmiştim', emin_degilim: 'Emin değilim' },
    };
  }
  return mockKumeyeEkle(ihbar, kategori, ihbarNo);
}

function mockKumeyeEkle(ihbar, kategori, ihbarNo, oncekiKume = null) {
  const liste = mockOku();
  const { sinif, aciliyet_puani: ap, olusturma_zamani: simdi } = ihbar;
  let k = liste.find((x) => x.kategori === kategori && x.durum === 'acik' && metreFark(x, ihbar) <= YAKIN_COZUM_M);
  if (k) {
    const n = k.bildirim_sayisi;
    k.enlem = (k.enlem * n + ihbar.enlem) / (n + 1);
    k.boylam = (k.boylam * n + ihbar.boylam) / (n + 1);
    k.bildirim_sayisi = n + 1;
    if (ihbar.hasar_siddeti_puani > k.hasar_siddeti_puani) {
      Object.assign(k, { sinif, hasar_siddeti_puani: ihbar.hasar_siddeti_puani, tadilat_talimati: ihbar.tadilat_talimati });
    }
    k.aciliyet_puani = Math.max(k.aciliyet_puani, ap);
    k.ihbarlar.push(ihbar);
  } else {
    const id = Math.max(0, ...liste.map((x) => x.id)) + 1;
    k = {
      id, kume_id: id, kategori, sinif, birim: BIRIM[kategori], enlem: ihbar.enlem, boylam: ihbar.boylam, bildirim_sayisi: 1,
      hasar_siddeti_puani: SIDDET[sinif], aciliyet_puani: ap, kritik_yakinlik_puani: 8,
      tadilat_talimati: ihbar.tadilat_talimati, kok_neden_uyarilari: [], durum: 'acik',
      olusturma_zamani: simdi, ihbarlar: [ihbar], en_yakin_kritik_nokta: null,
      ...(oncekiKume && { onceki_kume_id: oncekiKume.id, onceki_cozulme_zamani: oncekiKume.cozulme_zamani }),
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

function mockIncelemeyeAl({ ihbarNo, simdi, enlem, boylam, aciklama, url, ap, risk, sahteKontrol, neden, telefon }) {
  const l = mockIncelemeOku();
  l.unshift({ ihbar_id: ihbarNo, zaman: simdi, enlem, boylam, aciklama, foto_url: url, inceleme_nedeni: neden,
    aciliyet: { aciliyet_puani: ap, seviye: ap >= 11 ? 'yuksek' : ap >= 6 ? 'orta' : 'dusuk', risk_ifadeleri: risk, celiski: false, celiski_aciklama: '' },
    sahte_kontrol: sahteKontrol, telefon_var: Boolean(telefon) });
  mockIncelemeYaz(l);
  return { ihbar_no: ihbarNo, durum: 'inceleme',
    mesaj: neden === 'duzeltme_sonrasi_belirsiz'
      ? 'İhbarınız alındı. Bu nokta yakın zamanda düzeltildiği için ekiplerimiz yerinde kontrol edecek.'
      : 'İhbarınız alındı. Fotoğrafta arıza otomatik tespit edilemedi; ekiplerimiz elle inceleyecek.' };
}

async function mockIhbarYanitla(ihbarNo, cevap) {
  await new Promise((r) => setTimeout(r, 300));
  const bekleyen = jsonOku(BEKLEYEN_ANAHTAR, {});
  const b = bekleyen[ihbarNo];
  if (!b) throw new Error('Bu ihbar için bekleyen bir soru yok (süresi dolmuş olabilir).');
  delete bekleyen[ihbarNo];
  jsonYaz(BEKLEYEN_ANAHTAR, bekleyen);
  if (cevap === 'evet') {
    const onceki = mockOku().find((x) => x.id === b.onceki_kume_id);
    return mockKumeyeEkle(b.ihbar, b.kategori, ihbarNo, onceki);
  }
  if (cevap === 'hayir') {
    return { ihbar_no: ihbarNo, durum: 'eski_goruntu',
      mesaj: 'Teşekkür ederiz. Bu noktadaki arıza sizin fotoğrafınızdan sonra düzeltilmiş görünüyor; yeni bir iş açılmadı. Sorun devam ediyorsa güncel bir fotoğrafla tekrar bildirebilirsiniz.' };
  }
  return mockIncelemeyeAl({ ...b.inceleme, neden: 'duzeltme_sonrasi_belirsiz' });
}

async function mockKumeyiCoz(id, not) {
  // backend/app/main.py > kume_duzeltildi ile aynı davranış ve yanıt şekli
  await new Promise((r) => setTimeout(r, 300));
  const liste = mockOku();
  const k = liste.find((x) => x.id === id);
  if (!k) throw new Error('Küme bulunamadı.');
  const zaten = k.durum === 'kapali';
  k.durum = 'kapali';
  k.cozulme_zamani = k.cozulme_zamani || new Date().toISOString();
  k.cozum_notu = not || k.cozum_notu || null;
  const mesaj = `KentGözü: Bildirdiğiniz ${SINIF_AD_KUCUK[k.sinif] || 'arıza'} ${k.birim} tarafından `
    + `${tarihKisa(k.cozulme_zamani)} tarihinde düzeltildi. Teşekkür ederiz.`;
  // SMS (DEMO, gerçek SMS gönderilmez): izin verip henüz bildirim almamışlar; numara sonra silinir.
  const bildirilecek = k.ihbarlar.filter((i) => i.telefon && i.bildirim_izni && !i.bildirim_gonderildi);
  const kuyruk = jsonOku(SMS_ANAHTAR, []);
  bildirilecek.forEach((i) => kuyruk.unshift({ zaman: new Date().toISOString(), alici: telefonMaskele(i.telefon),
    mesaj, kanal: 'sms (demo, gönderilmedi)' }));
  jsonYaz(SMS_ANAHTAR, kuyruk);
  bildirilecek.forEach((i) => { delete i.telefon; i.bildirim_gonderildi = new Date().toISOString(); });
  mockYaz(liste);
  return { kume_id: id, durum: 'kapali', cozulme_zamani: k.cozulme_zamani, zaten_kapaliydi: zaten,
    bildirim_gonderilen: bildirilecek.length, sms_metni: bildirilecek.length ? mesaj : null };
}

// backend/app/main.py > SINIF_ADI, _tarih_yaz, bildirim.maskele ile aynı
const SINIF_AD_KUCUK = { cukur_yuzeysel: 'yol çukuru', cukur_orta: 'yol çukuru', cukur_derin_cokme: 'yol çökmesi',
  su_arizasi: 'su arızası', elektrik_arizasi: 'elektrik arızası', kaldirim_tabela_hasari: 'kaldırım / tabela hasarı',
  tikali_mazgal: 'tıkalı mazgal' };
const tarihKisa = (iso) => new Date(iso).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long' });
const tarihUzun = tarihKisa;

export const telefonMaskele = (t) => (t && t.length >= 13 ? `0${t.slice(3, 6)} *** ** ${t.slice(-2)}` : '***');

/* ---------------- Sahte iklim ve haftalık analiz ----------------
   GET /panel/iklim ve GET /panel/analiz şekliyle. Rakamlar SAHTE (gerçek tahmin değil); hava_kaynagi bunu söyler. */
const gunEkle = (n) => { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); };
const seviyeEsik = (oran, esik) => (oran >= esik.yuksek ? 'yuksek' : oran >= esik.orta ? 'orta' : 'dusuk');
const salinim = (i, t) => Math.sin(i * 0.9 + t) * 0.5 + 0.5; // sabit tohumlu, her açılışta aynı

function mockIklim(senaryo) {
  const bEsik = { orta: 0.78, yuksek: 1.27 }, sEsik = { orta: 0.98, yuksek: 2.79 };
  const bGunler = Array.from({ length: 16 }, (_, i) => {
    const oran = +(0.7 + salinim(i, 1.3) * 0.25 + (i > 8 ? 0.06 : 0)).toFixed(2);
    return { tarih: gunEkle(i), oran, seviye: seviyeEsik(oran, bEsik) };
  });
  const sGunler = Array.from({ length: 16 }, (_, i) => {
    // Normal günler hafif yağışlı (sel riski düşük); senaryo yarına 45 mm sağanak yazar (iklim/risk.py ile aynı fikir).
    let yagis = +(salinim(i, 0.4) * 4.5).toFixed(1);
    let saatlik = +(yagis / 6).toFixed(1);
    if (senaryo === 'saganak' && i === 1) { yagis = 45; saatlik = 12.5; }
    const oran = +(0.45 + yagis * 0.05 + saatlik * 0.08).toFixed(2);
    return { tarih: gunEkle(i), yagis_mm: yagis, saatlik_max_mm: saatlik, oran, seviye: seviyeEsik(oran, sEsik) };
  });
  const ucGun = sGunler.slice(0, 3);
  const uyari = ucGun.some((g) => g.seviye !== 'dusuk');
  const enKotu = [...sGunler].sort((a, b) => b.oran - a.oran)[0];
  // gis/iklim_katmani.py ile aynı: yalnız açık "tıkalı mazgal" kümeleri (su arızası ayrı bir iştir)
  const noktalar = uyari ? mockOku().filter((k) => k.durum === 'acik' && k.sinif === 'tikali_mazgal')
    .sort((a, b) => b.oncelik_skoru - a.oncelik_skoru || b.bildirim_sayisi - a.bildirim_sayisi)
    .map((k) => ({ kume_id: k.id, sinif: k.sinif, birim: k.birim, enlem: k.enlem, boylam: k.boylam,
      bildirim_sayisi: k.bildirim_sayisi, oncelik_skoru: k.oncelik_skoru, oncelik_seviyesi: k.oncelik_seviyesi,
      neden: 'Tıkalı mazgal (vatandaş ihbarı)' })) : [];
  return {
    bozulma: { bugun: bGunler[0], gunler: bGunler, esik: bEsik,
      nedenler: { donma_cozulme_gunu_14: 5, islak_donma_cozulme_gunu_30: 7, donlu_gun_30: 0, yagis_mm_30: 110.1, kar_cm_30: 2.6, ort_sicaklik_7: 1.0 },
      aciklama: 'Önümüzdeki 7 günde yollarda normalin kaç katı çukur çıkacağı.' },
    sel: { gunler: sGunler, en_kotu_gun: enKotu, uc_gun_icinde_uyari: uyari, esik: sEsik, oncelikli_noktalar: noktalar,
      aciklama: 'Bugün ve yarın sokaklarda normalin kaç katı su birikeceği.' },
    senaryo: senaryo || null, konum: { enlem: 41.2061, boylam: 32.6204 }, guncelleme: new Date().toISOString(),
    hava_kaynagi: 'SAHTE VERİ (Open-Meteo şeklinde, gerçek tahmin değil)',
  };
}

function mockAnaliz(gun) {
  const ks = mockOku();
  const sinir = Date.now() - gun * 864e5;
  const donemde = (t) => t && Date.parse(t) >= sinir;
  const ihbarlar = ks.flatMap((k) => k.ihbarlar.map((i) => ({ ...i, kategori: k.kategori })));
  const inc = mockIncelemeOku();
  const acik = ks.filter((k) => k.durum === 'acik');
  const cozulen = ks.filter((k) => k.durum === 'kapali' && donemde(k.cozulme_zamani));
  const oncelik = { P1: 0, P2: 0, P3: 0 }; acik.forEach((k) => { oncelik[k.oncelik_seviyesi] += 1; });
  const birimAdlari = ['Fen İşleri Müdürlüğü', 'Su ve Kanalizasyon İdaresi', 'Elektrik / Aydınlatma Birimi'];
  const gunluk = Array.from({ length: gun }, (_, i) => {
    const tarih = gunEkle(i - gun + 1);
    return { tarih, gelen: ihbarlar.filter((x) => String(x.olusturma_zamani).slice(0, 10) === tarih).length,
      cozulen: ks.filter((k) => String(k.cozulme_zamani || '').slice(0, 10) === tarih).length, yapay_zeka: 0 };
  });
  const iklim = mockIklim(null);
  const yagisli = gunluk.map((g, i) => ({ ...g, yagis: +(salinim(i, 2.1) * 6).toFixed(1),
    su: ihbarlar.filter((x) => x.kategori === 'su' && String(x.olusturma_zamani).slice(0, 10) === g.tarih).length }));
  const yg = yagisli.filter((g) => g.yagis >= 1), kg = yagisli.filter((g) => g.yagis < 1);
  const ort = (l) => (l.length ? +(l.reduce((s, g) => s + g.su, 0) / l.length).toFixed(1) : 0);
  const karbon = (k) => karbonHesapla(k.sinif, Math.max(0, ...k.ihbarlar.map((i) => sayi(i.derinlik?.malzeme_kg, 0))) || null);
  return {
    donem: { gun, baslangic: gunEkle(-gun + 1), bitis: gunEkle(0) },
    ozet: { gelen_ihbar: ihbarlar.filter((i) => donemde(i.olusturma_zamani)).length + inc.length,
      vatandas_ihbari: ihbarlar.length, kamera_tespiti: 0, ise_donusen_ihbar: ihbarlar.length,
      yeni_is: ks.filter((k) => donemde(k.olusturma_zamani)).length, cozulen_is: cozulen.length, acik_is: acik.length,
      acik_is_oncelik: oncelik, ortalama_cozum_saat: cozulen.length ? 26 : null,
      yapay_zeka_elenen: 0, yapay_zeka_suphesi: 0, inceleme_bekleyen: inc.length },
    kumelenmeyen_nedenleri: inc.reduce((m, i) => ({ ...m, [i.inceleme_nedeni]: (m[i.inceleme_nedeni] || 0) + 1 }), {}),
    birimler: birimAdlari.map((b) => ({ birim: b, yeni_is: ks.filter((k) => k.birim === b && donemde(k.olusturma_zamani)).length,
      cozulen_is: cozulen.filter((k) => k.birim === b).length, acik_is: acik.filter((k) => k.birim === b).length,
      acil_acik: acik.filter((k) => k.birim === b && k.oncelik_seviyesi === 'P1').length, ortalama_cozum_saat: null })),
    gunluk,
    iklim: {
      hava: { yagis_mm: +yagisli.reduce((s, g) => s + g.yagis, 0).toFixed(1), donma_cozulme_gunu: 4,
        en_yagisli_gun: [...yagisli].sort((a, b) => b.yagis - a.yagis)[0]?.tarih },
      bozulma_bugun: { seviye: iklim.bozulma.bugun.seviye, oran: iklim.bozulma.bugun.oran },
      sel_uyarisi_3_gun: iklim.sel.uc_gun_icinde_uyari,
      yagisli_gunlerde_su_arizasi: { yagisli_gun: yg.length, kuru_gun: kg.length, yagisli_gun_ort: ort(yg), kuru_gun_ort: ort(kg) },
      karbon: { cozulen_cukur_co2e_kg: +cozulen.map(karbon).filter(Boolean).reduce((s, c) => s + c.co2e_kg, 0).toFixed(1),
        acik_cukur_erken_onarim_kazanci_kg: +acik.map(karbon).filter(Boolean).reduce((s, c) => s + c.erken_onarim_kazanci_kg, 0).toFixed(1),
        not: 'Yaklaşık.' },
    },
    not: 'SAHTE VERİ',
  };
}

/* ---------------- hesaplar ---------------- */
const jsonGonder = (yol, govde, panel = false) => istek(yol, {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(govde) }, panel).then((r) => r.json());

/** Belediye personeli girişi -> {belirtec, ad, birim, rol, kullanici_adi}; birim null ise tüm birimler. */
export async function personelGiris(kullaniciAdi, sifre) {
  const o = MOCK ? { belirtec: '', ad: 'Örnek personel', birim: null, rol: 'yonetici', kullanici_adi: kullaniciAdi }
    : await jsonGonder('/panel/giris', { kullanici_adi: kullaniciAdi, sifre });
  yazKayit(sessionStorage, PERSONEL_KAYDI, o);
  return o;
}

/** Vatandaş kaydı: kimlik = cep telefonu ya da e-posta. -> {belirtec, ad, kimlik (maskeli), kanal} */
export async function vatandasKayit({ ad, kimlik, sifre, kvkkOnay }) {
  const o = MOCK ? { belirtec: '', ad, kimlik, kanal: kimlik.includes('@') ? 'eposta' : 'sms' }
    : await jsonGonder('/hesap/kayit', { ad, kimlik, sifre, kvkk_onay: kvkkOnay });
  yazKayit(localStorage, VATANDAS_KAYDI, o);
  return o;
}

export async function vatandasGiris({ kimlik, sifre }) {
  const o = MOCK ? { belirtec: '', ad: 'Örnek vatandaş', kimlik, kanal: 'sms' }
    : await jsonGonder('/hesap/giris', { kimlik, sifre });
  yazKayit(localStorage, VATANDAS_KAYDI, o);
  return o;
}

/** GET /hesap/ben -> {ad, kimlik (maskeli), kanal, iletisim (tam; yalnızca bildirim için gönderilir)} */
export async function vatandasBilgi() {
  if (MOCK) return { ...vatandasOturumu(), iletisim: '' };
  return (await istek('/hesap/ben', {}, false, true)).json();
}

/** GET /hesap/ihbarlarim -> [{zaman, tur, birim, durum: iletildi|duzeltildi|inceleme|reddedildi, cozulme_zamani, aciklama, foto}] */
export async function getIhbarlarim() {
  if (MOCK) return [];
  return (await istek('/hesap/ihbarlarim', {}, false, true)).json();
}

/** Vatandaşın kendi fotoğrafı (yalnız sahibi görür) -> blob URL */
export async function vatandasFoto(dosya) {
  if (!dosya || MOCK) return null;
  const anahtar = `/hesap/foto/${dosya}`;
  if (!fotoOnbellek.has(anahtar)) {
    const p = istek(anahtar, {}, false, true).then(async (r) => URL.createObjectURL(await r.blob()));
    p.catch(() => fotoOnbellek.delete(anahtar));
    fotoOnbellek.set(anahtar, p);
  }
  return fotoOnbellek.get(anahtar);
}
