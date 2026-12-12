import { SEVIYE_RENK, sinifAdi } from '../sabitler';
import { konumluMu } from '../api';

export default function IsListesi({ kumeler, seciliId, onSec, yukleniyor, hata }) {
  if (hata) return <div className="liste-bos hata-metin">Veri alınamadı: {hata}</div>;
  if (yukleniyor && !kumeler.length) return <div className="liste-bos">Yükleniyor…</div>;
  if (!kumeler.length) return <div className="liste-bos">Bu birimde açık iş yok.</div>;
  return (
    <ol className="is-listesi">
      {kumeler.map((k, i) => (
        <li
          key={k.kume_id}
          className={k.kume_id === seciliId ? 'secili' : ''}
          onClick={() => onSec(k.kume_id)}
        >
          <span className="sira">{i + 1}</span>
          <span className="rozet" style={{ background: SEVIYE_RENK[k.oncelik_seviyesi] }}>
            {k.oncelik_seviyesi}
          </span>
          <div className="is-bilgi">
            <div className="is-baslik">
              {sinifAdi(k.sinif)}
              {k.bildirim_gonder && <span className="acil-isaret" title="Anında bildirim">●</span>}
            </div>
            <div className="is-alt">
              #{k.kume_id} · {k.bildirim_sayisi} bildirim
              {k.kok_neden_uyarilari?.length > 0 && ' · ⚠ kök neden'}
              {k.aciliyet?.celiski && ' · ⚠ çelişki'}
              {!konumluMu(k) && ' · 📍 konum yok'}
            </div>
          </div>
          <span className="skor">{k.oncelik_skoru}</span>
        </li>
      ))}
    </ol>
  );
}
