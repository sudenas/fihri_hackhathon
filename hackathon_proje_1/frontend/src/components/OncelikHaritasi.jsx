import { useEffect, useMemo } from 'react';
import { MapContainer, TileLayer, CircleMarker, Tooltip, useMap } from 'react-leaflet';
import { SEVIYE_RENK, sinifAdi } from '../sabitler';
import { konumluMu } from '../api';

// Veri değişince haritayı tüm noktaları gösterecek şekilde ortalar (ilçe değişirse kendiliğinden kayar).
function SinirlaraSigdir({ kumeler, anahtar }) {
  const map = useMap();
  useEffect(() => {
    if (!kumeler.length) return;
    map.fitBounds(kumeler.map((k) => [k.enlem, k.boylam]), { padding: [40, 40], maxZoom: 16 });
    // yalnızca sekme değişince yeniden sığdır, her yenilemede değil
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [anahtar, kumeler.length === 0]);
  return null;
}

function SeciliyeUc({ secili }) {
  const map = useMap();
  useEffect(() => {
    if (secili) map.flyTo([secili.enlem, secili.boylam], Math.max(map.getZoom(), 16), { duration: 0.6 });
  }, [secili, map]);
  return null;
}

const yaricap = (n) => 7 + 4 * Math.sqrt(n);

export default function OncelikHaritasi({ kumeler: hepsi, seciliId, onSec, sekme }) {
  const kumeler = useMemo(() => hepsi.filter(konumluMu), [hepsi]);
  const secili = kumeler.find((k) => k.kume_id === seciliId);
  return (
    <div className="harita-kap">
      <MapContainer center={[39.0, 35.0]} zoom={6} className="harita">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <SinirlaraSigdir kumeler={kumeler} anahtar={sekme} />
        <SeciliyeUc secili={secili} />
        {[...kumeler].reverse().map((k) => (
          <CircleMarker
            key={k.kume_id}
            center={[k.enlem, k.boylam]}
            radius={yaricap(k.bildirim_sayisi)}
            pathOptions={{
              color: k.kume_id === seciliId ? '#111' : '#fff',
              weight: k.kume_id === seciliId ? 3 : 1.5,
              fillColor: SEVIYE_RENK[k.oncelik_seviyesi],
              fillOpacity: 0.85,
            }}
            eventHandlers={{ click: () => onSec(k.kume_id) }}
          >
            <Tooltip direction="top" offset={[0, -6]}>
              <b>#{k.kume_id} · {k.oncelik_seviyesi} · {k.oncelik_skoru}</b>
              <br />
              {sinifAdi(k.sinif)} · {k.bildirim_sayisi} bildirim
            </Tooltip>
          </CircleMarker>
        ))}
      </MapContainer>
      <div className="lejant">
        {Object.entries({ P1: '≥ 75', P2: '50–74', P3: '< 50' }).map(([p, a]) => (
          <span key={p}><i style={{ background: SEVIYE_RENK[p] }} />{p} {a}</span>
        ))}
        <span className="lejant-not">Daire büyüklüğü = bildirim sayısı</span>
      </div>
    </div>
  );
}
