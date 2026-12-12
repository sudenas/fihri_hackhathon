// Kurum kimliği: ad, logo, renkler TEK yerden. Başka bir belediyeye uyarlamak için yalnızca bu dosya değişir.
//
// LOGO: Belediyenin izinli logosunu public/kurum/logo.svg (ya da logo.png) olarak koyun; uygulama
// kendiliğinden kullanır. Dosya yoksa nötr bir monogram gösterilir. Resmi logo bu repoya izinsiz eklenmemeli.
//
// RENKLER: Aşağıdakiler Karabük'ün demir-çelik ve orman kimliğinden esinlenen TASLAK renklerdir;
// belediyenin resmi kurumsal kimlik renkleri değildir. Resmi kodlar gelince yalnızca `renk` değişir.
// Öncelik renkleri (P1 kırmızı / P2 turuncu / P3 sarı) anlamlıdır, temadan bağımsız kalır (sabitler.js).

export const KURUM = {
  ad: 'Karabük Belediyesi',
  kisaAd: 'Karabük',
  monogram: 'K',
  ilce: 'Karabük Merkez',
  logolar: ['/kurum/logo.svg', '/kurum/logo.png'],
  prototipNotu: 'Hackathon prototipi. Resmi bir belediye hizmeti değildir.',
  renk: {
    ana: '#16324f',        // çelik laciverti: üst çubuk, birincil düğmeler
    anaAcik: '#24507a',    // hover / ikincil vurgu
    anaZemin: '#e7eef6',   // seçili satır, aktif sekme zemini
    vurgu: '#2f7d5b',      // orman yeşili: başarı, "iletildi"
    vurguZemin: '#e6f3ec',
    celik: '#5b6b7b',      // ikincil metin
    zemin: '#f3f5f7',
  },
};

/** Tema renklerini CSS değişkeni olarak sayfaya uygular (index.css ve vatandas.css bunları kullanır). */
export function temayiUygula() {
  const r = KURUM.renk;
  const kok = document.documentElement.style;
  kok.setProperty('--ana', r.ana);
  kok.setProperty('--ana-acik', r.anaAcik);
  kok.setProperty('--ana-zemin', r.anaZemin);
  kok.setProperty('--vurgu', r.vurgu);
  kok.setProperty('--vurgu-zemin', r.vurguZemin);
  kok.setProperty('--soluk', r.celik);
  kok.setProperty('--zemin', r.zemin);
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', r.ana);
}
