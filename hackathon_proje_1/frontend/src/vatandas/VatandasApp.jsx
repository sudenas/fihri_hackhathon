// Vatandaş uygulaması (/vatandas): yalnızca ihbar gönderir.
// Öncelik skoru, iç uyarılar vb. belediyeye özeldir, burada gösterilmez.
import { useEffect, useState } from 'react';
import { MapContainer, TileLayer, Marker, useMap, useMapEvents } from 'react-leaflet';
import L from 'leaflet';
import markerIcon from 'leaflet/dist/images/marker-icon.png';
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png';
import markerShadow from 'leaflet/dist/images/marker-shadow.png';
import { postIhbar, ihbarYanitla, telefonDuzelt, HARITA_MERKEZI } from '../api';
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

const tarihYaz = (iso) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' });
};

// durum "soru": aynı noktadaki aynı tür arıza yakın zamanda düzeltildi olarak işaretlenmiş (backend/app/main.py).
// Vatandaşın fotoğrafı eski olabilir (önce çekip sonra yüklemiş) ya da yer yeniden bozulmuş olabilir.
function DuzeltilmisSorusu({ sonuc, onCevap }) {
  const [bekliyor, setBekliyor] = useState(null);
  const [hata, setHata] = useState('');
  async function cevapla(deger) {
    setBekliyor(deger);
    setHata('');
    try {
      await onCevap(deger);
    } catch (e) {
      setHata(e.message);
      setBekliyor(null);
    }
  }
  return (
    <div className="v-sonuc">
      <div className="v-tik soru">?</div>
      <h2>Bir sorumuz var</h2>
      {sonuc.soru ? (
        <p className="v-soru">{sonuc.soru}</p>
      ) : (
        <p className="v-soru">
          Bu noktadaki arıza <b>{tarihYaz(sonuc.duzeltme_tarihi)}</b> tarihinde düzeltildi.
          Fotoğrafı bu tarihten <b>sonra</b> mı çektiniz?
        </p>
      )}
      <div className="v-secenekler">
        <button className="v-buton" disabled={bekliyor != null} onClick={() => cevapla('evet')}>
          {bekliyor === 'evet' ? 'Gönderiliyor…' : (sonuc.secenekler?.evet || `Evet, ${tarihYaz(sonuc.duzeltme_tarihi)} sonrası çektim`)}
          <small>Yer yeniden bozulmuş, ihbarım iletilsin</small>
        </button>
        <button className="v-ikincil" disabled={bekliyor != null} onClick={() => cevapla('hayir')}>
          {sonuc.secenekler?.hayir || 'Hayır, daha önce çekmiştim'}
          <small>Eski fotoğraf; arıza zaten giderilmiş</small>
        </button>
        <button className="v-ikincil" disabled={bekliyor != null} onClick={() => cevapla('emin_degilim')}>
          {sonuc.secenekler?.emin_degilim || 'Emin değilim'}
          <small>Ekipler yerinde kontrol etsin</small>
        </button>
      </div>
      {hata && <div className="v-hata">{hata}</div>}
    </div>
  );
}

