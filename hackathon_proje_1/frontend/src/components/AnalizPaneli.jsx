import { useEffect, useState } from 'react';
import { getAnaliz } from '../api';
import { SEVIYE, RISK_AD } from '../sabitler';
import { NEDEN_AD } from '../inceleme';
import MiniGrafik from './MiniGrafik';
import Ikon from './Ikon';

// GET /panel/analiz?gun= (gis/analiz.py) + iklim bölümü (Kişi 3, Görev D; yoksa gösterilmez).
const sayiYaz = (v, ek = '') => (v == null ? '—' : `${String(v).replace('.', ',')}${ek}`);
// t: "2026-12-13" ya da backend'in saatli ISO değeri ("2026-12-13T00:56:00+03:00"); gün kısmı alınır
const gunAd = (t) => new Date(`${String(t).slice(0, 10)}T12:00:00`).toLocaleDateString('tr-TR', { day: 'numeric', month: 'short' });

function Kutu({ deger, etiket, alt }) {
  return (
    <div className="kpi">
      <b>{deger}</b>
      <span>{etiket}</span>
      {alt && <small>{alt}</small>}
    </div>
  );
}

function IklimBolumu({ iklim }) {
  if (!iklim) return null;
  if (iklim.hata) return <div className="uyari turuncu">İklim bölümü: {iklim.hata}</div>;
  const ys = iklim.yagisli_gunlerde_su_arizasi;
  const kat = ys && ys.kuru_gun_ort > 0 ? ys.yagisli_gun_ort / ys.kuru_gun_ort : null;
  const k = iklim.karbon;
  return (
    <section className="analiz-bolum">
      <h3><Ikon ad="bulut" /> İklim</h3>
      <div className="kpi-satiri">
        <Kutu deger={sayiYaz(iklim.hava?.yagis_mm, ' mm')} etiket="toplam yağış"
          alt={iklim.hava?.en_yagisli_gun ? `en yağışlı: ${gunAd(iklim.hava.en_yagisli_gun)}` : null} />
        <Kutu deger={sayiYaz(iklim.hava?.donma_cozulme_gunu)} etiket="donma-çözülme günü" />
        <Kutu deger={iklim.bozulma_bugun ? RISK_AD[iklim.bozulma_bugun.seviye] : '—'} etiket="bugünkü bozulma riski"
          alt={iklim.bozulma_bugun ? `normalin ${sayiYaz(iklim.bozulma_bugun.oran)} katı` : null} />
        <Kutu deger={iklim.sel_uyarisi_3_gun ? 'Var' : 'Yok'} etiket="3 günde sel uyarısı" />
      </div>
      {ys && (
        <p className="analiz-cumle">
          {kat != null
            ? <>Yağışlı günlerde günde <b>{sayiYaz(ys.yagisli_gun_ort)}</b>, kuru günlerde <b>{sayiYaz(ys.kuru_gun_ort)}</b> su arızası
              bildirildi: yağışlı günlerde <b>{sayiYaz(Math.round(kat * 10) / 10)} kat</b>.</>
            : <>Yağışlı {ys.yagisli_gun} gün, kuru {ys.kuru_gun} gün; günlük su arızası ortalaması
              {' '}{sayiYaz(ys.yagisli_gun_ort)} / {sayiYaz(ys.kuru_gun_ort)}.</>}
        </p>
      )}
      {k && (
        <p className="analiz-cumle">
          Düzeltilen çukurların onarım emisyonu yaklaşık <b>{sayiYaz(k.cozulen_cukur_co2e_kg, ' kg CO₂e')}</b>.
          Açık yüzeysel ve orta çukurlar şimdi onarılırsa, derin çökmeye dönüşmeleri beklenirse oluşacak emisyona göre
          yaklaşık <b>{sayiYaz(k.acik_cukur_erken_onarim_kazanci_kg, ' kg CO₂e')}</b> tasarruf.
          <small> ({k.not || 'Yaklaşık.'} Soğuk asfalt katsayısı varsayım.)</small>
        </p>
      )}
    </section>
  );
}

