import { useEffect, useMemo } from 'react';
import { MapContainer, TileLayer, CircleMarker, Tooltip, Polygon, Marker, LayersControl, LayerGroup, useMap } from 'react-leaflet';
import L from 'leaflet';
import { SEVIYE, SEVIYE_RENK, seviyeAdi, sinifAdi } from '../sabitler';
import { konumluMu } from '../api';
import { KURUM } from '../kurum';
import Ikon, { ikonSvg } from './Ikon';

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

const DAMLA = L.divIcon({ className: 'damla-simge', html: ikonSvg('damla', 15), iconSize: [24, 24], iconAnchor: [12, 26] });
const KRITIK_SIMGE = { hastane: 'hastane', okul: 'okul', itfaiye: 'alev' };
const KRITIK_AD = { hastane: 'Hastane', okul: 'Okul', itfaiye: 'İtfaiye' };
const simgeOnbellek = {};
const kritikSimge = (tur) => (simgeOnbellek[tur] ??= L.divIcon({
  className: 'kritik-simge', html: ikonSvg(KRITIK_SIMGE[tur] || 'konum', 13), iconSize: [22, 22], iconAnchor: [11, 11],
}));

// GeoJSON Polygon [[ [boylam, enlem], ... ]] -> Leaflet [[enlem, boylam], ...]
const halkalar = (g) => (g?.type === 'Polygon' ? g.coordinates : g?.type === 'MultiPolygon' ? g.coordinates.flat() : [])
  .map((h) => h.map(([b, e]) => [e, b]));

