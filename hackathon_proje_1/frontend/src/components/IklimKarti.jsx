import { useState } from 'react';
import MiniGrafik from './MiniGrafik';
import { RISK_AD } from '../sabitler';
import Ikon from './Ikon';

// İklim kartı: GET /panel/iklim (bozulma + sel riski). Öncelik skorunu DEĞİŞTİRMEZ; yalnızca gösterir.
const gunAd = (t) => new Date(`${t}T12:00:00`).toLocaleDateString('tr-TR', { day: 'numeric', month: 'short' });
const oranYaz = (o) => `normalin ${String(o).replace('.', ',')} katı`;

export default function IklimKarti({ iklim, hata, senaryo, onSenaryo, onNoktaSec, yukleniyor }) {
  const [acik, setAcik] = useState(true);
  if (!iklim && !hata) return null;
  if (iklim?.yok) return null; // backend'de uç henüz yok: kart gizli

  const b = iklim?.bozulma, s = iklim?.sel;
  const selGun = s?.uc_gun_icinde_uyari ? (s.gunler || []).slice(0, 3).find((g) => g.seviye !== 'dusuk') || s.en_kotu_gun : null;
  const noktalar = s?.oncelikli_noktalar || [];

  return (
    <div className={`iklim-karti ${acik ? 'acik' : ''}`}>
      <button className="iklim-baslik" onClick={() => setAcik(!acik)} aria-expanded={acik}>
        <span><Ikon ad="bulut" /> İklim riski</span>
        {b && <span className={`risk-rozet ${b.bugun.seviye}`}>Bozulma {RISK_AD[b.bugun.seviye]}</span>}
        {s && <span className={`risk-rozet ${selGun ? selGun.seviye : 'dusuk'}`}>Sel {selGun ? RISK_AD[selGun.seviye] : 'yok'}</span>}
        <span className="iklim-ok">{acik ? '▴' : '▾'}</span>
      </button>

      {acik && (
        <div className="iklim-icerik">
          {iklim?.senaryo && <div className="senaryo-etiketi"><Ikon ad="uyari" /> Senaryo, gerçek tahmin değil (yarına 45 mm sağanak yazıldı)</div>}
          {hata && <div className="uyari kirmizi">İklim verisi alınamadı: {hata}</div>}

          {b && (
            <section>
              <div className="iklim-satir">
                <b>Yol bozulma riski: {RISK_AD[b.bugun.seviye].toLocaleUpperCase('tr')}</b>
                <span>({oranYaz(b.bugun.oran)})</span>
              </div>
              <div className="iklim-alt">
                Son 14 günde {b.nedenler?.donma_cozulme_gunu_14 ?? '—'} donma-çözülme günü
                {b.nedenler?.yagis_mm_30 != null && ` · 30 günde ${String(b.nedenler.yagis_mm_30).replace('.', ',')} mm yağış`}
              </div>
              <MiniGrafik baslik="16 günlük bozulma riski (1 = normal hafta)" veri={b.gunler} deger={(g) => g.oran}
                etiketBicim={(g) => gunAd(g.tarih)} birim="×"
                esikler={[{ deger: b.esik.orta, etiket: 'orta' }, { deger: b.esik.yuksek, etiket: 'yüksek' }]} />
            </section>
          )}

          {s && (
            <section>
              <div className="iklim-satir">
                {selGun
                  ? <><b className="sel-uyari">Sel: {RISK_AD[selGun.seviye].toLocaleUpperCase('tr')}</b>
                    <span>{gunAd(selGun.tarih)}, {String(selGun.yagis_mm).replace('.', ',')} mm</span></>
                  : <><b>Sel: önümüzdeki 3 gün risk yok</b></>}
              </div>
              <MiniGrafik baslik="7 günlük yağış tahmini (mm)" tur="cubuk" veri={(s.gunler || []).slice(0, 7)}
                deger={(g) => g.yagis_mm} etiketBicim={(g) => gunAd(g.tarih)} birim=" mm" vurgu={(g) => g.seviye !== 'dusuk'} />
              {noktalar.length > 0 && (
                <div className="mazgal-listesi">
                  <div className="bolum-baslik"><Ikon ad="damla" /> Sağanaktan önce açılacak mazgallar ({noktalar.length})</div>
                  <ol>
                    {noktalar.slice(0, 6).map((n) => (
                      <li key={n.kume_id} onClick={() => onNoktaSec?.(n)}>
                        <b>#{n.kume_id}</b> {n.neden}
                      </li>
                    ))}
                  </ol>
                </div>
              )}
            </section>
          )}

          <div className="iklim-dugmeler">
            <button className={senaryo ? 'senaryo-acik' : ''} onClick={() => onSenaryo(senaryo ? null : 'saganak')} disabled={yukleniyor}>
              {senaryo ? <><Ikon ad="yenile" /> Gerçek tahmine dön</> : <><Ikon ad="bulut" /> Sağanak senaryosu (demo)</>}
            </button>
          </div>
          <div className="kart-dipnot">
            {iklim?.hava_kaynagi || 'Open-Meteo'} · Modeller Chicago 311 verisiyle eğitildi; Karabük'te doğrulanmadı.
            Öncelik puanını değiştirmez.
          </div>
        </div>
      )}
    </div>
  );
}
