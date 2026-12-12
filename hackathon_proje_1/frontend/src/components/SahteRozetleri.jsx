import { sahteRozetleri } from '../api';
import Ikon from './Ikon';

// nlp/sahte_ihbar.py sonucunu küçük rozetler olarak gösterir. Bilgi amaçlıdır; ihbarı reddetmez.
export default function SahteRozetleri({ kontrol, sadeceUyari = false }) {
  const rozetler = sahteRozetleri(kontrol).filter((r) => !sadeceUyari || r.tur === 'uyari');
  if (!rozetler.length) return null;
  return (
    <span className="rozetler">
      {rozetler.map((r) => (
        <span key={r.metin} className={`srozet ${r.tur}`} title={r.aciklama}><Ikon ad={r.ikon} /> {r.metin}</span>
      ))}
    </span>
  );
}
