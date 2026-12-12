import { useEffect, useState } from 'react';
import { fotoGetir } from '../api';
import { SEVIYE_RENK, seviyeAdi, sinifAdi } from '../sabitler';
import SahteRozetleri from './SahteRozetleri';
import { smsBekliyor } from '../api';
import Ikon from './Ikon';

// Fotoğraf + tespit kutuları. bbox piksel cinsinden [x1,y1,x2,y2]; görüntünün gerçek boyutuna göre yüzdeye çevrilir.
// Fotoğraf /panel/foto üzerinden başlıkla çekilir (fotoGetir -> blob URL).
function FotoKutulu({ url, tespitler }) {
  const [boyut, setBoyut] = useState(null);
  const [bozuk, setBozuk] = useState(false);
  const [adres, setAdres] = useState(null);

  useEffect(() => {
    let iptal = false;
    fotoGetir(url).then((a) => !iptal && setAdres(a)).catch(() => !iptal && setBozuk(true));
    return () => { iptal = true; };
  }, [url]);

  if (!url) return <div className="foto-yok">Fotoğraf yok</div>;
  if (bozuk) return <div className="foto-yok">Fotoğraf yüklenemedi<br /><small>{url.slice(0, 80)}</small></div>;
  if (!adres) return <div className="foto-yok">Fotoğraf yükleniyor…</div>;
  return (
    <div className="foto-kap">
      <img
        src={adres}
        alt="İhbar fotoğrafı"
        onLoad={(e) => setBoyut([e.currentTarget.naturalWidth, e.currentTarget.naturalHeight])}
        onError={() => setBozuk(true)}
      />
      {boyut && tespitler.map((t, i) => {
        const [x1, y1, x2, y2] = t.bbox || t.bbox_xyxy || [];
        if (x1 == null) return null;
        const [w, h] = boyut;
        return (
          <div
            key={i}
            className="bbox"
            style={{
              left: `${(x1 / w) * 100}%`, top: `${(y1 / h) * 100}%`,
              width: `${((x2 - x1) / w) * 100}%`, height: `${((y2 - y1) / h) * 100}%`,
            }}
          >
            <span>{sinifAdi(t.sinif)} {Math.round(t.guven * 100)}%</span>
          </div>
        );
      })}
    </div>
  );
}

// backend/app/derinlik.py > cukur_derinligi: {goreli, z_skoru, seviye, tahmini_derinlik_cm, alan_m2, malzeme_kg, not}
const DERINLIK_SEVIYE = { yuzeysel: 'Yüzeysel', orta: 'Orta', derin: 'Derin' };
function derinlikYaz(d) {
  const parca = [DERINLIK_SEVIYE[d.seviye] || d.seviye];
  if (d.tahmini_derinlik_cm != null) parca.push(`~${d.tahmini_derinlik_cm} cm`);
  if (d.alan_m2 != null) parca.push(`${d.alan_m2} m²`);
  if (d.malzeme_kg != null) parca.push(`~${d.malzeme_kg} kg asfalt`);
  return parca.filter(Boolean).join(' · ');
}

// gis/karbon.py > kume_karbonu çıktısı. Yaklaşık; soğuk asfalt katsayısı varsayım.
const virgul = (v) => String(v).replace('.', ',');
function KarbonBolumu({ k }) {
  return (
    <div className="bolum karbon">
      <div className="bolum-baslik"><Ikon ad="yaprak" /> Karbon (yaklaşık)</div>
      <p>
        Tahmini <b>{virgul(k.co2e_kg)} kg CO₂e</b> ({k.yontem === 'soguk' ? 'soğuk yama' : 'sıcak asfalt'}, ~{k.malzeme_kg} kg malzeme).
        {k.erken_onarim_kazanci_kg > 0 && (
          <> Beklerse derin çökmeye dönüşür: ~{virgul(k.beklerse_co2e_kg)} kg. <b>Şimdi onarmak {virgul(k.erken_onarim_kazanci_kg)} kg CO₂e tasarruf.</b></>
        )}
      </p>
      <small>Ölçüm: {k.olcum}. {k.not}</small>
    </div>
  );
}

