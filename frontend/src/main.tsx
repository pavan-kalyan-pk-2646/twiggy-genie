import '@fontsource/mukta/latin-400.css'
import '@fontsource/mukta/latin-ext-400.css'
import '@fontsource/mukta/latin-600.css'
import '@fontsource/mukta/latin-ext-600.css'
import '@fontsource/mukta/latin-700.css'
import '@fontsource/mukta/latin-ext-700.css'
import '@fontsource/cinzel/latin-600.css'
import '@fontsource/cinzel/latin-ext-600.css'
import './index.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App, { firstPage } from './App'

const start = () => createRoot(document.getElementById('root')!).render(<StrictMode><BrowserRouter><App /></BrowserRouter></StrictMode>)
void Promise.resolve(firstPage()).catch(() => {}).finally(start) // if the page's code can't be fetched, React still starts and says so
