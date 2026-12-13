import { useEffect } from 'react';
import { seviyeAdi, sinifAdi } from '../sabitler';
import { NEDEN_AD } from '../inceleme';
import Ikon from './Ikon';

// Ekranın üstünde uyarı:
//  - kume: bildirim_gonder: true gelen küme (kırmızı)
//  - ihbar: aciliyeti yüksek ama kümeye düşmemiş, inceleme bekleyen ihbar (lacivert)
export default function BildirimUyarisi({ kume, ihbar, onAc, onKapat }) {
  const var_ = kume || ihbar;
  useEffect(() => {
    if (!var_) return;
    const t = setTimeout(onKapat, 15000);
    return () => clearTimeout(t);
  }, [var_, onKapat]);

  if (!var_) return null;
  if (ihbar) {
    return (
      <div className="bildirim inceleme" role="alert">
        <span className="bildirim-ikon"><Ikon ad="not" /></span>
        <div onClick={onAc} className="bildirim-metin">
          <b>İnceleme bekliyor · aciliyet {ihbar.aciliyet?.aciliyet_puani ?? 0}/15</b>
          <span>“{(ihbar.aciklama || '').slice(0, 80)}” · {(NEDEN_AD[ihbar.inceleme_nedeni]?.kisa || 'inceleme gerekli').toLocaleLowerCase('tr')}. Görmek için tıklayın.</span>
        </div>
        <button className="kapat" onClick={onKapat} aria-label="Kapat">×</button>
      </div>
    );
  }
  return (
    <div className={`bildirim ${kume.bildirim_gonder ? '' : 'yeni'}`} role="alert">
      <span className="bildirim-ikon"><Ikon ad="zil" /></span>
      <div onClick={onAc} className="bildirim-metin">
        <b>Yeni ihbar · {seviyeAdi(kume.oncelik_seviyesi)} · öncelik {kume.oncelik_skoru}/100</b>
        <span>{sinifAdi(kume.sinif)} → {kume.birim} bilgilendirildi ({kume.bildirim_sayisi} bildirim). Görmek için tıklayın.</span>
      </div>
      <button className="kapat" onClick={onKapat} aria-label="Kapat">×</button>
    </div>
  );
}