export default function AnalizPaneli({ onKapat }) {
  const [gun, setGun] = useState(7);
  const [veri, setVeri] = useState(null);
  const [hata, setHata] = useState('');

  useEffect(() => {
    let iptal = false;
    setHata('');
    getAnaliz(gun).then((v) => !iptal && setVeri(v)).catch((e) => !iptal && setHata(e.message));
    return () => { iptal = true; };
  }, [gun]);

  const o = veri?.ozet;
  return (
    <div className="modal-arka" onClick={onKapat}>
      <div className="modal analiz-modal" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Dönem analizi">
        <div className="modal-ust">
          <h2>{gun === 7 ? 'Haftalık' : `${gun} günlük`} analiz</h2>
          <div className="gun-secici">
            {[7, 30].map((g) => <button key={g} className={g === gun ? 'aktif' : ''} onClick={() => setGun(g)}>{g} gün</button>)}
          </div>
          <button className="kapat" onClick={onKapat} aria-label="Kapat">×</button>
        </div>
        {hata && <div className="uyari kirmizi">Analiz alınamadı: {hata}</div>}
        {!veri && !hata && <div className="liste-bos">Yükleniyor…</div>}
        {veri && (
          <div className="analiz-govde">
            {veri.donem && <div className="analiz-donem">{gunAd(veri.donem.baslangic)} – {gunAd(veri.donem.bitis)}{veri.not ? ` · ${veri.not}` : ''}</div>}
            <div className="kpi-satiri">
              <Kutu deger={sayiYaz(o.gelen_ihbar)} etiket="gelen ihbar" alt={o.kamera_tespiti ? `${o.kamera_tespiti} kamera tespiti` : null} />
              <Kutu deger={sayiYaz(o.yeni_is)} etiket="yeni iş" />
              <Kutu deger={sayiYaz(o.cozulen_is)} etiket="düzeltilen iş"
                alt={o.ortalama_cozum_saat != null ? `ort. ${sayiYaz(o.ortalama_cozum_saat)} saatte` : null} />
              <Kutu deger={sayiYaz(o.acik_is)} etiket="açık iş"
                alt={o.acik_is_oncelik ? Object.entries(o.acik_is_oncelik).map(([p, n]) => `${n} ${SEVIYE[p]?.kisa.toLocaleLowerCase('tr')}`).join(' · ') : null} />
              <Kutu deger={sayiYaz(o.inceleme_bekleyen)} etiket="inceleme bekleyen"
                alt={(o.yapay_zeka_elenen || o.yapay_zeka_suphesi) ? `${o.yapay_zeka_elenen || 0} YZ elendi · ${o.yapay_zeka_suphesi || 0} şüpheli` : null} />
            </div>

            {veri.gunluk?.length > 0 && (
              <section className="analiz-bolum analiz-grafikler">
                <div>
                  <h4>Günlük gelen ihbar</h4>
                  <MiniGrafik baslik="Günlük gelen ihbar" tur="cubuk" veri={veri.gunluk} deger={(g) => g.gelen}
                    etiketBicim={(g) => gunAd(g.tarih)} birim=" ihbar" yukseklik={64} />
                </div>
                <div>
                  <h4>Günlük düzeltilen iş</h4>
                  <MiniGrafik baslik="Günlük düzeltilen iş" tur="cubuk" veri={veri.gunluk} deger={(g) => g.cozulen}
                    etiketBicim={(g) => gunAd(g.tarih)} birim=" iş" yukseklik={64} />
                </div>
              </section>
            )}

            {veri.birimler?.length > 0 && (
              <section className="analiz-bolum">
                <h3>Birimler</h3>
                <table className="analiz-tablo">
                  <thead><tr><th>Birim</th><th>Yeni iş</th><th>Düzeltilen</th><th>Açık</th><th>Açık acil</th></tr></thead>
                  <tbody>
                    {veri.birimler.map((b) => (
                      <tr key={b.birim}><td>{b.birim}</td><td>{b.yeni_is}</td><td>{b.cozulen_is}</td><td>{b.acik_is}</td>
                        <td>{b.acil_acik ? <b className="acil-metin">{b.acil_acik}</b> : 0}</td></tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )}

            {veri.kumelenmeyen_nedenleri && Object.keys(veri.kumelenmeyen_nedenleri).length > 0 && (
              <section className="analiz-bolum">
                <h3>Kümeye girmeyen ihbarlar</h3>
                <ul className="neden-listesi">
                  {Object.entries(veri.kumelenmeyen_nedenleri).map(([n, s]) => (
                    <li key={n}><span>{NEDEN_AD[n]?.kisa || n}</span><b>{s}</b></li>
                  ))}
                </ul>
              </section>
            )}

            <IklimBolumu iklim={veri.iklim} />
          </div>
        )}
      </div>
    </div>
  );
}
