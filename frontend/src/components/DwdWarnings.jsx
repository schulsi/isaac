import { useEffect, useState } from 'react'
import { getDwdWarnings } from '../services/api'
import { useSettings } from '../contexts/SettingsContext'

export default function DwdWarnings() {
  const [warnings, setWarnings] = useState()
  const { formatDateTime } = useSettings()
  useEffect(() => {
    let active = true
    const refresh = async () => {
      try {
        const { data } = await getDwdWarnings()
        if (active) setWarnings(data.warnings)
      } catch {
        if (active) setWarnings(null)
      }
    }
    refresh()
    const timer = setInterval(refresh, 300000)
    window.addEventListener('dashboard-refresh', refresh)
    return () => {
      active = false
      clearInterval(timer)
      window.removeEventListener('dashboard-refresh', refresh)
    }
  }, [])

  return <section className="text-xs mb-2" aria-live="polite">
    <a className="underline" href="https://www.dwd.de/warnungen" target="_blank" rel="noreferrer">DWD warnings</a>
    {warnings === undefined && ' · checking…'}
    {warnings === null && ' · unavailable, check DWD directly'}
    {warnings?.length === 0 && ' · none reported'}
    {warnings?.map(w => (
      <details key={w.HEADLINE + w.ONSET + w.NAME} className="mt-1 p-2 rounded bg-amber-900 text-white">
        <summary className="cursor-pointer font-semibold">{w.HEADLINE} · {w.NAME}</summary>
        <p>{formatDateTime(w.ONSET)} – {formatDateTime(w.EXPIRES)}</p>
        <p>{w.DESCRIPTION}</p>
        <p>{w.INSTRUCTION}</p>
      </details>
    ))}
  </section>
}
