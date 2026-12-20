import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter'
import './index.css'
import App from './App.tsx'
import { rememberedLocale, setLocale } from './i18n/index.ts'
import { ThemeProvider } from './components/theme/ThemeProvider.tsx'

// Espera o idioma antes de desenhar, para a tela não piscar em português.
// Se o arquivo do idioma não vier, segue em português.
const remembered = rememberedLocale()
await setLocale(remembered.locale, remembered.source).catch(() => undefined)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      <App />
    </ThemeProvider>
  </StrictMode>,
)
