import { useState } from 'react';

// Tek serili küçük grafik (çizgi ya da çubuk). Tek eksen; eşikler kesikli gri çizgi.
// Renk: mavi #257de0 (dataviz doğrulayıcısından geçti). Üzerine gelince değer ipucu; ekran okuyucu için tablo özeti.
const MAVI = '#257de0';

export default function MiniGrafik({
  veri, tur = 'cizgi', esikler = [], yukseklik = 56, birim = '', etiketBicim = (x) => x, deger = (d) => d.deger,
  vurgu = () => false, baslik,
}) {
  const [secili, setSecili] = useState(null);
  if (!veri?.length) return null;
  const G = 300, Y = yukseklik, ust = 6, alt = 4;
  const degerler = veri.map(deger);
  const enBuyuk = Math.max(...degerler, ...esikler.map((e) => e.deger), 0.0001);
  const enKucuk = tur === 'cubuk' ? 0 : Math.min(...degerler, ...esikler.map((e) => e.deger)) * 0.9;
  const y = (v) => ust + (Y - ust - alt) * (1 - (v - enKucuk) / (enBuyuk - enKucuk || 1));
  const adim = G / veri.length;
  const x = (i) => adim * i + adim / 2;
  const nokta = veri.map((d, i) => `${x(i).toFixed(1)},${y(deger(d)).toFixed(1)}`).join(' ');
  const s = secili != null ? veri[secili] : null;

  return (
    <div className="mini-grafik" onMouseLeave={() => setSecili(null)}>
      <svg viewBox={`0 0 ${G} ${Y}`} preserveAspectRatio="none" role="img" aria-label={baslik}>
        {esikler.map((e) => (
          <line key={e.etiket} x1="0" x2={G} y1={y(e.deger)} y2={y(e.deger)} stroke="#9aa5b1" strokeWidth="1"
            strokeDasharray="3 3" vectorEffect="non-scaling-stroke" />
        ))}
        {tur === 'cubuk'
          ? veri.map((d, i) => {
            const v = deger(d), h = Math.max(Y - alt - y(v), v > 0 ? 1.5 : 0);
            return (
              <rect key={i} x={x(i) - Math.min(adim * 0.32, 7)} width={Math.min(adim * 0.64, 14)} y={Y - alt - h} height={h}
                rx="2" fill={vurgu(d) ? '#0f4a96' : MAVI} opacity={secili == null || secili === i ? 1 : 0.55} />
            );
          })
          : <polyline points={nokta} fill="none" stroke={MAVI} strokeWidth="2" vectorEffect="non-scaling-stroke"
            strokeLinejoin="round" strokeLinecap="round" />}
        {tur === 'cizgi' && s && (
          <>
            <line x1={x(secili)} x2={x(secili)} y1={ust} y2={Y - alt} stroke="#9aa5b1" strokeWidth="1" vectorEffect="non-scaling-stroke" />
            <circle cx={x(secili)} cy={y(deger(s))} r="4" fill={MAVI} stroke="#fff" strokeWidth="2" vectorEffect="non-scaling-stroke" />
          </>
        )}
        {/* görünmez geniş vuruş alanları */}
        {veri.map((_, i) => (
          <rect key={`h${i}`} x={adim * i} width={adim} y="0" height={Y} fill="transparent"
            onMouseEnter={() => setSecili(i)} onFocus={() => setSecili(i)} tabIndex={-1} />
        ))}
      </svg>
      <div className="mini-grafik-alt">
        {s ? <span className="mini-ipucu"><b>{etiketBicim(s)}</b> · {deger(s)}{birim}</span>
          : <span>{etiketBicim(veri[0])} → {etiketBicim(veri[veri.length - 1])}</span>}
        {esikler.length > 0 && <span className="mini-esik">┄ {esikler.map((e) => e.etiket).join(' / ')}</span>}
      </div>
      <table className="gorunmez">
        <caption>{baslik}</caption>
        <tbody>{veri.map((d, i) => <tr key={i}><td>{etiketBicim(d)}</td><td>{deger(d)}{birim}</td></tr>)}</tbody>
      </table>
    </div>
  );
}
