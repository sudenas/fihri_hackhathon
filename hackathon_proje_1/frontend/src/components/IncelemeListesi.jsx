import { supheliMi } from '../api';
import { NEDEN_AD, zamanOnce } from '../inceleme';
import Ikon from './Ikon';

// GET /panel/inceleme: kümeye düşmeyen ihbarlar. Aciliyet puanı yüksek olanlar kırmızı kenarlı.
export default function IncelemeListesi({ liste, seciliId, onSec, hata }) {
  if (hata) return <div className="liste-bos hata-metin">İnceleme listesi alınamadı: {hata}</div>;
  if (!liste.length) return <div className="liste-bos">İnceleme bekleyen ihbar yok.</div>;
  return (
    <ol className="is-listesi inceleme-listesi">
      {liste.map((i) => {
        const p = i.aciliyet?.aciliyet_puani ?? 0;
        return (
          <li
            key={i.ihbar_id}
            className={`${i.ihbar_id === seciliId ? 'secili' : ''} ${p >= 11 ? 'acil-kenar' : ''}`}
            onClick={() => onSec(i.ihbar_id)}
          >
            <span className="rozet gri">{NEDEN_AD[i.inceleme_nedeni]?.kisa || 'İnceleme'}</span>
            <div className="is-bilgi">
              <div className="is-baslik">“{i.aciklama || 'açıklama yok'}”</div>
              <div className="is-alt">
                {zamanOnce(i.zaman)} · aciliyet {p}/15
                {supheliMi(i.sahte_kontrol) && <> · <Ikon ad="uyari" /> şüpheli</>}
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
