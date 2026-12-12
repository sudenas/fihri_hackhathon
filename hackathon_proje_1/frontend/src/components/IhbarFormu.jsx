import { useEffect, useState } from 'react';
import { MapContainer, TileLayer, Marker, useMapEvents } from 'react-leaflet';
import L from 'leaflet';
import markerIcon from 'leaflet/dist/images/marker-icon.png';
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png';
import markerShadow from 'leaflet/dist/images/marker-shadow.png';
import { postIhbar, ihbarSonucuKume } from '../api';
import IsEmriKarti from './IsEmriKarti';

const pin = L.icon({
  iconUrl: markerIcon, iconRetinaUrl: markerIcon2x, shadowUrl: markerShadow,
  iconSize: [25, 41], iconAnchor: [12, 41],
});

function KonumSecici({ konum, setKonum }) {
  useMapEvents({ click: (e) => setKonum([e.latlng.lat, e.latlng.lng]) });
  return konum ? <Marker position={konum} icon={pin} /> : null;
}

export default function IhbarFormu({ merkez, onKapat, onSonuc }) {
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
    navigator.geolocation?.getCurrentPosition(
      (p) => setKonum([p.coords.latitude, p.coords.longitude]),
      () => setHata('Konum alınamadı; haritadan seçin.'),
    );
  }

  async function gonder(e) {
    e.preventDefault();
    if (!foto || !konum || !aciklama.trim()) {
      setHata('Fotoğraf, açıklama ve konum gerekli.');
      return;
    }
    setHata('');
    setGonderiliyor(true);
    try {
      const yanit = await postIhbar({ foto, aciklama: aciklama.trim(), enlem: konum[0], boylam: konum[1] });
      const kume = ihbarSonucuKume(yanit);
      setSonuc(kume);
      onSonuc(kume);
    } catch (err) {
      setHata(`Gönderilemedi: ${err.message}`);
    } finally {
      setGonderiliyor(false);
    }
  }

  return (
    <div className="modal-arka" onClick={onKapat}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-ust">
          <h2>{sonuc ? 'İhbar sonucu' : 'Yeni ihbar'}</h2>
          <button className="kapat" onClick={onKapat} aria-label="Kapat">×</button>
        </div>

        {sonuc ? (
          <>
            <IsEmriKarti kume={sonuc} baslik={sonuc.yeni_mi === false ? 'Mevcut küme' : 'Yeni küme'} />
            <div className="form-butonlar">
              <button type="button" onClick={() => { setSonuc(null); setFoto(null); setOnizleme(null); setAciklama(''); }}>
                Yeni ihbar
              </button>
              <button type="button" className="birincil" onClick={onKapat}>Panele dön</button>
            </div>
          </>
        ) : (
          <form onSubmit={gonder} className="ihbar-form">
            <label className="foto-sec">
              {onizleme ? <img src={onizleme} alt="Önizleme" /> : <span>📷 Fotoğraf seç</span>}
              <input type="file" accept="image/*" capture="environment" onChange={fotoSec} hidden />
            </label>
            <textarea
              placeholder="Ne gördünüz? (ör. Okul önünde derin çukur, araç battı)"
              value={aciklama}
              onChange={(e) => setAciklama(e.target.value)}
              rows={3}
            />
            <div className="konum-satir">
              <span>{konum ? `📍 ${konum[0].toFixed(5)}, ${konum[1].toFixed(5)}` : 'Haritaya tıklayarak konum seçin'}</span>
              <button type="button" onClick={konumumuKullan}>Konumumu kullan</button>
            </div>
            <MapContainer center={merkez} zoom={15} className="mini-harita">
              <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="&copy; OpenStreetMap" />
              <KonumSecici konum={konum} setKonum={setKonum} />
            </MapContainer>
            {hata && <div className="uyari kirmizi">{hata}</div>}
            <div className="form-butonlar">
              <button type="button" onClick={onKapat}>Vazgeç</button>
              <button type="submit" className="birincil" disabled={gonderiliyor}>
                {gonderiliyor ? 'Analiz ediliyor…' : 'Gönder'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
