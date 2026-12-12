// Belediye başarıları: vatandaş uygulamasının ilk ekranı (karekodla açılır).
// Kaynak: GET /kamu/karne (backend/app/main.py > kamu_karne). Yalnızca toplu sayılar, kişisel veri yok.
import { useEffect, useState } from 'react';
import { getKarne } from '../api';
import Ikon from '../components/Ikon';

const saatYaz = (s) => {
  if (s == null) return '—';
  if (s < 24) return `${Math.round(s)} saat`;
  return `${(s / 24).toFixed(1).replace('.', ',')} gün`;
};
const kisaTarih = (iso) => new Date(iso).toLocaleDateString('tr-TR', { day: 'numeric', month: 'short' });

// Kümülatif: dönem boyunca toplam giderilen (dolu alan) ve toplam gelen (kesikli çizgi).
function BirikimliGrafik({ gunluk }) {
  const seri = gunluk.reduce((acc, d) => {
    const onceki = acc[acc.length - 1] || { gelen: 0, cozulen: 0 };
    return [...acc, { tarih: d.tarih, gelen: onceki.gelen + d.gelen, cozulen: onceki.cozulen + d.cozulen }];
  }, []);
  const enCok = Math.max(1, ...seri.map((d) => Math.max(d.gelen, d.cozulen)));
  const W = 300, H = 120, n = Math.max(1, seri.length - 1);
  const x = (i) => (i / n) * W;
  const y = (v) => H - 6 - (v / enCok) * (H - 18);
  const cizgi = (a) => seri.map((d, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(d[a]).toFixed(1)}`).join(' ');
  const son = seri[seri.length - 1] || { gelen: 0, cozulen: 0 };
  return (
    <svg className="b-grafik" viewBox={`0 0 ${W} ${H}`} role="img"
      aria-label={`Dönem boyunca ${son.cozulen} arıza giderildi, ${son.gelen} ihbar geldi`}>
      {[0.25, 0.5, 0.75].map((o) => <line key={o} x1="0" x2={W} y1={y(enCok * o)} y2={y(enCok * o)} className="b-izgara" />)}
      <path d={`${cizgi('cozulen')} L${W},${H - 6} L0,${H - 6} Z`} className="b-alan" />
      <path d={cizgi('cozulen')} className="b-cizgi" />
      <path d={cizgi('gelen')} className="b-cizgi-gelen" />
      <circle cx={x(n)} cy={y(son.cozulen)} r="3.5" className="b-nokta" />
    </svg>
  );
}

// Haftalık ortalama çözüm süresi: çubuklar kısaldıkça belediye hızlanıyor.
function HizGrafik({ haftalar }) {
  const dolu = haftalar.filter((h) => h.ortalama_saat != null);
  if (!dolu.length) return <p className="v-soluk">Henüz yeterli veri yok.</p>;
  const enCok = Math.max(...dolu.map((h) => h.ortalama_saat));
  const ilk = dolu[0].ortalama_saat, son = dolu[dolu.length - 1].ortalama_saat;
  const fark = ilk ? Math.round(((ilk - son) / ilk) * 100) : 0;
  return (
    <>
    {dolu.length > 1 && fark !== 0 && (
      <p className={`b-egilim ${fark > 0 ? 'iyi' : ''}`}>
        {fark > 0 ? `Çözüm süresi ${dolu.length} haftada %${fark} kısaldı` : `Çözüm süresi %${-fark} uzadı`}
        <span> ({saatYaz(ilk)} → {saatYaz(son)})</span>
      </p>
    )}
    <div className="b-hiz">
      {haftalar.map((h) => (
        <div key={h.hafta_basi} className="b-hiz-sutun" title={`${kisaTarih(h.hafta_basi)} haftası: ${saatYaz(h.ortalama_saat)}, ${h.adet} iş`}>
          <small>{h.ortalama_saat != null ? saatYaz(h.ortalama_saat).replace(' saat', 's').replace(' gün', 'g') : ''}</small>
          <i style={{ height: `${h.ortalama_saat != null ? Math.max(4, (h.ortalama_saat / enCok) * 100) : 0}%` }} />
          <span>{kisaTarih(h.hafta_basi)}</span>
        </div>
      ))}
    </div>
    </>
  );
}

function OranHalkasi({ oran }) {
  const r = 34, cevre = 2 * Math.PI * r;
  return (
    <svg className="b-halka" viewBox="0 0 84 84" role="img" aria-label={`Çözülme oranı yüzde ${oran}`}>
      <circle cx="42" cy="42" r={r} className="b-halka-zemin" />
      <circle cx="42" cy="42" r={r} className="b-halka-dolu" strokeDasharray={`${(oran / 100) * cevre} ${cevre}`} />
      <text x="42" y="47" textAnchor="middle">%{oran}</text>
    </svg>
  );
}

export default function Karne({ onBildir }) {
  const [gun, setGun] = useState(30);
  const [k, setK] = useState(null);
  const [hata, setHata] = useState('');

  useEffect(() => {
    let iptal = false;
    getKarne(gun).then((v) => !iptal && (setK(v), setHata(''))).catch((e) => !iptal && setHata(e.message));
    return () => { iptal = true; };
  }, [gun]);

  if (hata) return <div className="k-sayfa"><div className="v-hata">Veriler alınamadı: {hata}</div></div>;
  if (!k) return <div className="k-sayfa v-soluk">Yükleniyor…</div>;

  const oran = Math.round((k.cozulen_is / Math.max(1, k.cozulen_is + k.acik_is)) * 100);
  const birimEnCok = Math.max(1, ...k.birimler.map((b) => b.cozulen_is));
  return (
    <div className="k-sayfa">
      <div className="k-donem">
        {[7, 30].map((d) => (
          <button key={d} className={gun === d ? 'secili' : ''} onClick={() => { setHata(''); setGun(d); }}>
            {d === 7 ? 'Son 7 gün' : 'Son 30 gün'}
          </button>
        ))}
      </div>

      <div className="b-kahraman">
        <div>
          <span>Son {k.donem_gun} günde</span>
          <b>{k.cozulen_is} arıza giderildi</b>
          <span>ortalama {saatYaz(k.ortalama_cozum_saat)} içinde</span>
        </div>
        <OranHalkasi oran={oran} />
      </div>

      <div className="k-kutu">
        <div className="k-baslik"><span>Giderilen arızalar</span><b>{k.cozulen_is} / {k.gelen_ihbar} ihbar</b></div>
        <BirikimliGrafik gunluk={k.gunluk} />
        <div className="k-lejant"><span><i className="b-l-cozulen" />giderilen (toplam)</span><span><i className="b-l-gelen" />gelen ihbar (toplam)</span></div>
      </div>

      <div className="k-kutu">
        <div className="k-baslik"><span>Haftalık ortalama çözüm süresi</span></div>
        <HizGrafik haftalar={k.haftalik_cozum || []} />
      </div>

      <div className="k-kutu">
        <div className="k-baslik"><span>Birimlere göre giderilen</span></div>
        {k.birimler.map((b) => (
          <div key={b.birim} className="b-birim">
            <div className="b-birim-ust"><span>{b.birim}</span><b>{b.cozulen_is}</b></div>
            <div className="k-cubuk"><i style={{ width: `${(b.cozulen_is / birimEnCok) * 100}%` }} /></div>
          </div>
        ))}
      </div>

      {k.son_duzeltilenler?.length > 0 && (
        <div className="k-kutu">
          <div className="k-baslik"><span>Son giderilenler</span></div>
          {k.son_duzeltilenler.map((s, i) => (
            <div key={i} className="k-son"><span className="k-tik"><Ikon ad="onay" /></span><div><b>{s.tur}</b><span>{s.birim}</span></div><small>{s.tarih}</small></div>
          ))}
        </div>
      )}

      <div className="b-kucuk">
        <div><b>{k.acik_is}</b><span>iş sürüyor</span></div>
        <div><b>{k.kamera_tespiti}</b><span>kamerayla bulundu</span></div>
        <div><b>{k.yapay_zeka_elenen}</b><span>sahte fotoğraf elendi</span></div>
      </div>
      {k.ornek && <p className="v-soluk k-dip">Örnek veri gösteriliyor.</p>}
      <button className="v-buton" onClick={onBildir}>Arıza bildirmeye geç</button>
    </div>
  );
}
