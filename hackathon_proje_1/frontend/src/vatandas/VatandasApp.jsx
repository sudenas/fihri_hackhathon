// Vatandaş uygulaması (/vatandas): yalnızca ihbar gönderir.
// Öncelik skoru, iç uyarılar vb. belediyeye özeldir, burada gösterilmez.
import { useEffect, useState } from 'react';
import { MapContainer, TileLayer, Marker, useMap, useMapEvents } from 'react-leaflet';
import L from 'leaflet';
import markerIcon from 'leaflet/dist/images/marker-icon.png';
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png';
import markerShadow from 'leaflet/dist/images/marker-shadow.png';
import { postIhbar, HARITA_MERKEZI } from '../api';
import { KURUM } from '../kurum';
import KurumLogosu from '../components/KurumLogosu';
import './vatandas.css';

const pin = L.icon({
  iconUrl: markerIcon, iconRetinaUrl: markerIcon2x, shadowUrl: markerShadow,
  iconSize: [25, 41], iconAnchor: [12, 41],
});

function KonumSecici({ konum, setKonum }) {
  const map = useMap();
  useMapEvents({ click: (e) => setKonum([e.latlng.lat, e.latlng.lng]) });
  useEffect(() => { if (konum) map.setView(konum, Math.max(map.getZoom(), 16)); }, [konum, map]);
  return konum ? <Marker position={konum} icon={pin} /> : null;
}

// Backend yanıtı (backend/app/main.py > ihbar_olustur):
//   {ihbar_no, durum: "iletildi", kategori, birim, mesaj}  ya da  {ihbar_no, durum: "inceleme", mesaj}
function Sonuc({ sonuc, onYeni }) {
  const iletildi = sonuc.durum === 'iletildi';
  return (
    <div className="v-sonuc">
      <div className={`v-tik ${iletildi ? '' : 'inceleme'}`}>{iletildi ? '✓' : '…'}</div>
      <h2>İhbarınız alındı</h2>
      <p className="v-soluk">Takip no: <b>{sonuc.ihbar_no}</b></p>

      {iletildi && (
        <div className="v-bilgi">
          <div><span>Tespit edilen sorun</span><b>{sonuc.kategori || '—'}</b></div>
          <div><span>Yönlendirilen birim</span><b>{sonuc.birim || '—'}</b></div>
        </div>
      )}
      {sonuc.mesaj && <p className="v-not">{sonuc.mesaj}</p>}

      <button className="v-buton" onClick={onYeni}>Yeni ihbar gönder</button>
    </div>
  );
}

export default function VatandasApp() {
  const [foto, setFoto] = useState(null);
  const [onizleme, setOnizleme] = useState(null);
  const [aciklama, setAciklama] = useState('');
  const [konum, setKonum] = useState(null);
  const [gonderiliyor, setGonderiliyor] = useState(false);
  const [hata, setHata] = useState('');
  const [sonuc, setSonuc] = useState(null);

  useEffect(() => () => onizleme && URL.revokeObjectURL(onizleme), [onizleme]);

  function fotoSec(e) {
    const f = e.target.files?.[0];
    setFoto(f || null);
    setOnizleme(f ? URL.createObjectURL(f) : null);
  }

  function konumumuKullan() {
    if (!navigator.geolocation) { setHata('Tarayıcı konum desteklemiyor; haritadan seçin.'); return; }
    navigator.geolocation.getCurrentPosition(
      (p) => { setKonum([p.coords.latitude, p.coords.longitude]); setHata(''); },
      () => setHata('Konum alınamadı; haritaya dokunarak seçin.'),
      { enableHighAccuracy: true, timeout: 8000 },
    );
  }

  async function gonder(e) {
    e.preventDefault();
    if (!foto) return setHata('Lütfen bir fotoğraf ekleyin.');
    if (!aciklama.trim()) return setHata('Lütfen kısa bir açıklama yazın.');
    if (!konum) return setHata('Lütfen konumu seçin.');
    setHata('');
    setGonderiliyor(true);
    try {
      setSonuc(await postIhbar({ foto, aciklama: aciklama.trim(), enlem: konum[0], boylam: konum[1] }));
    } catch (err) {
      setHata(`Gönderilemedi, lütfen tekrar deneyin. (${err.message})`);
    } finally {
      setGonderiliyor(false);
    }
  }

  function yeniIhbar() {
    setSonuc(null); setFoto(null); setOnizleme(null); setAciklama(''); setKonum(null);
  }

  return (
    <div className="v-sayfa">
      <header className="v-ust">
        <KurumLogosu boyut={44} acik />
        <div>
          <span className="v-kurum">{KURUM.ad}</span>
          <b>Arıza Bildir</b>
          <span>Yol, su, elektrik ve kaldırım arızalarını iletin</span>
        </div>
      </header>

      {sonuc ? (
        <Sonuc sonuc={sonuc} onYeni={yeniIhbar} />
      ) : (
        <form onSubmit={gonder} className="v-form">
          <label className="v-adim">1 · Fotoğraf</label>
          <label className="v-foto">
            {onizleme ? <img src={onizleme} alt="Önizleme" /> : <span>📷 Fotoğraf çek veya seç</span>}
            <input type="file" accept="image/*" capture="environment" onChange={fotoSec} hidden />
          </label>

          <label className="v-adim" htmlFor="aciklama">2 · Ne gördünüz?</label>
          <textarea
            id="aciklama"
            placeholder="Örn. Okul önünde derin çukur var, bir araç içine battı."
            value={aciklama}
            onChange={(e) => setAciklama(e.target.value)}
            rows={3}
          />

          <label className="v-adim">3 · Konum</label>
          <button type="button" className="v-ikincil" onClick={konumumuKullan}>📍 Konumumu kullan</button>
          <MapContainer center={HARITA_MERKEZI} zoom={14} className="v-harita">
            <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="&copy; OpenStreetMap" />
            <KonumSecici konum={konum} setKonum={setKonum} />
          </MapContainer>
          <div className="v-soluk">
            {konum ? `Seçilen konum: ${konum[0].toFixed(5)}, ${konum[1].toFixed(5)}` : 'veya haritaya dokunarak seçin'}
          </div>

          {hata && <div className="v-hata">{hata}</div>}
          <button type="submit" className="v-buton" disabled={gonderiliyor}>
            {gonderiliyor ? 'Fotoğraf inceleniyor…' : 'İhbarı gönder'}
          </button>
        </form>
      )}
      <footer className="v-alt">{KURUM.prototipNotu}</footer>
    </div>
  );
}