// Backend yanıtı (backend/app/main.py > ihbar_olustur, ihbar onayı):
//   {ihbar_no, durum: "iletildi" | "inceleme" | "eski_goruntu", kategori?, birim?, mesaj}
function Sonuc({ sonuc, onYeni, telefonVar }) {
  const iletildi = sonuc.durum === 'iletildi';
  const kapandi = sonuc.durum === 'eski_goruntu';
  const reddedildi = sonuc.durum === 'reddedildi'; // ör. yapay zekâ ile üretilmiş görsel
  return (
    <div className="v-sonuc">
      <div className={`v-tik ${reddedildi ? 'red' : iletildi || kapandi ? '' : 'inceleme'}`}>
        {reddedildi ? '✕' : iletildi || kapandi ? '✓' : '…'}
      </div>
      <h2>{reddedildi ? 'İhbar kaydedilmedi' : kapandi ? 'Teşekkür ederiz' : 'İhbarınız alındı'}</h2>
      <p className="v-soluk">Takip no: <b>{sonuc.ihbar_no}</b></p>

      {iletildi && (
        <div className="v-bilgi">
          <div><span>Tespit edilen sorun</span><b>{sonuc.kategori || '—'}</b></div>
          <div><span>Yönlendirilen birim</span><b>{sonuc.birim || '—'}</b></div>
        </div>
      )}
      {sonuc.mesaj && <p className="v-not">{sonuc.mesaj}</p>}
      {telefonVar && !kapandi && !reddedildi && <p className="v-soluk">📱 Arıza giderildiğinde bıraktığınız numaraya SMS gönderilecek.</p>}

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
  const [telefon, setTelefon] = useState('');
  const [izin, setIzin] = useState(false);
  const [mazgal, setMazgal] = useState(false); // tıkalı mazgal: sınıf vatandaşın seçimi, fotoğraf kanıt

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
    let tel = null;
    if (telefon.trim()) {
      tel = telefonDuzelt(telefon);
      if (!tel) return setHata('Telefon numarası geçersiz. Örnek: 0532 123 45 67');
      if (!izin) return setHata('SMS ile bilgilendirme için onay kutusunu işaretleyin ya da numarayı boş bırakın.');
    }
    setHata('');
    setGonderiliyor(true);
    try {
      setSonuc(await postIhbar({ foto, aciklama: aciklama.trim(), enlem: konum[0], boylam: konum[1], telefon: tel,
        sorunTuru: mazgal ? 'tikali_mazgal' : 'otomatik' }));
    } catch (err) {
      setHata(`Gönderilemedi, lütfen tekrar deneyin. (${err.message})`);
    } finally {
      setGonderiliyor(false);
    }
  }

  function yeniIhbar() {
    setSonuc(null); setFoto(null); setOnizleme(null); setAciklama(''); setKonum(null);
    setTelefon(''); setIzin(false); setMazgal(false);
  }

  async function duzeltilmisCevap(cevap) {
    setSonuc(await ihbarYanitla(sonuc.ihbar_no, cevap));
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

      {sonuc?.durum === 'soru' ? (
        <DuzeltilmisSorusu sonuc={sonuc} onCevap={duzeltilmisCevap} />
      ) : sonuc ? (
        <Sonuc sonuc={sonuc} onYeni={yeniIhbar} telefonVar={Boolean(telefon.trim())} />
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
          <label className="v-onay v-mazgal">
            <input type="checkbox" checked={mazgal} onChange={(e) => setMazgal(e.target.checked)} />
            <span>🌧 <b>Tıkalı mazgal</b> bildiriyorum (yağmur suyu ızgarası). Fotoğraf kanıt olarak eklenir;
              ihbar Su ve Kanalizasyon İdaresi'ne gider.</span>
          </label>

          <label className="v-adim">3 · Konum</label>
          <button type="button" className="v-ikincil" onClick={konumumuKullan}>📍 Konumumu kullan</button>
          <MapContainer center={HARITA_MERKEZI} zoom={14} className="v-harita">
            <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="&copy; OpenStreetMap" />
            <KonumSecici konum={konum} setKonum={setKonum} />
          </MapContainer>
          <div className="v-soluk">
            {konum ? `Seçilen konum: ${konum[0].toFixed(5)}, ${konum[1].toFixed(5)}` : 'veya haritaya dokunarak seçin'}
          </div>

          <label className="v-adim" htmlFor="telefon">4 · Bilgilendirme <span className="v-istege">(isteğe bağlı)</span></label>
          <input
            id="telefon" type="tel" inputMode="tel" autoComplete="tel" className="v-girdi"
            placeholder="Cep telefonu, ör. 0532 123 45 67" value={telefon}
            onChange={(e) => setTelefon(e.target.value)}
          />
          {telefon.trim() && (
            <label className="v-onay">
              <input type="checkbox" checked={izin} onChange={(e) => setIzin(e.target.checked)} />
              <span>
                Arıza giderildiğinde bu numaraya SMS gönderilmesini kabul ediyorum. Numaram yalnızca bu bilgilendirme
                için kullanılır, belediye çalışanlarına gösterilmez ve SMS gönderildikten sonra silinir.
              </span>
            </label>
          )}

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
