// Kurum kimliği: ad, logo, renkler TEK yerden. Başka bir belediyeye uyarlamak için yalnızca bu dosya değişir.
//
// LOGO: Belediyenin izinli logosunu public/kurum/logo.svg (ya da logo.png) olarak koyun; uygulama
// kendiliğinden kullanır. Dosya yoksa nötr bir monogram gösterilir. Resmi logo bu repoya izinsiz eklenmemeli.
//
// RENKLER: public/kurum/logo.png'den ölçüldü (mavi #2050a0, kırmızı #e01020, dişli grisi #d0d0d0).
// Ana renk, beyaz yazı okunsun diye logo mavisinin bir ton koyusu. Kırmızı yalnız ince şeritte kullanılır;
// öncelik renkleri (P1 kırmızı / P2 turuncu / P3 sarı) anlamlıdır, temadan bağımsız kalır (sabitler.js).
// Belediyenin kurumsal kimlik kılavuzundaki resmi kodlar gelince yalnızca `renk` değişir.

export const KURUM = {
  ad: 'Karabük Belediyesi',
  kisaAd: 'Karabük',
  monogram: 'K',
  ilce: 'Karabük Merkez',
  logolar: ['kurum/logo.svg', 'kurum/logo.png'].map((p) => import.meta.env.BASE_URL + p), // alt klasörde (Pages) de çalışsın
  prototipNotu: 'Hackathon prototipi. Resmi bir belediye hizmeti değildir.',
  renk: {
    ana: '#1a3f7c',        // logo mavisinin koyusu: üst çubuk, birincil düğmeler
    anaAcik: '#2050a0',    // logo mavisi: hover, kök neden halkası
    anaZemin: '#e8eef8',   // seçili satır, bilgi kutuları
    serit: '#e01020',      // logo kırmızısı: yalnız üst çubuğun alt şeridi
    vurgu: '#2e7d55',      // yeşil: başarı, "iletildi", aktif sekme çizgisi
    vurguZemin: '#e6f3ec',
    celik: '#5d6b7a',      // dişli grisinin koyusu: ikincil metin
    zemin: '#f2f4f7',
  },
};

/** Tema renklerini CSS değişkeni olarak sayfaya uygular (index.css ve vatandas.css bunları kullanır). */
export function temayiUygula() {
  const r = KURUM.renk;
  const kok = document.documentElement.style;
  kok.setProperty('--ana', r.ana);
  kok.setProperty('--ana-acik', r.anaAcik);
  kok.setProperty('--ana-zemin', r.anaZemin);
  kok.setProperty('--serit', r.serit);
  kok.setProperty('--vurgu', r.vurgu);
  kok.setProperty('--vurgu-zemin', r.vurguZemin);
  kok.setProperty('--soluk', r.celik);
  kok.setProperty('--zemin', r.zemin);
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', r.ana);
}
