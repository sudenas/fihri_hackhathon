// Belediye paneli girişi: personel kullanıcı adı ve şifresi (POST /panel/giris).
// Birim personeli yalnızca kendi biriminin işlerini görür; yönetici hepsini.
import { useState } from 'react';
import { personelGiris } from '../api';
import { KURUM } from '../kurum';
import KurumLogosu from './KurumLogosu';
import Ikon from './Ikon';

export default function PersonelGirisi({ onGiris, mesaj }) {
  const [kullanici, setKullanici] = useState('');
  const [sifre, setSifre] = useState('');
  const [hata, setHata] = useState('');
  const [bekliyor, setBekliyor] = useState(false);

  async function gonder(e) {
    e.preventDefault();
    if (!kullanici.trim() || !sifre) return setHata('Kullanıcı adı ve şifre gerekli.');
    setBekliyor(true); setHata('');
    try {
      onGiris(await personelGiris(kullanici.trim().toLowerCase(), sifre));
    } catch (err) {
      setHata(err.message);
    } finally {
      setBekliyor(false);
    }
  }

  return (
    <div className="pg-sayfa">
      <form className="pg-kart" onSubmit={gonder}>
        <div className="pg-ust">
          <KurumLogosu boyut={52} />
          <div><span>{KURUM.ad}</span><b>Altyapı Arıza Paneli</b></div>
        </div>
        <h1>Personel girişi</h1>
        {mesaj && <p className="pg-bilgi">{mesaj}</p>}
        <label htmlFor="pg-kullanici">Kullanıcı adı</label>
        <input id="pg-kullanici" autoComplete="username" value={kullanici} onChange={(e) => setKullanici(e.target.value)}
          placeholder="ör. fen.isleri" autoFocus />
        <label htmlFor="pg-sifre">Şifre</label>
        <input id="pg-sifre" type="password" autoComplete="current-password" value={sifre} onChange={(e) => setSifre(e.target.value)} />
        {hata && <div className="pg-hata">{hata}</div>}
        <button type="submit" className="birincil" disabled={bekliyor}>
          <Ikon ad="kilit" /> {bekliyor ? 'Giriş yapılıyor…' : 'Giriş yap'}
        </button>
        <p className="pg-not">Birim personeli yalnızca kendi biriminin işlerini görür. Oturum 12 saat sonra kapanır.</p>
      </form>
    </div>
  );
}
