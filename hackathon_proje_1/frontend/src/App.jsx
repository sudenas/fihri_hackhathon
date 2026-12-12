// Belediye kontrol paneli: yalnızca takip eder; ihbarlar vatandaş uygulamasından (/vatandas) gelir.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  getKume, getKumeler, getInceleme, getYogunBolgeler, getKritikNoktalar, getIklim, kumeyiCoz, incelemeKarar, mockSifirla, personelOturumu, personelCikis,
  YetkiHatasi, MOCK, API_URL,
} from './api';
import { BIRIMLER, SEVIYE, SEVIYE_RENK } from './sabitler';
import OncelikHaritasi from './components/OncelikHaritasi';
import IsListesi from './components/IsListesi';
import IsEmriKarti from './components/IsEmriKarti';
import IncelemeListesi from './components/IncelemeListesi';
import IncelemeKarti from './components/IncelemeKarti';
import BildirimUyarisi from './components/BildirimUyarisi';
import HataSiniri from './components/HataSiniri';
import KurumLogosu from './components/KurumLogosu';
import IklimKarti from './components/IklimKarti';
import AnalizPaneli from './components/AnalizPaneli';
import PersonelGirisi from './components/PersonelGirisi';
import { KURUM } from './kurum';
import Ikon from './components/Ikon';

const YENILEME_MS = 5000;
const INCELEME_UYARI_ESIGI = 11; // aciliyet bu ve üstündeyse yeni inceleme ihbarı için uyarı

