// İnceleme bekleyen ihbarlar için ortak metinler ve biçimlendirme (GET /panel/inceleme > inceleme_nedeni).
export const NEDEN_AD = {
  tespit_yok: { kisa: 'Tespit yok', uzun: 'Fotoğrafta arıza otomatik tespit edilemedi. Fotoğrafa bakıp türünü ve birimini belirleyin.' },
  kayit_hatasi: { kisa: 'Kayıt hatası', uzun: 'Arıza tespit edildi ama kümelemeye kaydedilemedi (veritabanı). Sistem yöneticisine iletin.' },
  duzeltme_sonrasi_belirsiz: { kisa: 'Düzeltilen yer', uzun: 'Bu nokta yakın zamanda düzeltildi; vatandaş fotoğrafın düzeltmeden sonra çekildiğinden emin değil. Yerinde kontrol edin.' },
  cozulen_yer_belirsiz: { kisa: 'Düzeltilen yer', uzun: 'Bu nokta yakın zamanda düzeltildi; vatandaş fotoğrafın düzeltmeden sonra çekildiğinden emin değil. Yerinde kontrol edin.' },
  yapay_zeka_suphesi: { kisa: 'YZ şüphesi', uzun: 'Fotoğraf yapay zekâ ile üretilmiş olabilir. Gerçekse işe dönüştürün, değilse reddedin.' },
  yapay_zeka: { kisa: 'YZ görseli', uzun: 'Fotoğraf yapay zekâ ile üretilmiş bulundu; ihbar elendi.' },
  eski_goruntu: { kisa: 'Eski görüntü', uzun: 'Vatandaş fotoğrafın düzeltmeden önce çekildiğini belirtti; iş açılmadı.' },
  metin_celiskisi: { kisa: 'Metin–foto çelişkisi', uzun: 'Açıklama başka bir arızayı anlatıyor, fotoğrafta başka bir şey tespit edildi; iş açılmadı. Fotoğrafa bakın: gerçekse işe dönüştürün, değilse reddedin.' },
  ilgisi_belirsiz: { kisa: 'Fotoğraf belirsiz', uzun: 'Fotoğrafın yol / altyapıyla ilgisi belirsiz (ör. manzara); iş açılmadı. Gerçek bir arızaysa işe dönüştürün.' },
  ilgisiz_foto: { kisa: 'İlgisiz fotoğraf', uzun: 'Fotoğrafta altyapı görünmüyor (afiş, ekran görüntüsü, selfie vb.); ihbar kaydedilmedi.' },
};

export function zamanOnce(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const dk = Math.round((Date.now() - d.getTime()) / 60000);
  if (dk < 1) return 'az önce';
  if (dk < 60) return `${dk} dk önce`;
  if (dk < 24 * 60) return `${Math.floor(dk / 60)} sa önce`;
  return d.toLocaleString('tr-TR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
}
