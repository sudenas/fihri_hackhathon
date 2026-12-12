// Vatandaş hesabı: giriş / kayıt ve "İhbarlarım" (kendi ihbarlarının canlı durumu).
// Backend: POST /hesap/kayit, POST /hesap/giris, GET /hesap/ihbarlarim (backend/app/main.py).
import { useEffect, useState } from 'react';
import { vatandasGiris, vatandasKayit, getIhbarlarim, vatandasFoto } from '../api';
import Ikon from '../components/Ikon';

const DURUM = {
  iletildi: { ad: 'Birim ilgileniyor', sinif: 'iletildi', ikon: 'saat' },
  duzeltildi: { ad: 'Düzeltildi', sinif: 'duzeltildi', ikon: 'onay' },
  inceleme: { ad: 'İnceleniyor', sinif: 'inceleme', ikon: 'arama' },
  reddedildi: { ad: 'Geçersiz sayıldı', sinif: 'reddedildi', ikon: 'kapat' },
};
const tarih = (iso) => new Date(iso).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });

export function GirisKayit({ onGiris }) {
  const [mod, setMod] = useState('giris'); // giris | kayit
  const [ad, setAd] = useState('');
  const [kimlik, setKimlik] = useState('');
  const [sifre, setSifre] = useState('');
  const [kvkk, setKvkk] = useState(false);
  const [hata, setHata] = useState('');
  const [bekliyor, setBekliyor] = useState(false);

  async function gonder(e) {
    e.preventDefault();
    setHata('');
    if (mod === 'kayit') {
      if (ad.trim().length < 2) return setHata('Adınızı yazın.');
      if (sifre.length < 8) return setHata('Şifre en az 8 karakter olmalı.');
      if (!kvkk) return setHata('Hesap açmak için KVKK aydınlatma metnini onaylayın.');
    }
    setBekliyor(true);
    try {
      onGiris(mod === 'kayit'
        ? await vatandasKayit({ ad: ad.trim(), kimlik: kimlik.trim(), sifre, kvkkOnay: kvkk })
        : await vatandasGiris({ kimlik: kimlik.trim(), sifre }));
    } catch (err) {
      setHata(err.message);
    } finally {
      setBekliyor(false);
    }
  }

  return (
    <form className="h-form" onSubmit={gonder}>
      <div className="h-mod">
        <button type="button" className={mod === 'giris' ? 'secili' : ''} onClick={() => { setMod('giris'); setHata(''); }}>Giriş yap</button>
        <button type="button" className={mod === 'kayit' ? 'secili' : ''} onClick={() => { setMod('kayit'); setHata(''); }}>Hesap oluştur</button>
      </div>
      <p className="v-soluk">
        {mod === 'kayit' ? 'Hesabınızla ihbarlarınızın durumunu takip eder, arıza giderilince haber alırsınız.'
          : 'Telefon numaranız ya da e-postanızla giriş yapın.'}
      </p>
      {mod === 'kayit' && (
        <>
          <label className="h-etiket" htmlFor="h-ad">Ad soyad</label>
          <input id="h-ad" className="v-girdi" autoComplete="name" value={ad} onChange={(e) => setAd(e.target.value)} />
        </>
      )}
      <label className="h-etiket" htmlFor="h-kimlik">Cep telefonu ya da e-posta</label>
      <input id="h-kimlik" className="v-girdi" autoComplete="username" inputMode="email" value={kimlik}
        placeholder="0532 123 45 67 ya da ad@ornek.com" onChange={(e) => setKimlik(e.target.value)} />
      <label className="h-etiket" htmlFor="h-sifre">Şifre</label>
      <input id="h-sifre" className="v-girdi" type="password" autoComplete={mod === 'kayit' ? 'new-password' : 'current-password'}
        value={sifre} onChange={(e) => setSifre(e.target.value)} placeholder={mod === 'kayit' ? 'En az 8 karakter' : ''} />
      {mod === 'kayit' && (
        <label className="v-onay">
          <input type="checkbox" checked={kvkk} onChange={(e) => setKvkk(e.target.checked)} />
          <span><b>KVKK aydınlatma ve açık rıza:</b> Adım ve telefon / e-postam yalnızca ihbarlarımı takip etmem ve
            arıza giderilince bilgilendirilmem için işlenir; belediye çalışanlarına gösterilmez. Hesabımı istediğim
            zaman sildirebilirim.</span>
        </label>
      )}
      {hata && <div className="v-hata">{hata}</div>}
      <button type="submit" className="v-buton" disabled={bekliyor}>
        {bekliyor ? 'Lütfen bekleyin…' : mod === 'kayit' ? 'Hesap oluştur' : 'Giriş yap'}
      </button>
    </form>
  );
}

function Foto({ dosya }) {
  const [url, setUrl] = useState(null);
  useEffect(() => {
    let iptal = false;
    vatandasFoto(dosya).then((u) => !iptal && setUrl(u)).catch(() => {});
    return () => { iptal = true; };
  }, [dosya]);
  return url ? <img src={url} alt="Gönderdiğiniz fotoğraf" /> : <span className="h-foto-bos"><Ikon ad="kamera" /></span>;
}

export function Ihbarlarim({ onBildir }) {
  const [liste, setListe] = useState(null);
  const [hata, setHata] = useState('');

  useEffect(() => {
    let iptal = false;
    const cek = () => getIhbarlarim().then((v) => !iptal && (setListe(v), setHata(''))).catch((e) => !iptal && setHata(e.message));
    cek();
    const t = setInterval(cek, 10000); // canlı: belediye işi kapatınca birkaç saniyede "Düzeltildi" olur
    return () => { iptal = true; clearInterval(t); };
  }, []);

  if (hata) return <div className="h-sayfa"><div className="v-hata">{hata}</div></div>;
  if (!liste) return <div className="h-sayfa v-soluk">Yükleniyor…</div>;
  if (!liste.length) {
    return (
      <div className="h-sayfa h-bos">
        <Ikon ad="liste" boyut={36} />
        <p>Henüz ihbarınız yok.</p>
        <button className="v-buton" onClick={onBildir}>Arıza bildir</button>
      </div>
    );
  }
  return (
    <div className="h-sayfa">
      <p className="v-soluk h-canli"><i /> Durumlar canlı güncellenir</p>
      {liste.map((i) => {
        const d = DURUM[i.durum] || DURUM.inceleme;
        return (
          <div key={`${i.zaman}-${i.foto}`} className="h-kart">
            <div className="h-foto"><Foto dosya={i.foto} /></div>
            <div className="h-govde">
              <b>{i.tur ? i.tur[0].toLocaleUpperCase('tr-TR') + i.tur.slice(1) : 'İhbar'}</b>
              <span className="v-soluk">{tarih(i.zaman)}</span>
              <span className={`h-durum ${d.sinif}`}><Ikon ad={d.ikon} /> {d.ad}
                {i.durum === 'duzeltildi' && i.cozulme_zamani ? ` · ${tarih(i.cozulme_zamani)}` : ''}</span>
              {i.birim && i.durum === 'iletildi' && <span className="v-soluk">{i.birim}</span>}
              {i.ayni_yeri_bildiren > 1 && <span className="v-soluk">Aynı yeri {i.ayni_yeri_bildiren} kişi bildirdi</span>}
            </div>
          </div>
        );
      })}
    </div>
  );
}
