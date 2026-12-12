// Birleştirme anında çalıştır: backend'in uçları panelin beklediği alanları döndürüyor mu?
//   npm run kontrol                         (http://localhost:8000)
//   npm run kontrol -- http://192.168.1.5:8000
//   npm run kontrol -- http://localhost:8000 foto.jpg   (POST /ihbar da denenir; demo verisine 1 ihbar ekler)
import { readFile } from 'node:fs/promises';
import { basename } from 'node:path';

const API = process.argv[2] || 'http://localhost:8000';
const FOTO = process.argv[3];
let hataSayisi = 0;
let corsBildirildi = false;
const ok = (m) => console.log(`  ✓ ${m}`);
const hata = (m) => { hataSayisi++; console.log(`  ✗ ${m}`); };
const uyari = (m) => console.log(`  ! ${m}`);

const BIRIMLER = ['Fen İşleri Müdürlüğü', 'Su ve Kanalizasyon İdaresi', 'Elektrik / Aydınlatma Birimi'];
const SINIFLAR = ['cukur_yuzeysel', 'cukur_orta', 'cukur_derin_cokme', 'su_arizasi', 'elektrik_arizasi', 'kaldirim_tabela_hasari'];

function kumeKontrol(k, etiket) {
  const zorunlu = ['kume_id', 'enlem', 'boylam', 'birim', 'bildirim_sayisi', 'oncelik_skoru', 'oncelik_seviyesi', 'bildirim_gonder'];
  const eksik = zorunlu.filter((a) => k[a] == null);
  eksik.length ? hata(`${etiket}: zorunlu alan eksik → ${eksik.join(', ')}`) : ok(`${etiket}: zorunlu alanlar tamam`);
  if (k.enlem != null && typeof k.enlem !== 'number') uyari(`${etiket}: enlem sayı değil (${typeof k.enlem})`);
  if (k.birim && !BIRIMLER.includes(k.birim)) uyari(`${etiket}: birim adı "${k.birim}" panel sekmeleriyle birebir aynı değil (panel düzeltir ama ortak ad seçilmeli)`);
  if (k.oncelik_seviyesi && !['P1', 'P2', 'P3'].includes(k.oncelik_seviyesi)) hata(`${etiket}: oncelik_seviyesi P1/P2/P3 değil: ${k.oncelik_seviyesi}`);
  const istege = ['sinif', 'tespitler', 'aciliyet', 'foto_url', 'skor_bilesenleri', 'kok_neden_uyarilari'];
  const eksikIst = istege.filter((a) => k[a] == null);
  if (eksikIst.length) uyari(`${etiket}: kartta boş kalacak alanlar → ${eksikIst.join(', ')}`);
  const t = k.tespitler?.[0];
  if (t) {
    if (!SINIFLAR.includes(t.sinif)) uyari(`${etiket}: bilinmeyen sınıf "${t.sinif}"`);
    if (!t.bbox && !t.bbox_xyxy) uyari(`${etiket}: tespitte bbox yok (fotoğrafta kutu çizilmez)`);
  }
}

async function getir(yol, secenek) {
  const r = await fetch(`${API}${yol}`, { ...secenek, headers: { Origin: 'http://localhost:5173', ...secenek?.headers } });
  if (!r.headers.get('access-control-allow-origin') && !corsBildirildi) {
    corsBildirildi = true;
    hata(`CORS başlığı yok → tarayıcı panelin isteklerini engeller (FastAPI'de CORSMiddleware, allow_origins=["http://localhost:5173"])`);
  }
  if (!r.ok) throw new Error(`${r.status} ${await r.text().catch(() => '')}`.slice(0, 200));
  return r.json();
}

console.log(`Backend: ${API}\n`);

