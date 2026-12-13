// Vatandaş uygulaması (/vatandas): yalnızca ihbar gönderir.
// Öncelik skoru, iç uyarılar vb. belediyeye özeldir, burada gösterilmez.
import { useEffect, useState } from 'react';
import { MapContainer, TileLayer, Marker, useMap, useMapEvents } from 'react-leaflet';
import L from 'leaflet';
import markerIcon from 'leaflet/dist/images/marker-icon.png';
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png';
import markerShadow from 'leaflet/dist/images/marker-shadow.png';
import { postIhbar, ihbarYanitla, telefonDuzelt, epostaDuzelt, HARITA_MERKEZI, vatandasOturumu, vatandasCikis, vatandasBilgi } from '../api';
import { GirisKayit, Ihbarlarim } from './Hesap';
import Karne from './Karne';
import { KURUM } from '../kurum';
import KurumLogosu from '../components/KurumLogosu';
import './vatandas.css';
import Ikon from '../components/Ikon';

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

// Vatandaş açıklama yazmaz, hazır ifadeleri seçer: aciliyet puanı (nlp/aciliyet.py, nlp/kurallar.py) herkes için
// aynı ifadelerden hesaplanır, "yaralı var" demeyi unutan da işaretleyebilir. Her ifade kurallar.py'deki
// TEHLIKE / BAGLAM listesinde karşılığı olan sözcüklerle yazıldı; değiştirirken oradaki anahtarları koruyun.
// MAZGAL seçilirse ihbar tıkalı mazgal olarak (sorun_turu=tikali_mazgal) Su ve Kanalizasyon İdaresi'ne gider.
const MAZGAL = 'Mazgal tıkalı, su birikiyor';
const IFADE_GRUPLARI = [
  { ad: 'Ne gördünüz?', ifadeler: ['Çukur var', 'Derin çukur', 'Yol çöktü', 'Su kaçağı var', 'Boru patladı, su fışkırıyor',
    'Su bastı', MAZGAL, 'Rögar kapağı yok', 'Lamba yanmıyor', 'Kablo kopmuş, yerde', 'Direk devrildi',
    'Kıvılcım çıkıyor', 'Kaldırım kırık', 'Tabela yıkıldı'] },
  { ad: 'Tehlike var mı?', tehlike: true, ifadeler: ['Yaralı var', 'Araç battı', 'Elektrik çarptı', 'Gaz kokusu var',
    'Yangın var', 'Duman çıkıyor'] },
  { ad: 'Neresi?', ifadeler: ['Okul önünde', 'Hastane yakınında', 'Çocuklar geçiyor', 'Yaşlı ve engelliler geçiyor',
    'Ana yol / kavşakta', 'Geceleri karanlık'] },
];

// Backend yanıtı (backend/app/main.py > ihbar_olustur, ihbar onayı):
//   {ihbar_no, durum: "iletildi" | "inceleme" | "eski_goruntu", kategori?, birim?, mesaj}
function Sonuc({ sonuc, onYeni, kanal, onTakip }) {
  const iletildi = sonuc.durum === 'iletildi';
  const kapandi = sonuc.durum === 'eski_goruntu';
  const reddedildi = sonuc.durum === 'reddedildi'; // ör. yapay zekâ ile üretilmiş görsel
  return (
    <div className="v-sonuc">
      <div className={`v-tik ${reddedildi ? 'red' : iletildi || kapandi ? '' : 'inceleme'}`}>
        {reddedildi ? <Ikon ad="kapat" /> : iletildi || kapandi ? <Ikon ad="onay" /> : <Ikon ad="saat" />}
      </div>
      <h2>{reddedildi ? 'İhbar kaydedilmedi' : kapandi ? 'Teşekkür ederiz' : 'İhbarınız alındı'}</h2>
      <p className="v-soluk">Takip no: <b>{sonuc.ihbar_no}</b></p>

      {iletildi && sonuc.adimlar?.length > 0 ? (
        <ol className="v-adimlar">
          {sonuc.adimlar.map((a, n) => (
            <li key={a.ad} style={{ '--i': n }}>
              <span className="v-adim-tik"><Ikon ad="onay" /></span>
              <div><b>{a.ad}</b><span>{a.detay}</span></div>
            </li>
          ))}
        </ol>
      ) : iletildi && (
        <div className="v-bilgi">
          <div><span>Tespit edilen sorun</span><b>{sonuc.kategori || '—'}</b></div>
          <div><span>Yönlendirilen birim</span><b>{sonuc.birim || '—'}</b></div>
        </div>
      )}
      {sonuc.mesaj && <p className={`v-not ${reddedildi ? 'olumsuz' : iletildi || kapandi ? '' : 'uyari'}`}>{sonuc.mesaj}</p>}
      {kanal && !kapandi && !reddedildi && (
        <p className="v-soluk">Arıza giderildiğinde {kanal === 'sms' ? 'bıraktığınız numaraya SMS' : 'e-posta adresinize bilgi'} gönderilecek.</p>
      )}

      {onTakip && !reddedildi && <button className="v-buton" onClick={onTakip}>İhbarlarımda takip et</button>}
      <button className={onTakip && !reddedildi ? 'v-ikincil v-tam' : 'v-buton'} onClick={onYeni}>Yeni ihbar gönder</button>
    </div>
  );
}

