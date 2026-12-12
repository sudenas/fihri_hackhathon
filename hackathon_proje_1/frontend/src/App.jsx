// Belediye kontrol paneli: yalnızca takip eder; ihbarlar vatandaş uygulamasından (/vatandas) gelir.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  getKume, getKumeler, getYogunBolgeler, getKritikNoktalar, mockSifirla, panelAnahtariKaydet, YetkiHatasi, MOCK, API_URL,
} from './api';
import { BIRIMLER, SEVIYE_RENK } from './sabitler';
import OncelikHaritasi from './components/OncelikHaritasi';
import IsListesi from './components/IsListesi';
import IsEmriKarti from './components/IsEmriKarti';
import BildirimUyarisi from './components/BildirimUyarisi';
import HataSiniri from './components/HataSiniri';
import KurumLogosu from './components/KurumLogosu';
import { KURUM } from './kurum';

const YENILEME_MS = 5000;

export default function App() {
  const [birim, setBirim] = useState(BIRIMLER[1].ad);
  const [tumKumeler, setTumKumeler] = useState([]);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [hata, setHata] = useState('');
  const [seciliId, setSeciliId] = useState(null);
  const [detay, setDetay] = useState(null);
  const [uyari, setUyari] = useState(null);
  const [sonGuncelleme, setSonGuncelleme] = useState(null);
  const [anahtarGerekli, setAnahtarGerekli] = useState(false);
  const [anahtarGirdi, setAnahtarGirdi] = useState('');
  const bilinen = useRef(null); // kume_id -> bildirim_sayisi (yeni ihbarı yakalamak için)

  // Tüm kümeleri düzenli aralıkla çek; birim filtresi istemcide yapılır,
  // böylece başka birimin sekmesindeyken gelen acil ihbar da kaçmaz.
  const yenile = useCallback(async () => {
    try {
      const liste = await getKumeler();
      const onceki = bilinen.current;
      if (onceki) {
        const degisen = liste.filter((k) => (onceki.get(k.kume_id) ?? 0) < k.bildirim_sayisi);
        const acil = degisen.filter((k) => k.bildirim_gonder).sort((a, b) => b.oncelik_skoru - a.oncelik_skoru)[0];
        if (acil) setUyari(acil);
      }
      bilinen.current = new Map(liste.map((k) => [k.kume_id, k.bildirim_sayisi]));
      setTumKumeler(liste);
      setSonGuncelleme(new Date());
      setHata('');
      setAnahtarGerekli(false);
    } catch (e) {
      setHata(e.message);
      if (e instanceof YetkiHatasi) setAnahtarGerekli(true);
    } finally {
      setYukleniyor(false);
    }
  }, []);

  useEffect(() => {
    yenile();
    const t = setInterval(yenile, YENILEME_MS);
    return () => clearInterval(t);
  }, [yenile]);

  // Harita katmanları. Hata verirlerse panelin geri kalanı etkilenmez (yalnızca konsola yazılır).
  const [bolgeler, setBolgeler] = useState(null);
  const [kritikNoktalar, setKritikNoktalar] = useState(null);
  const yetkili = sonGuncelleme != null && !anahtarGerekli;
  useEffect(() => {
    if (!yetkili || kritikNoktalar) return;
    getKritikNoktalar().then(setKritikNoktalar).catch((e) => console.warn('[panel] kritik noktalar:', e.message));
  }, [yetkili, kritikNoktalar]);
  useEffect(() => {
    if (!yetkili) return;
    let iptal = false;
    getYogunBolgeler(birim).then((v) => !iptal && setBolgeler(v)).catch((e) => console.warn('[panel] yoğun bölgeler:', e.message));
    return () => { iptal = true; };
  }, [yetkili, birim, sonGuncelleme]);

  const kumeler = useMemo(
    () => tumKumeler.filter((k) => !birim || k.birim === birim),
    [tumKumeler, birim],
  );

  // Seçili kümenin iş emri kartı (GET /kume/{id}); bildirim sayısı değişince yeniden çekilir.
  const seciliSayi = tumKumeler.find((k) => k.kume_id === seciliId)?.bildirim_sayisi;
  useEffect(() => {
    if (seciliId == null) { setDetay(null); return; }
    let iptal = false;
    getKume(seciliId).then((d) => !iptal && setDetay(d)).catch((e) => !iptal && setHata(e.message));
    return () => { iptal = true; };
  }, [seciliId, seciliSayi]);

  function sekmeDegistir(ad) {
    setBirim(ad);
    setSeciliId(null);
  }

  const uyariyiKapat = useCallback(() => setUyari(null), []);

  function uyariyiAc() {
    if (!uyari) return;
    if (birim && uyari.birim !== birim) setBirim(uyari.birim);
    setSeciliId(uyari.kume_id);
    setUyari(null);
  }

  function sahteVeriyiSifirla() {
    mockSifirla();
    bilinen.current = null;
    setSeciliId(null);
    yenile();
  }

  const sayac = useMemo(() => {
    const s = { P1: 0, P2: 0, P3: 0 };
    kumeler.forEach((k) => { s[k.oncelik_seviyesi] = (s[k.oncelik_seviyesi] || 0) + 1; });
    return s;
  }, [kumeler]);

  return (
    <div className="uygulama">
      <header className="ust">
        <div className="logo">
          <KurumLogosu boyut={38} acik />
          <div className="logo-metin">
            <b>{KURUM.ad}</b>
            <span>Altyapı Arıza Paneli</span>
          </div>
          {MOCK ? (
            <button className="mod sahte" onClick={sahteVeriyiSifirla} title="Tıkla: sahte veriyi başa döndür">
              SAHTE VERİ ↺
            </button>
          ) : (
            <span className="mod canli" title={API_URL}>CANLI</span>
          )}
        </div>
        <nav className="sekmeler">
          {BIRIMLER.map((b) => (
            <button key={b.ad} className={b.ad === birim ? 'aktif' : ''} onClick={() => sekmeDegistir(b.ad)}>
              {b.etiket}
            </button>
          ))}
        </nav>
        {anahtarGerekli && (
          <form
            className="anahtar-form"
            onSubmit={(e) => { e.preventDefault(); panelAnahtariKaydet(anahtarGirdi.trim()); setAnahtarGirdi(''); yenile(); }}
          >
            <input
              type="password" placeholder="Panel anahtarı" value={anahtarGirdi} autoComplete="off"
              onChange={(e) => setAnahtarGirdi(e.target.value)}
            />
            <button type="submit">Giriş</button>
          </form>
        )}
        <div className="guncelleme" title={`Her ${YENILEME_MS / 1000} sn yenilenir`}>
          <i className={hata ? 'kopuk' : 'bagli'} />
          {sonGuncelleme ? `Güncellendi ${sonGuncelleme.toLocaleTimeString('tr-TR')}` : 'Bağlanıyor…'}
        </div>
      </header>

      <BildirimUyarisi kume={uyari} onKapat={uyariyiKapat} onAc={uyariyiAc} />

      <main className="govde">
        <aside className="sol">
          <div className="ozet">
            {Object.entries(sayac).map(([p, n]) => (
              <div key={p} style={{ borderColor: SEVIYE_RENK[p] }}>
                <b>{n}</b><span>{p}</span>
              </div>
            ))}
          </div>
          <div className="liste-baslik">İş listesi · öncelik sırası</div>
          <HataSiniri ad="İş listesi" anahtar={sonGuncelleme?.getTime()}>
            <IsListesi kumeler={kumeler} seciliId={seciliId} onSec={setSeciliId} yukleniyor={yukleniyor} hata={hata} />
          </HataSiniri>
        </aside>

        <HataSiniri ad="Harita" anahtar={sonGuncelleme?.getTime()}>
          <OncelikHaritasi
            kumeler={kumeler} seciliId={seciliId} onSec={setSeciliId} sekme={birim}
            bolgeler={bolgeler} kritikNoktalar={kritikNoktalar}
          />
        </HataSiniri>

        {detay && (
          <aside className="sag">
            <HataSiniri ad="İş emri kartı" anahtar={detay.kume_id}>
              <IsEmriKarti kume={detay} onKapat={() => setSeciliId(null)} />
            </HataSiniri>
          </aside>
        )}
      </main>
    </div>
  );
}
