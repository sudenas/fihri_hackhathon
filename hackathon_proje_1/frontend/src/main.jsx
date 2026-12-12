import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import 'leaflet/dist/leaflet.css'
import './index.css'
import App from './App.jsx'
import VatandasApp from './vatandas/VatandasApp.jsx'
import { KURUM, temayiUygula } from './kurum.js'

temayiUygula()

// İki ayrı uygulama: /vatandas → ihbar gönderme, diğer her yol → belediye paneli.
// Android uygulaması ve karekodla açılan demo yalnızca vatandaş yüzünü derler (VITE_UYGULAMA=vatandas).
const vatandas = import.meta.env.VITE_UYGULAMA === 'vatandas' || window.location.pathname.startsWith('/vatandas')
document.title = vatandas ? `Arıza Bildir · ${KURUM.ad}` : `Altyapı Arıza Paneli · ${KURUM.ad}`

createRoot(document.getElementById('root')).render(
  <StrictMode>
    {vatandas ? <VatandasApp /> : <App />}
  </StrictMode>,
)
