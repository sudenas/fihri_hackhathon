import { SEVIYE, SEVIYE_RENK, seviyeAdi, seviyeKisa, sinifAdi } from '../sabitler';
import { konumluMu } from '../api';
import Ikon from './Ikon';

const gunAy = (iso) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('tr-TR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
};

export default function IsListesi({ kumeler, seciliId, onSec, yukleniyor, hata, kapali = false }) {
  if (hata) return <div className="liste-bos hata-metin">Veri alınamadı: {hata}</div>;
  if (yukleniyor && !kumeler.length) return <div className="liste-bos">Yükleniyor…</div>;
  if (!kumeler.length) {
    return <div className="liste-bos">{kapali ? 'Henüz düzeltildi olarak işaretlenen iş yok.' : 'Bu birimde açık iş yok.'}</div>;
  }
  return (
    <ol className={`is-listesi ${kapali ? 'kapali-liste' : ''}`}>
      {kumeler.map((k, i) => (
        <li
          key={k.kume_id}
          className={k.kume_id === seciliId ? 'secili' : ''}
          onClick={() => onSec(k.kume_id)}
        >
          {!kapali && <span className="sira">{i + 1}</span>}
          {kapali ? (
            <span className="rozet duzeltildi" title="Düzeltildi"><Ikon ad="onay" /></span>
          ) : (
            <span className={`rozet seviye-${k.oncelik_seviyesi}`} style={{ background: SEVIYE_RENK[k.oncelik_seviyesi] }}
              title={`${seviyeAdi(k.oncelik_seviyesi)}: ${SEVIYE[k.oncelik_seviyesi]?.aciklama || ''}`}>
              {seviyeKisa(k.oncelik_seviyesi)}
            </span>
          )}
          <div className="is-bilgi">
            <div className="is-baslik">
              {sinifAdi(k.sinif)}
              {!kapali && k.bildirim_gonder && <span className="acil-isaret" title="Anında bildirim">●</span>}
            </div>
            <div className="is-alt">
              {kapali ? (
                <>#{k.kume_id} · {gunAy(k.cozulme_zamani)} düzeltildi · {k.bildirim_sayisi} bildirim</>
              ) : (
                <>
                  #{k.kume_id} · {k.bildirim_sayisi} bildirim
                  {k.onceki_kume_id != null && <> · <Ikon ad="tekrar" /> yeniden bozuldu</>}
                  {k.kok_neden_uyarilari?.length > 0 && <> · <Ikon ad="anahtar" /> kök neden</>}
                  {k.aciliyet?.celiski && <> · <Ikon ad="uyari" /> çelişki</>}
                  {k.telefon_sayisi > 0 && <> · <Ikon ad="telefon" /> {k.telefon_sayisi}</>}
                  {!konumluMu(k) && <> · <Ikon ad="konum" /> konum yok</>}
                </>
              )}
            </div>
          </div>
          {!kapali && <span className="skor" title="Öncelik puanı (0–100)">{k.oncelik_skoru}</span>}
        </li>
      ))}
    </ol>
  );
}
