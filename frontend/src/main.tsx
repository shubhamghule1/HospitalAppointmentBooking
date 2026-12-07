import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { AppointmentPage } from './views/AppointmentPage'
import './styles.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode><AppointmentPage /></StrictMode>,
)
