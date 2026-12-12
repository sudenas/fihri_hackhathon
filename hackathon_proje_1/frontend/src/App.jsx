import { useCallback, useEffect, useMemo, useState } from 'react';
import { getKume, getKumeler, MOCK, API_URL } from './api';
import { BIRIMLER, SEVIYE_RENK } from './sabitler';
import OncelikHaritasi from './components/OncelikHaritasi';
import IsListesi from './components/IsListesi';
import IsEmriKarti from './components/IsEmriKarti';
import IhbarFormu from './components/IhbarFormu';
import BildirimUyarisi from './components/BildirimUyarisi';

const VARSAYILAN_MERKEZ = [40.9905, 29.029];

export default function App() {
  const [birim, setBirim] = useState(BIRIMLER[1].ad);
  const [kumeler, setKumeler] = useState([]);
  const [yukleniyor, setYukleniyor] = useState(false);
  const [hata, setHata] = useState('');
  const [seciliId, setSeciliId] = useState(null);
  const [detay, setDetay] = useState(null);
  const [formAcik, setFormAcik] = useState(false);
  const [uyari, setUyari] = useState(null);

  const yenile = useCallback(async () => {
    setYukleniyor(true);
    try {
      setKumeler(await getKumeler(birim));
      setHata('');
    } catch (e) {
      setHata(e.message);
    } finally {
      setYukleniyor(false);
    }
  }, [birim]);

  useEffect(() => { yenile(); }, [yenile]);

  // Seçili kümenin iş emri kartını GET /kume/{id} ile getir.
  useEffect(() => {
    if (seciliId == null) { setDetay(null); return; }
    let iptal = false;
    getKume(seciliId).then((d) => !iptal && setDetay(d)).catch((e) => !iptal && setHata(e.message));
    return () => { iptal = true; };
  }, [seciliId, kumeler]);

  function sekmeDegistir(ad) {
    setBirim(ad);
    setSeciliId(null);
  }

  function ihbarSonucu(kume) {
    yenile();
    if (kume.bildirim_gonder) setUyari(kume);
  }

  const uyariyiKapat = useCallback(() => setUyari(null), []);

  const merkez = useMemo(() => {
    if (!kumeler.length) return VARSAYILAN_MERKEZ;
    const n = kumeler.length;
    return [kumeler.reduce((s, k) => s + k.enlem, 0) / n, kumeler.reduce((s, k) => s + k.boylam, 0) / n];
  }, [kumeler]);

  const sayac = useMemo(() => {
    const s = { P1: 0, P2: 0, P3: 0 };
    kumeler.forEach((k) => { s[k.oncelik_seviyesi] = (s[k.oncelik_seviyesi] || 0) + 1; });
    return s;
  }, [kumeler]);

  return (
    <div className="uygulama">
      <header className="ust">
        <div className="logo">
          <b>Altyapı Arıza Paneli</b>
          <span className={`mod ${MOCK ? 'sahte' : 'canli'}`} title={MOCK ? 'Sahte veri' : API_URL}>
            {MOCK ? 'SAHTE VERİ' : 'CANLI'}
          </span>
        </div>
        <nav className="sekmeler">
          {BIRIMLER.map((b) => (
            <button key={b.ad} className={b.ad === birim ? 'aktif' : ''} onClick={() => sekmeDegistir(b.ad)}>
              {b.etiket}
            </button>
          ))}
        </nav>
        <button className="birincil" onClick={() => setFormAcik(true)}>+ Yeni ihbar</button>
      </header>

      <BildirimUyarisi
        kume={uyari}
        onKapat={uyariyiKapat}
        onAc={() => { setBirim(''); setSeciliId(uyari.kume_id); setUyari(null); }}
      />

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
          <IsListesi kumeler={kumeler} seciliId={seciliId} onSec={setSeciliId} yukleniyor={yukleniyor} hata={hata} />
        </aside>

        <OncelikHaritasi kumeler={kumeler} seciliId={seciliId} onSec={setSeciliId} sekme={birim} />

        {detay && (
          <aside className="sag">
            <IsEmriKarti kume={detay} onKapat={() => setSeciliId(null)} />
          </aside>
        )}
      </main>

      {formAcik && <IhbarFormu merkez={merkez} onKapat={() => setFormAcik(false)} onSonuc={ihbarSonucu} />}
    </div>
  );
}
