import { useEffect, useState } from 'react';
import { fotoGetir } from '../api';
import SahteRozetleri from './SahteRozetleri';
import { NEDEN_AD, zamanOnce } from '../inceleme';
import Ikon from './Ikon';

function Foto({ url }) {
  const [adres, setAdres] = useState(null);
  const [bozuk, setBozuk] = useState(false);
  useEffect(() => {
    let iptal = false;
    fotoGetir(url).then((a) => !iptal && setAdres(a)).catch(() => !iptal && setBozuk(true));
    return () => { iptal = true; };
  }, [url]);
  if (!url) return <div className="foto-yok">Fotoğraf yok</div>;
  if (bozuk) return <div className="foto-yok">Fotoğraf yüklenemedi</div>;
  if (!adres) return <div className="foto-yok">Fotoğraf yükleniyor…</div>;
  return <div className="foto-kap"><img src={adres} alt="İhbar fotoğrafı" /></div>;
}

// Kümeye düşmemiş tek bir ihbar (GET /panel/inceleme elemanı).
function KararAlani({ ihbar, onKarar }) {
  const [bekliyor, setBekliyor] = useState(null);
  const [hata, setHata] = useState('');
  async function karar(k) {
    setBekliyor(k);
    setHata('');
    try {
      await onKarar(ihbar.ihbar_id, k);
    } catch (e) {
      setHata(e.message);
      setBekliyor(null);
    }
  }
  if (ihbar.inceleme_durumu && ihbar.inceleme_durumu !== 'bekliyor') return null;
  return (
    <div className="karar-alani">
      {ihbar.ise_donusturulebilir && (
        <button className="birincil cozum-dugme" disabled={bekliyor != null} onClick={() => karar('onayla')}
          title="İhbar gerçek: kümelemeye eklenir, iş listesine düşer">
          {bekliyor === 'onayla' ? 'Açılıyor…' : <><Ikon ad="onay" /> İşe dönüştür</>}
        </button>
      )}
      <button className="reddet-dugme" disabled={bekliyor != null} onClick={() => karar('reddet')}
        title="Arıza yok / geçersiz ihbar: iş açılmaz">
        {bekliyor === 'reddet' ? 'Reddediliyor…' : <><Ikon ad="kapat" /> Reddet</>}
      </button>
      {!ihbar.ise_donusturulebilir && (
        <span className="cozum-bilgi">Fotoğrafta arıza tespit edilmediği için doğrudan işe dönüştürülemez.</span>
      )}
      {hata && <div className="uyari kirmizi">{hata}</div>}
    </div>
  );
}

const KAYNAK_AD = { vatandas: 'Vatandaş', kamera_kamyon: 'Kamera (çöp kamyonu)', kamera_saha: 'Kamera (saha)' };

export default function IncelemeKarti({ ihbar, onKapat, onKarar }) {
  if (!ihbar) return null;
  const a = ihbar.aciliyet || {};
  const p = a.aciliyet_puani ?? 0;
  const neden = NEDEN_AD[ihbar.inceleme_nedeni];
  return (
    <div className="kart">
      <div className="kart-ust" style={{ borderColor: '#78909c' }}>
        <div>
          <div className="kart-baslik">İnceleme bekleyen ihbar</div>
          <div className="kart-alt">No {ihbar.ihbar_id} · {zamanOnce(ihbar.zaman)}</div>
        </div>
        <div className="skor-kutu" style={{ background: p >= 11 ? '#d32f2f' : p >= 6 ? '#f57c00' : '#78909c' }}>
          <div className="skor-buyuk">{p}</div>
          <div>/15</div>
        </div>
        {onKapat && <button className="kapat" onClick={onKapat} aria-label="Kapat">×</button>}
      </div>

      {neden && <div className={`uyari ${ihbar.inceleme_nedeni === 'kayit_hatasi' ? 'kirmizi' : 'mavi'}`}>{neden.uzun}</div>}
      {a.celiski && a.celiski_aciklama && <div className="uyari turuncu"><Ikon ad="uyari" /> {a.celiski_aciklama}</div>}
      {onKarar && <KararAlani ihbar={ihbar} onKarar={onKarar} />}

      <Foto key={ihbar.foto_url || 'yok'} url={ihbar.foto_url} />

      <div className="bolum">
        <div className="bolum-baslik">Vatandaş açıklaması</div>
        <p className="aciklama">“{ihbar.aciklama || '—'}”</p>
      </div>
      <div className="bolum">
        <div className="satir"><span>Aciliyet (metin)</span><b>{p}/15{a.seviye ? ` · ${a.seviye}` : ''}</b></div>
        {a.risk_ifadeleri?.length > 0 && <div className="satir"><span>Risk ifadeleri</span><b>{a.risk_ifadeleri.join(', ')}</b></div>}
        {ihbar.kaynak && <div className="satir"><span>Kaynak</span><b>{KAYNAK_AD[ihbar.kaynak] || ihbar.kaynak}</b></div>}
        {ihbar.yapay_zeka && (
          <div className="satir"><span>Yapay zekâ kontrolü</span>
            <b>{({ yapay: 'Yapay zekâ üretimi', supheli: 'Şüpheli', temiz: 'Temiz' })[ihbar.yapay_zeka.karar] || ihbar.yapay_zeka.karar || '—'}
              {ihbar.yapay_zeka.kanit ? ` (${ihbar.yapay_zeka.kanit})` : ''}</b></div>
        )}
        {Number.isFinite(ihbar.enlem) && (
          <div className="satir"><span>Konum</span><b>{ihbar.enlem.toFixed(5)}, {ihbar.boylam.toFixed(5)}</b></div>
        )}
      </div>
      {ihbar.sahte_kontrol && (
        <div className="bolum">
          <div className="bolum-baslik">Sahte / tekrar ihbar kontrolü</div>
          <SahteRozetleri kontrol={ihbar.sahte_kontrol} />
        </div>
      )}
      <div className="kart-dipnot">
        Bu liste backend belleğinde tutulur; sunucu yeniden başlarsa boşalır.
      </div>
    </div>
  );
}
