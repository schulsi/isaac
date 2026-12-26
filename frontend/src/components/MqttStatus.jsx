import React, { useEffect, useState } from 'react'
import { Radio, ChevronDown, ChevronRight } from 'lucide-react'
import { getMqttStatus } from '../services/api'

const formatTime = time => new Date(time).toLocaleString()

export default function MqttStatus() {
  const [open, setOpen] = useState(false)
  const [status, setStatus] = useState(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    if (!open) return
    let stopped = false
    let timer
    async function refresh() {
      try {
        const { data } = await getMqttStatus()
        if (!stopped) { setStatus(data); setError(false) }
      } catch {
        if (!stopped) setError(true)
      } finally {
        if (!stopped) timer = setTimeout(refresh, 5000)
      }
    }
    refresh()
    return () => { stopped = true; clearTimeout(timer) }
  }, [open])

  return <section className="bg-surface rounded-xl p-4 sm:p-6">
    <button type="button" className="flex items-center gap-2 text-lg font-semibold w-full"
      aria-expanded={open} onClick={() => setOpen(!open)}>
      {open ? <ChevronDown size={20}/> : <ChevronRight size={20}/>}
      <Radio size={20} className="text-sky-400"/> MQTT sensors
    </button>
    {open && <div className="mt-4 text-sm space-y-3">
      {error ? <p role="alert">Could not load MQTT status. Retrying…</p> : !status ? <p>Loading…</p> : <>
        <div className="flex items-center flex-wrap gap-3">
          <span className={'rounded-full px-3 py-1 capitalize ' + (status.state === 'connected'
            ? 'bg-green-600/15 text-green-500' : 'bg-surface-soft text-secondary')}>{status.state}</span>
          {status.state !== 'disabled' && <span>{status.tls ? 'TLS' : 'Plain TCP'} · {status.received} messages since startup</span>}
        </div>
        <p className="text-secondary">Configure MQTT_HOST, MQTT_PORT and MQTT_TOPICS in the server’s .env file and restart the backend. Isaac subscribes with read-only access.</p>
        {status.filters.length > 0 && <p className="break-all">Subscriptions · <code>{status.filters.join(', ')}</code></p>}
        {status.weather_topic
          ? <p className="break-words">Weather station · <code>{status.weather_topic}</code> · {status.last_weather ? 'Last saved ' + formatTime(status.last_weather) : 'No live reading saved this session'}</p>
          : <p className="text-muted">Monitor only. Set MQTT_WEATHER_TOPIC to an exact topic to save weather readings.</p>}
        {status.state === 'connected' && !status.topics.length && <p>Waiting for the first message…</p>}
        {status.topics.length > 0 && <>
          <p className="text-xs text-muted">Latest payload per topic · Up to 32 topics · Updates every 5 seconds</p>
          <div className="space-y-2 max-h-96 overflow-auto">
            {status.topics.map(item => <article key={item.topic} className="bg-surface-soft p-3 rounded-lg">
              <div className="flex flex-wrap gap-2 justify-between">
                <code className="font-semibold break-all">{item.topic}</code>
                <span className="text-xs text-muted">{item.retained && 'Retained · '}{formatTime(item.time)}</span>
              </div>
              <pre className="mt-1 whitespace-pre-wrap break-all text-secondary">{item.preview}</pre>
              {item.error && <p className="text-amber-500">{item.error}</p>}
            </article>)}
          </div>
        </>}
      </>}
    </div>}
  </section>
}
