import { useState } from 'react';
import { KURUM } from '../kurum';

// public/kurum/ altındaki logoyu sırayla dener; hiçbiri yoksa nötr monogram gösterir.
export default function KurumLogosu({ boyut = 36, acik = false }) {
  const [sira, setSira] = useState(0);
  const yol = KURUM.logolar[sira];

  if (yol) {
    return (
      <img
        src={yol}
        alt={`${KURUM.ad} logosu`}
        className="kurum-logo"
        style={{ height: boyut, width: 'auto' }}
        onError={() => setSira((s) => s + 1)}
      />
    );
  }
  return (
    <span
      className={`kurum-monogram ${acik ? 'acik' : ''}`}
      style={{ width: boyut, height: boyut, fontSize: boyut * 0.5 }}
      title="Logo yeri: public/kurum/logo.svg"
      aria-label={KURUM.ad}
    >
      {KURUM.monogram}
    </span>
  );
}
