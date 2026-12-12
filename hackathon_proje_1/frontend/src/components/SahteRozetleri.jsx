import { sahteRozetleri } from '../api';

// nlp/sahte_ihbar.py sonucunu küçük rozetler olarak gösterir. Bilgi amaçlıdır; ihbarı reddetmez.
export default function SahteRozetleri({ kontrol, sadeceUyari = false }) {
  const rozetler = sahteRozetleri(kontrol).filter((r) => !sadeceUyari || r.tur === 'uyari');
  if (!rozetler.length) return null;
  return (
    <span className="rozetler">
      {rozetler.map((r) => (
        <span key={r.metin} className={`srozet ${r.tur}`} title={r.aciklama}>{r.metin}</span>
      ))}
    </span>
  );
}
