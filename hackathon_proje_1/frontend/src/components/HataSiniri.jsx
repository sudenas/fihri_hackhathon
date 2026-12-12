import { Component } from 'react';

// Bir bileşende beklenmeyen veri yüzünden hata olursa yalnızca o bölüm "gösterilemedi" der;
// panelin geri kalanı (liste, harita, uyarılar) çalışmaya devam eder. `anahtar` değişince yeniden dener.
export default class HataSiniri extends Component {
  state = { hata: null, anahtar: this.props.anahtar };

  static getDerivedStateFromError(hata) {
    return { hata };
  }

  static getDerivedStateFromProps(props, state) {
    return props.anahtar !== state.anahtar ? { hata: null, anahtar: props.anahtar } : null;
  }

  componentDidCatch(hata, bilgi) {
    console.error(`[panel] ${this.props.ad || 'bileşen'} gösterilemedi:`, hata, bilgi?.componentStack);
  }

  render() {
    if (this.state.hata) {
      return (
        <div className="hata-siniri">
          {this.props.ad || 'Bu bölüm'} gösterilemedi.
          <small>{String(this.state.hata?.message || this.state.hata).slice(0, 160)}</small>
        </div>
      );
    }
    return this.props.children;
  }
}