console.log('GET /kumeler');
let liste = [];
try {
  const v = await getir('/kumeler');
  if (!Array.isArray(v)) hata('dizi dönmeli, dönen: ' + JSON.stringify(v).slice(0, 100));
  else { liste = v; ok(`${v.length} küme döndü`); }
  if (liste[0]) kumeKontrol(liste[0], 'ilk küme');
  // Tüm kümelerde haritayı ilgilendiren alanlar
  const konumsuz = liste.filter((k) => !Number.isFinite(Number(k.enlem)) || !Number.isFinite(Number(k.boylam)) || k.enlem == null);
  if (konumsuz.length) hata(`${konumsuz.length} kümede enlem/boylam yok → haritada görünmez: #${konumsuz.map((k) => k.kume_id).join(', #')}`);
  const garipBirim = [...new Set(liste.map((k) => k.birim).filter((b) => b && !BIRIMLER.includes(b)))];
  if (garipBirim.length) uyari(`ortak sözlükte olmayan birim adları: ${garipBirim.map((b) => `"${b}"`).join(', ')} (panel düzeltir, ama ekip tek ad seçmeli)`);
  const seviyesiz = liste.filter((k) => !['P1', 'P2', 'P3'].includes(k.oncelik_seviyesi));
  if (seviyesiz.length) uyari(`${seviyesiz.length} kümede oncelik_seviyesi yok/yanlış; panel skordan hesaplar: #${seviyesiz.map((k) => k.kume_id).join(', #')}`);
  const birimli = await getir(`/kumeler?birim=${encodeURIComponent(BIRIMLER[0])}`);
  Array.isArray(birimli) ? ok(`?birim= süzgeci çalışıyor (${birimli.length} küme)`) : hata('?birim= ile dizi dönmedi');
} catch (e) { hata(`istek başarısız: ${e.message}`); }

console.log('\nGET /kume/{id}');
if (liste[0]) {
  try {
    const k = await getir(`/kume/${liste[0].kume_id}`);
    kumeKontrol(k, `kume #${liste[0].kume_id}`);
    if (k.foto_url) {
      const url = /^https?:/.test(k.foto_url) ? k.foto_url : `${API}${k.foto_url.startsWith('/') ? '' : '/'}${k.foto_url}`;
      const r = await fetch(url);
      r.ok ? ok(`fotoğraf açılıyor (${url})`) : hata(`fotoğraf açılmıyor: ${r.status} ${url}`);
    }
  } catch (e) { hata(`istek başarısız: ${e.message}`); }
} else uyari('küme olmadığı için atlandı');

console.log('\nPOST /ihbar');
if (FOTO) {
  try {
    const fd = new FormData();
    fd.append('foto', new Blob([await readFile(FOTO)], { type: 'image/jpeg' }), basename(FOTO));
    fd.append('aciklama', 'Sözleşme testi: okul önünde derin çukur');
    fd.append('enlem', String(liste[0]?.enlem ?? 40.9905));
    fd.append('boylam', String(liste[0]?.boylam ?? 29.029));
    const t0 = Date.now();
    const y = await getir('/ihbar', { method: 'POST', body: fd });
    ok(`yanıt ${((Date.now() - t0) / 1000).toFixed(1)} sn'de geldi`);
    for (const a of ['ihbar_id', 'analiz', 'aciliyet', 'kume']) y[a] == null ? hata(`yanıtta "${a}" yok`) : ok(`"${a}" var`);
    if (y.analiz && !Array.isArray(y.analiz.tespitler)) hata('analiz.tespitler dizi değil');
    if (y.kume) for (const a of ['kume_id', 'yeni_mi', 'bildirim_sayisi', 'birim', 'bildirim_gonder']) if (y.kume[a] == null) hata(`kume.${a} yok`);
  } catch (e) { hata(`istek başarısız (alan adları foto/aciklama/enlem/boylam mı?): ${e.message}`); }
} else uyari('fotoğraf verilmedi, atlandı (npm run kontrol -- <adres> foto.jpg)');

console.log(`\n${hataSayisi ? `✗ ${hataSayisi} sorun var` : '✓ Panel bu backend ile çalışır'}`);
process.exitCode = hataSayisi ? 1 : 0;