export default function OncelikHaritasi({
  kumeler: hepsi, seciliId, onSec, sekme, bolgeler, kritikNoktalar, inceleme, seciliIhbarId, onIhbarSec, selNoktalari = [], children,
}) {
  const kumeler = useMemo(() => hepsi.filter(konumluMu), [hepsi]);
  const incelemeModu = Array.isArray(inceleme);
  const incelemeNoktalari = useMemo(() => (inceleme || []).filter(konumluMu), [inceleme]);
  const secili = incelemeModu
    ? incelemeNoktalari.find((i) => i.ihbar_id === seciliIhbarId)
    : kumeler.find((k) => k.kume_id === seciliId);
  const sigdirilacak = incelemeModu && incelemeNoktalari.length ? incelemeNoktalari : kumeler;
  const noktalar = useMemo(
    () => (kritikNoktalar?.features || []).filter((f) => f.geometry?.type === 'Point' && f.properties?.tur !== 'ana_yol'),
    [kritikNoktalar],
  );
  const bolgeListesi = bolgeler?.features || [];

  return (
    <div className="harita-kap">
      <MapContainer center={[39.0, 35.0]} zoom={6} className="harita">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <SinirlaraSigdir kumeler={sigdirilacak} anahtar={sekme} />
        <SeciliyeUc secili={secili} />

        <LayersControl position="topright">
          {/* Leaflet katman adını sonradan güncellemez; bu yüzden adda sayı yok. */}
          <LayersControl.Overlay checked name="Yoğun arıza bölgeleri">
            <LayerGroup>
              {bolgeListesi.map((f, i) => {
                const p = f.properties || {};
                return (
                  <Polygon
                    key={p.bolge_id ?? i}
                    positions={halkalar(f.geometry)}
                    pathOptions={{ color: '#6a1b9a', weight: 2, dashArray: '6 6', fillColor: '#8e24aa', fillOpacity: 0.08 }}
                    interactive
                  >
                    <Tooltip sticky>
                      <b>Yoğun arıza bölgesi</b><br />
                      {p.ariza_sayisi} arıza · {p.bildirim_sayisi} bildirim
                      {p.p1_sayisi ? ` · ${p.p1_sayisi} acil müdahale` : ''}
                      {p.en_yuksek_oncelik_skoru != null && <><br />En yüksek skor: {p.en_yuksek_oncelik_skoru}</>}
                    </Tooltip>
                  </Polygon>
                );
              })}
            </LayerGroup>
          </LayersControl.Overlay>
          <LayersControl.Overlay checked name="Sağanaktan önce açılacak mazgallar">
            <LayerGroup>
              {selNoktalari.filter((n) => Number.isFinite(n.enlem)).map((n) => (
                <Marker key={`sel-${n.kume_id}`} position={[n.enlem, n.boylam]} icon={DAMLA} zIndexOffset={500}
                  eventHandlers={{ click: () => onSec(n.kume_id) }}>
                  <Tooltip direction="top" offset={[0, -10]}><b><Ikon ad="damla" /> Sağanaktan önce</b><br />#{n.kume_id} · {n.neden}</Tooltip>
                </Marker>
              ))}
            </LayerGroup>
          </LayersControl.Overlay>
          <LayersControl.Overlay checked name="Hastane / okul / itfaiye">
            <LayerGroup>
              {noktalar.map((f, i) => {
                const [b, e] = f.geometry.coordinates;
                const { tur, ad } = f.properties;
                return (
                  <Marker key={i} position={[e, b]} icon={kritikSimge(tur)} keyboard={false}>
                    <Tooltip direction="top" offset={[0, -8]}>{ad || KRITIK_AD[tur] || tur}</Tooltip>
                  </Marker>
                );
              })}
            </LayerGroup>
          </LayersControl.Overlay>
        </LayersControl>

        {[...kumeler].reverse().map((k) => (
          <CircleMarker
            key={`${incelemeModu ? 'soluk' : 'k'}-${k.kume_id}`}
            center={[k.enlem, k.boylam]}
            radius={yaricap(k.bildirim_sayisi)}
            interactive={!incelemeModu}
            pathOptions={incelemeModu ? {
              color: '#fff', weight: 1, fillColor: SEVIYE_RENK[k.oncelik_seviyesi], fillOpacity: 0.18, opacity: 0.4,
            } : {
              color: k.kume_id === seciliId ? '#111' : k.kok_neden_uyarilari?.length ? KURUM.renk.anaAcik : '#fff',
              weight: k.kume_id === seciliId ? 3 : k.kok_neden_uyarilari?.length ? 3 : 1.5,
              fillColor: k.durum === 'kapali' ? '#2e7d55' : SEVIYE_RENK[k.oncelik_seviyesi],
              fillOpacity: 0.85,
            }}
            eventHandlers={incelemeModu ? {} : { click: () => onSec(k.kume_id) }}
          >
            <Tooltip direction="top" offset={[0, -6]}>
              <b>#{k.kume_id} · {seviyeAdi(k.oncelik_seviyesi)} · {k.oncelik_skoru}/100</b>
              <br />
              {sinifAdi(k.sinif)} · {k.bildirim_sayisi} bildirim
              {k.kok_neden_uyarilari?.length > 0 && <><br /><Ikon ad="anahtar" /> kök neden uyarısı</>}
            </Tooltip>
          </CircleMarker>
        ))}

        {incelemeNoktalari.map((i) => {
          const p = i.aciliyet?.aciliyet_puani ?? 0;
          const sec = i.ihbar_id === seciliIhbarId;
          return (
            <CircleMarker
              key={`i-${i.ihbar_id}`}
              center={[i.enlem, i.boylam]}
              radius={9}
              pathOptions={{
                color: sec ? '#111' : p >= 11 ? '#d32f2f' : '#455a64', weight: sec ? 3 : 2, dashArray: sec ? null : '3 3',
                fillColor: '#90a4ae', fillOpacity: 0.9,
              }}
              eventHandlers={{ click: () => onIhbarSec?.(i.ihbar_id) }}
            >
              <Tooltip direction="top" offset={[0, -6]}>
                <b>İnceleme bekliyor · aciliyet {p}/15</b><br />
                “{(i.aciklama || '').slice(0, 60)}”
              </Tooltip>
            </CircleMarker>
          );
        })}
      </MapContainer>
      {children}
      <div className="lejant">
        {Object.entries(SEVIYE).map(([p, s]) => (
          <span key={p} title={`${s.aciklama} (puan ${s.aralik})`}><i style={{ background: SEVIYE_RENK[p] }} />{s.ad}</span>
        ))}
        <span><i className="halka" />kök neden</span>
        {incelemeModu ? <span><i className="inceleme-nokta" />inceleme bekleyen</span> : <span><i className="bolge" />yoğun bölge</span>}
        <span className="lejant-not">Daire büyüklüğü = bildirim sayısı</span>
      </div>
    </div>
  );
}