export default function App() {
  const [personel, setPersonel] = useState(() => personelOturumu());
  const [birim, setBirim] = useState(() => personelOturumu()?.birim || BIRIMLER[1].ad);
  const [gorunum, setGorunum] = useState('kumeler'); // 'kumeler' | 'inceleme'
  const [tumKumeler, setTumKumeler] = useState([]);
  const [inceleme, setInceleme] = useState([]);
  const [incelemeVar, setIncelemeVar] = useState(true); // backend /panel/inceleme destekliyor mu
  const [incelemeHata, setIncelemeHata] = useState('');
  const [yukleniyor, setYukleniyor] = useState(true);
  const [hata, setHata] = useState('');
  const [seciliId, setSeciliId] = useState(null);
  const [seciliIhbarId, setSeciliIhbarId] = useState(null);
  const [detay, setDetay] = useState(null);
  const [uyari, setUyari] = useState(null);           // küme uyarısı
  const [incelemeUyari, setIncelemeUyari] = useState(null);
  const [sonGuncelleme, setSonGuncelleme] = useState(null);
  const [anahtarGerekli, setAnahtarGerekli] = useState(false);
  const [durumFiltre, setDurumFiltre] = useState('acik'); // 'acik' | 'kapali' (düzeltilenler)
  const [kapaliKumeler, setKapaliKumeler] = useState([]);
  const [bilgi, setBilgi] = useState(null);  // kısa bilgi mesajı (toast)
  const [iklim, setIklim] = useState(null);
  const [iklimHata, setIklimHata] = useState('');
  const [senaryo, setSenaryo] = useState(null); // 'saganak' = demo, gerçek tahmin değil
  const [iklimYukleniyor, setIklimYukleniyor] = useState(false);
  const [analizAcik, setAnalizAcik] = useState(false);
  const bilinen = useRef(null);          // kume_id -> bildirim_sayisi (yeni ihbarı yakalamak için)
  const bilinenInceleme = useRef(null);  // ihbar_id kümesi

  // Tüm kümeleri düzenli aralıkla çek; birim filtresi istemcide yapılır,
  // böylece başka birimin sekmesindeyken gelen acil ihbar da kaçmaz.
  const yenile = useCallback(async () => {
    try {
      const liste = await getKumeler();
      const onceki = bilinen.current;
      if (onceki) {
        const degisen = liste.filter((k) => (onceki.get(k.kume_id) ?? 0) < k.bildirim_sayisi);
        // Yeni gelen her ihbar anında üstte görünür; birden çok varsa en öncelikli olan
        const yeni = [...degisen].sort((a, b) => b.oncelik_skoru - a.oncelik_skoru)[0];
        if (yeni) setUyari(yeni);
      }
      bilinen.current = new Map(liste.map((k) => [k.kume_id, k.bildirim_sayisi]));
      setTumKumeler(liste);
      setSonGuncelleme(new Date());
      setHata('');
      setAnahtarGerekli(false);
    } catch (e) {
      setHata(e.message);
      if (e instanceof YetkiHatasi) setAnahtarGerekli(true);
      setYukleniyor(false);
      return;
    }
    setYukleniyor(false);

    // İnceleme listesi ayrı: hata verirse küme paneli etkilenmez.
    try {
      const l = await getInceleme();
      const once = bilinenInceleme.current;
      if (once) {
        const yeniAcil = l.find((i) => !once.has(i.ihbar_id) && (i.aciliyet?.aciliyet_puani ?? 0) >= INCELEME_UYARI_ESIGI);
        if (yeniAcil) setIncelemeUyari(yeniAcil);
      }
      bilinenInceleme.current = new Set(l.map((i) => i.ihbar_id));
      setInceleme(l);
      setIncelemeVar(true);
      setIncelemeHata('');
    } catch (e) {
      if (/404/.test(e.message)) setIncelemeVar(false); // eski backend: sekmeyi gizle
      else setIncelemeHata(e.message);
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

  // İklim riski (GET /panel/iklim): açılışta, senaryo değişince ve 10 dakikada bir. Hata paneli etkilemez.
  useEffect(() => {
    if (!yetkili) return;
    let iptal = false;
    const cek = () => {
      setIklimYukleniyor(true);
      getIklim(senaryo)
        .then((v) => { if (!iptal) { setIklim(v); setIklimHata(''); } })
        .catch((e) => { if (!iptal) setIklimHata(e.message); })
        .finally(() => { if (!iptal) setIklimYukleniyor(false); });
    };
    cek();
    const t = setInterval(cek, 10 * 60 * 1000);
    return () => { iptal = true; clearInterval(t); };
  }, [yetkili, senaryo]);

  // Düzeltilenler: yalnızca o görünüm açıkken çekilir.
  useEffect(() => {
    if (!yetkili || durumFiltre !== 'kapali') return;
    let iptal = false;
    getKumeler('', 'kapali').then((l) => !iptal && setKapaliKumeler(l)).catch((e) => !iptal && setHata(e.message));
    return () => { iptal = true; };
  }, [yetkili, durumFiltre, sonGuncelleme]);

  useEffect(() => {
    if (!bilgi) return;
    const t = setTimeout(() => setBilgi(null), 7000);
    return () => clearTimeout(t);
  }, [bilgi]);

  const kumeler = useMemo(
    () => (durumFiltre === 'kapali' ? kapaliKumeler : tumKumeler).filter((k) => !birim || k.birim === birim),
    [tumKumeler, kapaliKumeler, durumFiltre, birim],
  );

  async function incelemeyiKararla(ihbarId, karar) {
    const s = await incelemeKarar(ihbarId, karar); // hata olursa kart gösterir
    setSeciliIhbarId(null);
    setBilgi(karar === 'onayla'
      ? `İhbar işe dönüştürüldü${s.kume_id ? ` (iş #${s.kume_id})` : ''}.`
      : 'İhbar reddedildi; iş açılmadı.');
    yenile();
  }

  async function isiCoz(id, not) {
    const s = await kumeyiCoz(id, not); // hata olursa kart gösterir
    setSeciliId(null);
    setBilgi(`İş #${id} düzeltildi olarak işaretlendi.`
      + (s.zaten_kapaliydi ? ' (Zaten kapalıydı.)' : '')
      + (s.sms_sayisi ? ` ${s.sms_sayisi} vatandaşa “arıza giderildi” SMS’i gönderildi (demo: gerçek SMS gitmez).` : ''));
    yenile();
  }

  // Seçili kümenin iş emri kartı (GET /kume/{id}); bildirim sayısı değişince yeniden çekilir.
  const seciliSayi = tumKumeler.find((k) => k.kume_id === seciliId)?.bildirim_sayisi;
  useEffect(() => {
    if (seciliId == null) { setDetay(null); return; }
    let iptal = false;
    getKume(seciliId).then((d) => !iptal && setDetay(d)).catch((e) => !iptal && setHata(e.message));
    return () => { iptal = true; };
  }, [seciliId, seciliSayi]);

  const seciliIhbar = inceleme.find((i) => i.ihbar_id === seciliIhbarId) || null;

  function sekmeDegistir(ad) {
    setGorunum('kumeler');
    setBirim(ad);
    setSeciliId(null);
  }
  function incelemeyeGec() {
    setGorunum('inceleme');
    setSeciliId(null);
  }

  const uyariyiKapat = useCallback(() => setUyari(null), []);
  const incelemeUyariKapat = useCallback(() => setIncelemeUyari(null), []);

  function uyariyiAc() {
    if (!uyari) return;
    setGorunum('kumeler');
    if (birim && uyari.birim !== birim) setBirim(uyari.birim);
    setSeciliId(uyari.kume_id);
    setUyari(null);
  }
  function incelemeUyariAc() {
    if (!incelemeUyari) return;
    setGorunum('inceleme');
    setSeciliIhbarId(incelemeUyari.ihbar_id);
    setIncelemeUyari(null);
  }

  function sahteVeriyiSifirla() {
    mockSifirla();
    bilinen.current = null;
    bilinenInceleme.current = null;
    setSeciliId(null);
    setSeciliIhbarId(null);
    yenile();
  }

  const sayac = useMemo(() => {
    const s = { P1: 0, P2: 0, P3: 0 };
    kumeler.forEach((k) => { s[k.oncelik_seviyesi] = (s[k.oncelik_seviyesi] || 0) + 1; });
    return s;
  }, [kumeler]);

  const incelemeModu = gorunum === 'inceleme';

  function girisYapildi(o) {
    setPersonel(o);
    if (o.birim) setBirim(o.birim);
    setAnahtarGerekli(false);
    bilinen.current = null;
    yenile();
  }

  function cikisYap() {
    personelCikis();
    setPersonel(null);
    setTumKumeler([]);
    setAnahtarGerekli(true);
  }

  if (!MOCK && (!personel || anahtarGerekli)) {
    return <PersonelGirisi onGiris={girisYapildi} mesaj={personel && anahtarGerekli ? 'Oturumunuzun süresi doldu, yeniden giriş yapın.' : ''} />;
  }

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
              SAHTE VERİ <Ikon ad="yenile" />
            </button>
          ) : (
            <span className="mod canli" title={API_URL}>CANLI</span>
          )}
        </div>
        <nav className="sekmeler">
          {BIRIMLER.filter((b) => !personel?.birim || b.ad === personel.birim).map((b) => (
            <button key={b.ad} className={!incelemeModu && b.ad === birim ? 'aktif' : ''} onClick={() => sekmeDegistir(b.ad)}>
              {b.etiket}
            </button>
          ))}
          {incelemeVar && (
            <button className={`inceleme-sekme ${incelemeModu ? 'aktif' : ''}`} onClick={incelemeyeGec}
              title="Fotoğrafta arıza tespit edilemeyen ya da kaydedilemeyen ihbarlar">
              İnceleme bekleyen
              {inceleme.length > 0 && <span className="sayi-rozet">{inceleme.length}</span>}
            </button>
          )}
        </nav>
        <button className="analiz-dugme" onClick={() => setAnalizAcik(true)} disabled={!yetkili}>
          <svg className="analiz-ikon" viewBox="0 0 16 16" aria-hidden="true">
            <path d="M2 13.5h12M4 11V8M7 11V5M10 11V7M13 11V3.5" />
          </svg>
          Haftalık analiz
        </button>
        {personel && (
          <div className="personel-rozet" title={personel.birim || 'Tüm birimler'}>
            <Ikon ad="kisi" /> <span>{personel.ad}</span>
            <button onClick={cikisYap} title="Çıkış"><Ikon ad="cikis" /></button>
          </div>
        )}
        <div className="guncelleme" title={`Her ${YENILEME_MS / 1000} sn yenilenir`}>
          <i className={hata ? 'kopuk' : 'bagli'} />
          {sonGuncelleme ? `Güncellendi ${sonGuncelleme.toLocaleTimeString('tr-TR')}` : 'Bağlanıyor…'}
        </div>
      </header>

      <BildirimUyarisi kume={uyari} onKapat={uyariyiKapat} onAc={uyariyiAc} />
      {!uyari && <BildirimUyarisi ihbar={incelemeUyari} onKapat={incelemeUyariKapat} onAc={incelemeUyariAc} />}
      {analizAcik && <AnalizPaneli onKapat={() => setAnalizAcik(false)} />}
      {bilgi && <div className="toast" role="status" onClick={() => setBilgi(null)}>{bilgi}</div>}

      <main className="govde">
        <aside className="sol">
          {incelemeModu ? (
            <>
              <div className="liste-baslik inceleme-baslik">
                İnceleme bekleyen · {inceleme.length} ihbar
                <small>Fotoğrafta arıza tespit edilemedi ya da kayıt hatası</small>
              </div>
              <HataSiniri ad="İnceleme listesi" anahtar={sonGuncelleme?.getTime()}>
                <IncelemeListesi liste={inceleme} seciliId={seciliIhbarId} onSec={setSeciliIhbarId} hata={incelemeHata} />
              </HataSiniri>
            </>
          ) : (
            <>
              {durumFiltre === 'kapali' ? (
                <div className="ozet tek">
                  <div style={{ borderColor: '#2e7d55' }}><b>{kumeler.length}</b><span>düzeltilen iş</span></div>
                </div>
              ) : (
                <div className="ozet">
                  {Object.entries(sayac).map(([p, n]) => (
                    <div key={p} style={{ borderColor: SEVIYE_RENK[p] }} title={SEVIYE[p].aciklama}>
                      <b>{n}</b><span>{SEVIYE[p].ad}</span>
                    </div>
                  ))}
                </div>
              )}
              <div className="durum-secici" role="tablist">
                <button className={durumFiltre === 'acik' ? 'aktif' : ''} onClick={() => { setDurumFiltre('acik'); setSeciliId(null); }}>
                  Açık işler
                </button>
                <button className={durumFiltre === 'kapali' ? 'aktif' : ''} onClick={() => { setDurumFiltre('kapali'); setSeciliId(null); }}>
                  <Ikon ad="onay" /> Düzeltilenler
                </button>
              </div>
              <div className="liste-baslik">{durumFiltre === 'kapali' ? 'Düzeltilen işler · en yeni önce' : 'İş listesi · öncelik sırası'}</div>
              <HataSiniri ad="İş listesi" anahtar={sonGuncelleme?.getTime()}>
                <IsListesi kumeler={kumeler} seciliId={seciliId} onSec={setSeciliId} yukleniyor={yukleniyor} hata={hata}
                  kapali={durumFiltre === 'kapali'} />
              </HataSiniri>
            </>
          )}
        </aside>

        <HataSiniri ad="Harita" anahtar={sonGuncelleme?.getTime()}>
          <OncelikHaritasi
            kumeler={incelemeModu ? tumKumeler : kumeler} seciliId={incelemeModu ? null : seciliId} onSec={setSeciliId}
            sekme={incelemeModu ? 'inceleme' : birim}
            bolgeler={incelemeModu ? null : bolgeler} kritikNoktalar={kritikNoktalar}
            inceleme={incelemeModu ? inceleme : null} seciliIhbarId={seciliIhbarId} onIhbarSec={setSeciliIhbarId}
            selNoktalari={incelemeModu ? [] : (iklim?.sel?.oncelikli_noktalar || [])}
          >
            {!incelemeModu && (
              <IklimKarti iklim={iklim} hata={iklimHata} senaryo={senaryo} onSenaryo={setSenaryo} yukleniyor={iklimYukleniyor}
                onNoktaSec={(n) => { setDurumFiltre('acik'); setBirim(''); setSeciliId(n.kume_id); }} />
            )}
          </OncelikHaritasi>
        </HataSiniri>

        {incelemeModu ? (
          seciliIhbar && (
            <aside className="sag">
              <HataSiniri ad="İnceleme kartı" anahtar={seciliIhbar.ihbar_id}>
                <IncelemeKarti ihbar={seciliIhbar} onKapat={() => setSeciliIhbarId(null)} onKarar={incelemeyiKararla} />
              </HataSiniri>
            </aside>
          )
        ) : detay && (
          <aside className="sag">
            <HataSiniri ad="İş emri kartı" anahtar={detay.kume_id}>
              <IsEmriKarti kume={detay} onKapat={() => setSeciliId(null)} onCoz={isiCoz} />
            </HataSiniri>
          </aside>
        )}
      </main>
    </div>
  );
}
