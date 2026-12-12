import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import 'leaflet/dist/leaflet.css'
import './index.css'
import App from './App.jsx'
import VatandasApp from './vatandas/VatandasApp.jsx'

// İki ayrı uygulama: /vatandas → ihbar gönderme, diğer her yol → belediye paneli.
const vatandas = window.location.pathname.startsWith('/vatandas')

createRoot(document.getElementById('root')).render(
  <StrictMode>
    {vatandas ? <VatandasApp /> : <App />}
  </StrictMode>,
)
