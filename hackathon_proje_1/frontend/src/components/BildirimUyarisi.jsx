import { useEffect } from 'react';
import { sinifAdi } from '../sabitler';

// bildirim_gonder: true gelen ihbarda ekranın üstünde kırmızı uyarı.
export default function BildirimUyarisi({ kume, onAc, onKapat }) {
  useEffect(() => {
    if (!kume) return;
    const t = setTimeout(onKapat, 15000);
    return () => clearTimeout(t);
  }, [kume, onKapat]);

  if (!kume) return null;
  return (
    <div className="bildirim" role="alert">
      <span className="bildirim-ikon">🚨</span>
      <div onClick={onAc} className="bildirim-metin">
        <b>ACİL · {kume.oncelik_seviyesi} · Skor {kume.oncelik_skoru}</b>
        <span>{sinifAdi(kume.sinif)} → {kume.birim} bilgilendirildi ({kume.bildirim_sayisi} bildirim). Görmek için tıklayın.</span>
      </div>
      <button className="kapat" onClick={onKapat} aria-label="Kapat">×</button>
    </div>
  );
}