function zamanYaz(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('tr-TR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
}

function Satir({ etiket, children }) {
  return (
    <div className="satir">
      <span>{etiket}</span>
      <b>{children}</b>
    </div>
  );
}

const BILESEN = [
  ['hasar_siddeti', 'Hasar şiddeti', 40],
  ['tekrar', 'Tekrar sayısı', 25],
  ['kritik_yakinlik', 'Kritik nokta yakınlığı', 20],
  ['aciliyet', 'Aciliyet (metin)', 15],
];

const tarihYaz = (iso) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('tr-TR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
};

// "Düzeltildi" işaretleme: tek tıkla kapanmasın diye onay adımı + isteğe bağlı not.
function CozumAlani({ kume, onCoz }) {
  const [acik, setAcik] = useState(false);
  const [not, setNot] = useState('');
  const [bekliyor, setBekliyor] = useState(false);
  const [hata, setHata] = useState('');

  async function onayla() {
    setBekliyor(true);
    setHata('');
    try {
      await onCoz(kume.kume_id, not.trim());
    } catch (e) {
      setHata(e.message);
      setBekliyor(false);
    }
  }

  if (!acik) {
    return (
      <div className="cozum-alani">
        <button className="birincil cozum-dugme" onClick={() => setAcik(true)}><Ikon ad="onay" /> Düzeltildi olarak işaretle</button>
        {kume.telefon_sayisi > 0 && (
          <span className="cozum-bilgi"><Ikon ad="telefon" /> {kume.telefon_sayisi} vatandaş düzeltilince bildirim istedi (SMS / e-posta)</span>
        )}
      </div>
    );
  }
  return (
    <div className="cozum-alani onay">
      <b>Bu iş düzeltildi olarak işaretlenecek</b>
      <ul>
        <li>{kume.bildirim_sayisi} bildirim kapanır, iş listesinden kalkar.</li>
        <li>Aynı noktaya yeni ihbar gelirse vatandaşa “bu tarihten sonra mı çektiniz?” diye sorulur.</li>
        {kume.telefon_sayisi > 0 && <li>{kume.telefon_sayisi} vatandaşa “arıza giderildi” SMS’i gönderilir.</li>}
      </ul>
      <textarea rows={2} placeholder="Not (isteğe bağlı): ör. Sıcak asfalt yapıldı, ekip 3" value={not}
        onChange={(e) => setNot(e.target.value)} />
      {hata && <div className="uyari kirmizi">{hata}</div>}
      <div className="cozum-dugmeler">
        <button onClick={() => setAcik(false)} disabled={bekliyor}>Vazgeç</button>
        <button className="birincil cozum-dugme" onClick={onayla} disabled={bekliyor}>
          {bekliyor ? 'İşaretleniyor…' : <><Ikon ad="onay" /> Onayla</>}
        </button>
      </div>
    </div>
  );
}

export default function IsEmriKarti({ kume, onKapat, onCoz, baslik = 'İş emri' }) {
  if (!kume) return null;
  const tespitler = kume.tespitler || [];
  const ana = tespitler[0] || {};
  const kapali = kume.durum === 'kapali';
  const renk = kapali ? '#2e7d55' : SEVIYE_RENK[kume.oncelik_seviyesi];
  const b = kume.skor_bilesenleri;

  return (
    <div className="kart">
      <div className="kart-ust" style={{ borderColor: renk }}>
        <div>
          <div className="kart-baslik">{baslik} #{kume.kume_id}</div>
          <div className="kart-alt">{sinifAdi(kume.sinif || ana.sinif)} · {kume.birim}</div>
        </div>
        <div className="skor-kutu" style={{ background: renk }}>
          <div className="skor-buyuk">{kapali ? <Ikon ad="onay" /> : kume.oncelik_skoru}</div>
          <div className="skor-ad">{kapali ? 'Düzeltildi' : seviyeAdi(kume.oncelik_seviyesi)}</div>
        </div>
        {onKapat && <button className="kapat" onClick={onKapat} aria-label="Kapat">×</button>}
      </div>

      {kapali && (
        <div className="uyari yesil">
          <Ikon ad="onay" /> {tarihYaz(kume.cozulme_zamani)} tarihinde düzeltildi olarak işaretlendi.
          {kume.cozum_notu && <><br /><i>“{kume.cozum_notu}”</i></>}
        </div>
      )}
      {kume.onceki_kume_id != null && (
        <div className="uyari turuncu">
          <Ikon ad="tekrar" /> Bu nokta daha önce düzeltilmişti{kume.onceki_cozulme_zamani ? ` (${tarihYaz(kume.onceki_cozulme_zamani)}, iş #${kume.onceki_kume_id})` : ` (iş #${kume.onceki_kume_id})`}.
          Vatandaş fotoğrafı bu tarihten sonra çektiğini onayladı: yer yeniden bozulmuş, kalıcı onarım gerekebilir.
        </div>
      )}
      {!kapali && onCoz && <CozumAlani kume={kume} onCoz={onCoz} />}

      {!kapali && kume.bildirim_gonder && <div className="uyari kirmizi"><Ikon ad="zil" /> Anında bildirim gönderildi</div>}
      {kume.aciliyet?.celiski && (
        <div className="uyari turuncu"><Ikon ad="uyari" /> Metin–fotoğraf çelişkisi: {kume.aciliyet.celiski_aciklama || 'İnceleme gerekli'}</div>
      )}
      {kume.kok_neden_uyarilari?.map((u, i) => <div key={i} className="uyari mavi"><Ikon ad="anahtar" /> {u}</div>)}
      {kume.supheli_ihbar_sayisi > 0 && (
        <div className="uyari turuncu">
          <Ikon ad="arama" /> {kume.supheli_ihbar_sayisi} bildirimde sahte/tekrar ihbar şüphesi (konum uyumsuz, eski ya da tekrar fotoğraf). Ayrıntı aşağıda.
        </div>
      )}

      <FotoKutulu key={kume.foto_url || 'yok'} url={kume.foto_url} tespitler={tespitler} />

      <div className="bolum">
        <Satir etiket="Bildiren vatandaş">{kume.bildirim_sayisi} kişi</Satir>
        <Satir etiket="Tadilat talimatı">{ana.tadilat_talimati || '—'}</Satir>
        {ana.derinlik && (
          <Satir etiket="Derinlik / malzeme">
            {derinlikYaz(ana.derinlik)}
          </Satir>
        )}
        {ana.sinif === 'tikali_mazgal'
          ? <Satir etiket="Tür">Vatandaş seçimi (fotoğraf kanıt; YOLO kullanılmadı)</Satir>
          : <Satir etiket="Model güveni">{ana.guven != null ? `%${Math.round(ana.guven * 100)}` : '—'}</Satir>}
        {kume.kritik_nokta && <Satir etiket="En yakın kritik nokta">{kume.kritik_nokta}</Satir>}
        {kume.aciliyet?.risk_ifadeleri?.length > 0 && (
          <Satir etiket="Risk ifadeleri">{kume.aciliyet.risk_ifadeleri.join(', ')}</Satir>
        )}
      </div>

      {kume.karbon && <KarbonBolumu k={kume.karbon} />}

      {b && (
        <div className="bolum">
          <div className="bolum-baslik">Öncelik skoru dökümü</div>
          {BILESEN.map(([k, ad, max]) => (
            <div key={k} className="cubuk-satir">
              <span>{ad}</span>
              <div className="cubuk"><div style={{ width: `${((b[k] || 0) / max) * 100}%`, background: renk }} /></div>
              <b>{b[k] ?? 0}/{max}</b>
            </div>
          ))}
        </div>
      )}

      {kume.ihbarlar?.length > 0 ? (
        <div className="bolum">
          <div className="bolum-baslik">Vatandaş bildirimleri ({kume.ihbarlar.length})</div>
          <ul className="ihbar-gecmisi">
            {[...kume.ihbarlar].reverse().map((i, n) => (
              <li key={i.id ?? n}>
                <span className="zaman">{zamanYaz(i.olusturma_zamani)}</span>
                <span>
                  “{i.aciklama || '—'}”{i.celiski && <b className="celiski-isaret"> <Ikon ad="uyari" /> çelişki</b>}
                  <SahteRozetleri kontrol={i.sahte_kontrol} />
                  {(smsBekliyor(i) || i.bildirim_gonderildi) && (
                    <span className="rozetler"><span className="srozet bilgi" title="Numara panelde gösterilmez (KVKK)">
                      <Ikon ad="telefon" /> {i.bildirim_gonderildi ? 'Bildirim gönderildi' : 'Düzeltilince bildirim istiyor'}
                    </span></span>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : kume.aciklama && (
        <div className="bolum">
          <div className="bolum-baslik">Vatandaş açıklaması</div>
          <p className="aciklama">“{kume.aciklama}”</p>
        </div>
      )}
      <div className="kart-dipnot">
        Derinlik tek kameradan göreli tahmindir; cm ve kg varsayımla kabaca hesaplanır.
        Üretimde telefonun AR/LiDAR verisiyle gerçek ölçüme geçilir.
      </div>
    </div>
  );
}