// "Bugün bir daha gösterme": aynı cihazda o günün tarihi saklanır, ertesi gün pencere yine açılır.
const GIZLE_KAYDI = 'kentgozu_basarilar_gizli';
const bugunKey = () => new Date().toLocaleDateString('sv-SE'); // YYYY-AA-GG, yerel saat
function bugunGizli() {
  try { return localStorage.getItem(GIZLE_KAYDI) === bugunKey(); } catch { return false; }
}
function bugunGizle(gizle) {
  try { if (gizle) localStorage.setItem(GIZLE_KAYDI, bugunKey()); else localStorage.removeItem(GIZLE_KAYDI); } catch { /* özel pencere */ }
}

function BasariPenceresi({ onKapat }) {
  const [gizle, setGizle] = useState(false);
  const kapat = () => { bugunGizle(gizle); onKapat(); };
  useEffect(() => {
    const esc = (e) => e.key === 'Escape' && kapat();
    window.addEventListener('keydown', esc);
    return () => window.removeEventListener('keydown', esc);
  });
  return (
    <div className="p-arka" onClick={(e) => e.target === e.currentTarget && kapat()}>
      <div className="p-pencere" role="dialog" aria-modal="true" aria-labelledby="p-baslik">
        <div className="p-ust">
          <div><span>{KURUM.ad}</span><b id="p-baslik">Belediyemiz ne yaptı?</b></div>
          <button className="p-kapat" onClick={kapat} aria-label="Kapat"><Ikon ad="kapat" /></button>
        </div>
        <div className="p-icerik"><Karne onBildir={kapat} /></div>
        <label className="p-alt">
          <input type="checkbox" checked={gizle} onChange={(e) => setGizle(e.target.checked)} />
          Bugün bir daha gösterme
        </label>
      </div>
    </div>
  );
}

