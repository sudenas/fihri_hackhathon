// Uygulamanın kendi simge seti: 16x16 ızgarada, 1,5 px ince çizgi, tek renk (yazının rengini alır).
// Hazır emoji yerine kullanılır; her yerde aynı çizgi kalınlığı ve köşe yuvarlaklığı.
const YOLLAR = {
  onay: 'M3 8.5l3 3 7-7',
  kapat: 'M4 4l8 8M12 4l-8 8',
  uyari: 'M8 2.2 14.6 13.6H1.4ZM8 6.4v3.4M8 11.7v.1',
  konum: 'M8 14.6s4.8-4.4 4.8-8.2a4.8 4.8 0 0 0-9.6 0c0 3.8 4.8 8.2 4.8 8.2ZM8 8.3a1.9 1.9 0 1 0 0-3.8 1.9 1.9 0 0 0 0 3.8Z',
  telefon: 'M5.2 1.5h5.6a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H5.2a1 1 0 0 1-1-1v-11a1 1 0 0 1 1-1ZM7 12.3h2',
  eposta: 'M2 3.5h12v9H2ZM2.3 3.8 8 8.6l5.7-4.8',
  tekrar: 'M2.6 7.4A5.5 5.5 0 0 1 12.2 4M13.4 8.6A5.5 5.5 0 0 1 3.8 12M12.4 1.6v2.6H9.8M3.6 14.4v-2.6h2.6',
  saat: 'M8 14.5a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13ZM8 4.6V8l2.4 1.6',
  damla: 'M8 1.9S3.6 6.9 3.6 9.9a4.4 4.4 0 0 0 8.8 0C12.4 6.9 8 1.9 8 1.9Z',
  bulut: 'M4.6 10.4a2.9 2.9 0 0 1 .2-5.8 3.9 3.9 0 0 1 7.5 1.1 2.4 2.4 0 0 1 .1 4.7ZM5.6 12.6l-.7 1.6M8.4 12.6l-.7 1.6M11.2 12.6l-.7 1.6',
  zil: 'M4.2 11.4V7.6a3.8 3.8 0 0 1 7.6 0v3.8l1.2 1.4H3ZM6.6 14.4h2.8',
  anahtar: 'M10.6 1.9a3.4 3.4 0 0 0-3.1 4.7L2.2 11.9l1.9 1.9 5.3-5.3a3.4 3.4 0 0 0 4.7-3.1l-2 2-1.8-.5-.5-1.8Z',
  not: 'M3.6 1.6h5.8l3 3v9.8H3.6ZM5.6 7.8h4.8M5.6 10.4h4.8M5.6 5.2h2.2',
  yaprak: 'M2.8 13.2C2.8 6.8 6.8 3 13.4 2.6 13 9.2 9.4 13.2 2.8 13.2ZM2.8 13.2 8.6 7.4',
  arama: 'M7 12a5 5 0 1 0 0-10 5 5 0 0 0 0 10ZM10.7 10.7l3.7 3.7',
  hastane: 'M2.5 14.4V3.6h11v10.8ZM8 5.8v5M5.5 8.3h5',
  okul: 'M1.5 6.2 8 2.8l6.5 3.4L8 9.6ZM4 7.6v3.8c1 1.2 2.4 1.9 4 1.9s3-.7 4-1.9V7.6',
  alev: 'M8 14.5c2.7 0 4.4-1.8 4.4-4.3 0-3-2.4-4.2-2.4-7.6-1.8 1-3 2.8-3 4.6-.8-.5-1.2-1.3-1.3-2.2-1.2 1-2.1 2.8-2.1 5.2 0 2.5 1.7 4.3 4.4 4.3Z',
  kamera: 'M1.6 5.2h3l1.4-2h4l1.4 2h3v8.2H1.6ZM8 11.4a2.4 2.4 0 1 0 0-4.8 2.4 2.4 0 0 0 0 4.8Z',
  yenile: 'M3.2 8a4.8 4.8 0 1 0 1.4-3.4M3.4 1.9v2.9h2.9',
  grafik: 'M2 13.5h12M4 11V8M7 11V5M10 11V7M13 11V3.5',
  kisi: 'M8 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM2.5 14.5c.6-2.9 2.8-4.6 5.5-4.6s4.9 1.7 5.5 4.6',
  liste: 'M5.5 4h8M5.5 8h8M5.5 12h8M2.5 4h.1M2.5 8h.1M2.5 12h.1',
  arti: 'M8 3v10M3 8h10',
  cikis: 'M6 2.5H3v11h3M10.5 5l3 3-3 3M13.5 8H6.5',
  kilit: 'M3.5 7.5h9v6.5h-9ZM5.5 7.5V5a2.5 2.5 0 0 1 5 0v2.5',
};

export const IKONLAR = Object.keys(YOLLAR);

/** <Ikon ad="konum" /> — satır içinde yazı boyutunda; boyut px verilirse ona göre. */
export default function Ikon({ ad, boyut, className = '', baslik }) {
  const d = YOLLAR[ad];
  if (!d) return null;
  return (
    <svg className={`ikon ${className}`} viewBox="0 0 16 16" width={boyut} height={boyut}
      style={boyut ? { width: boyut, height: boyut } : undefined}
      aria-hidden={baslik ? undefined : 'true'} role={baslik ? 'img' : undefined} aria-label={baslik}>
      <path d={d} />
    </svg>
  );
}

/** Leaflet divIcon gibi HTML metni isteyen yerler için aynı simge. */
export function ikonSvg(ad, boyut = 14) {
  const d = YOLLAR[ad];
  return d ? `<svg class="ikon" viewBox="0 0 16 16" width="${boyut}" height="${boyut}" aria-hidden="true"><path d="${d}"/></svg>` : '';
}