export default function VatandasApp() {
  const [foto, setFoto] = useState(null);
  const [onizleme, setOnizleme] = useState(null);
  const [secili, setSecili] = useState([]); // seçilen hazır ifadeler, seçiliş sırasıyla
  const [konum, setKonum] = useState(null);
  const [gonderiliyor, setGonderiliyor] = useState(false);
  const [hata, setHata] = useState('');
  const [sonuc, setSonuc] = useState(null);
  const [basariAcik, setBasariAcik] = useState(() => !bugunGizli()); // açılışta belediye başarıları penceresi
  const [kanal, setKanal] = useState('');     // '' | 'sms' | 'eposta'
  const [iletisim, setIletisim] = useState('');
  const [izin, setIzin] = useState(false);
  const [sekme, setSekme] = useState('bildir'); // bildir | ihbarlarim | hesap
  const [hesap, setHesap] = useState(() => vatandasOturumu());
  const [hesapIletisim, setHesapIletisim] = useState(''); // hesabın telefonu / e-postası (bildirim kutusunu doldurur)
  const aciklama = secili.join('. ');
  const mazgal = secili.includes(MAZGAL); // tıkalı mazgal: sınıf vatandaşın seçimi, fotoğraf kanıt
  const ifadeSec = (i) => setSecili((s) => (s.includes(i) ? s.filter((x) => x !== i) : [...s, i]));

  useEffect(() => () => onizleme && URL.revokeObjectURL(onizleme), [onizleme]);
  useEffect(() => {
    if (!hesap) return;
    vatandasBilgi().then((b) => setHesapIletisim(b.iletisim || '')).catch(() => { vatandasCikis(); setHesap(null); });
  }, [hesap]);

  function kanalSec(d) {
    setKanal(d); setIzin(false);
    setIletisim(hesap && hesap.kanal === d ? hesapIletisim : '');
  }
  function cikis() { vatandasCikis(); setHesap(null); setHesapIletisim(''); setSekme('bildir'); }
  const BASLIK = { bildir: ['Arıza Bildir', 'Yol, su, elektrik ve kaldırım arızalarını iletin'],
    ihbarlarim: ['İhbarlarım', 'Gönderdiğiniz ihbarların durumu'], hesap: ['Hesabım', hesap ? hesap.ad : 'Giriş yapın ya da hesap oluşturun'] };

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
    if (!secili.length) return setHata('Lütfen gördüğünüzü aşağıdaki ifadelerden seçin.');
    if (!konum) return setHata('Lütfen konumu seçin.');
    let tel = null, ep = null;
    if (kanal) {
      if (!iletisim.trim()) return setHata(kanal === 'sms' ? 'Telefon numaranızı yazın ya da "Bildirim istemiyorum"u seçin.'
        : 'E-posta adresinizi yazın ya da "Bildirim istemiyorum"u seçin.');
      if (kanal === 'sms') {
        tel = telefonDuzelt(iletisim);
        if (!tel) return setHata('Telefon numarası geçersiz. Örnek: 0532 123 45 67');
      } else {
        ep = epostaDuzelt(iletisim);
        if (!ep) return setHata('E-posta adresi geçersiz. Örnek: ad.soyad@ornek.com');
      }
      if (!izin) return setHata('Bilgilendirme için KVKK onay kutusunu işaretleyin.');
    }
    setHata('');
    setGonderiliyor(true);
    try {
      setSonuc(await postIhbar({ foto, aciklama: aciklama.trim(), enlem: konum[0], boylam: konum[1], telefon: tel, eposta: ep,
        sorunTuru: mazgal ? 'tikali_mazgal' : 'otomatik' }));
    } catch (err) {
      if (err.status === 422) { // ör. fotoğrafta arıza yok: backend nedenini Türkçe yazar, başka fotoğraf seçilir
        setHata(err.message);
        if (/fotoğraf/i.test(err.message)) { setFoto(null); setOnizleme(null); }
      } else {
        setHata(`Gönderilemedi, lütfen tekrar deneyin. (${err.message})`);
      }
    } finally {
      setGonderiliyor(false);
    }
  }

  function yeniIhbar() {
    setSonuc(null); setFoto(null); setOnizleme(null); setSecili([]); setKonum(null);
    setKanal(''); setIletisim(''); setIzin(false);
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
          <b>{BASLIK[sekme][0]}</b>
          <span>{BASLIK[sekme][1]}</span>
        </div>
      </header>
      {basariAcik && <BasariPenceresi onKapat={() => setBasariAcik(false)} />}

      {sekme === 'hesap' ? (
        hesap ? (
          <div className="h-sayfa">
            <div className="h-profil">
              <span className="h-avatar"><Ikon ad="kisi" boyut={26} /></span>
              <div><b>{hesap.ad}</b><span className="v-soluk">{hesap.kimlik}</span></div>
            </div>
            <button className="v-buton" onClick={() => setSekme('ihbarlarim')}>İhbarlarım</button>
            <button className="v-ikincil v-tam" onClick={cikis}><Ikon ad="cikis" /> Çıkış yap</button>
          </div>
        ) : <GirisKayit onGiris={(o) => { setHesap(o); setSekme('ihbarlarim'); }} />
      ) : sekme === 'ihbarlarim' ? (
        hesap ? <Ihbarlarim onBildir={() => setSekme('bildir')} />
          : (
            <div className="h-sayfa">
              <p className="v-not">İhbarlarınızın durumunu görmek için giriş yapın. Hesap açmadan da ihbar gönderebilirsiniz.</p>
              <GirisKayit onGiris={(o) => setHesap(o)} />
            </div>
          )
      ) : sonuc?.durum === 'soru' ? (
        <DuzeltilmisSorusu sonuc={sonuc} onCevap={duzeltilmisCevap} />
      ) : sonuc ? (
        <Sonuc sonuc={sonuc} onYeni={yeniIhbar} kanal={iletisim.trim() ? kanal : ''} onTakip={hesap ? () => { yeniIhbar(); setSekme('ihbarlarim'); } : null} />
      ) : (
        <form onSubmit={gonder} className="v-form">
          <label className="v-adim">1 · Fotoğraf</label>
          <label className="v-foto">
            {onizleme ? <img src={onizleme} alt="Önizleme" /> : <span><Ikon ad="kamera" /> Fotoğraf çek veya seç</span>}
            <input type="file" accept="image/*" capture="environment" onChange={fotoSec} hidden />
          </label>

          <label className="v-adim">2 · Ne gördünüz? <span className="v-istege">(birden fazla seçebilirsiniz)</span></label>
          {IFADE_GRUPLARI.map((g) => (
            <div key={g.ad} className="v-ifade-grup">
              <span className="v-ifade-baslik">{g.ad}</span>
              <div className="v-ifadeler">
                {g.ifadeler.map((i) => (
                  <button type="button" key={i} aria-pressed={secili.includes(i)} onClick={() => ifadeSec(i)}
                    className={`${secili.includes(i) ? 'secili' : ''} ${g.tehlike ? 'tehlike' : ''}`}>
                    {i}
                  </button>
                ))}
              </div>
            </div>
          ))}
          <div className={`v-aciklama ${aciklama ? '' : 'bos'}`} aria-live="polite">
            {aciklama || 'Seçtikleriniz burada görünecek.'}
          </div>

          <label className="v-adim">3 · Konum</label>
          <button type="button" className="v-ikincil" onClick={konumumuKullan}><Ikon ad="konum" /> Konumumu kullan</button>
          <MapContainer center={HARITA_MERKEZI} zoom={14} className="v-harita">
            <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="&copy; OpenStreetMap" />
            <KonumSecici konum={konum} setKonum={setKonum} />
          </MapContainer>
          <div className="v-soluk">
            {konum ? `Seçilen konum: ${konum[0].toFixed(5)}, ${konum[1].toFixed(5)}` : 'veya haritaya dokunarak seçin'}
          </div>

          <label className="v-adim">4 · Arıza giderilince haber verelim mi? <span className="v-istege">(isteğe bağlı)</span></label>
          <div className="v-kanallar" role="radiogroup">
            {[['', 'Bildirim istemiyorum'], ['sms', 'SMS'], ['eposta', 'E-posta']].map(([d, ad]) => (
              <button type="button" key={d} role="radio" aria-checked={kanal === d}
                className={kanal === d ? 'secili' : ''}
                onClick={() => kanalSec(d)}>{ad}</button>
            ))}
          </div>
          {kanal && (
            <>
              <input
                id="iletisim" className="v-girdi" value={iletisim} onChange={(e) => setIletisim(e.target.value)}
                {...(kanal === 'sms'
                  ? { type: 'tel', inputMode: 'tel', autoComplete: 'tel', placeholder: 'Cep telefonu, ör. 0532 123 45 67' }
                  : { type: 'email', inputMode: 'email', autoComplete: 'email', placeholder: 'E-posta, ör. ad.soyad@ornek.com' })}
              />
              <label className="v-onay">
                <input type="checkbox" checked={izin} onChange={(e) => setIzin(e.target.checked)} />
                <span>
                  <b>KVKK aydınlatma ve açık rıza:</b> Arıza giderildiğinde {kanal === 'sms' ? 'bu numaraya SMS' : 'bu adrese e-posta'} gönderilmesini
                  kabul ediyorum. Bilgim yalnızca bu bildirim için kullanılır, belediye çalışanlarına gösterilmez,
                  bildirim gönderilince ya da en geç 30 gün sonra silinir.
                </span>
              </label>
            </>
          )}

          {hata && <div className="v-hata">{hata}</div>}
          <button type="submit" className="v-buton" disabled={gonderiliyor}>
            {gonderiliyor ? 'Fotoğraf inceleniyor…' : 'İhbarı gönder'}
          </button>
        </form>
      )}
      <footer className="v-alt">{KURUM.prototipNotu}</footer>
      <nav className="v-altmenu" aria-label="Ana menü">
        {[['bildir', 'kamera', 'Bildir'], ['ihbarlarim', 'liste', 'İhbarlarım'], ['basari', 'grafik', 'Başarılar'], ['hesap', 'kisi', 'Hesap']]
          .map(([d, ikon, ad]) => (
            <button key={d} className={sekme === d ? 'secili' : ''} aria-current={sekme === d ? 'page' : undefined}
              onClick={() => (d === 'basari' ? setBasariAcik(true) : setSekme(d))}>
              <Ikon ad={ikon} boyut={22} /><span>{ad}</span>
            </button>
          ))}
      </nav>
    </div>
  );
}
