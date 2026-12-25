import React from 'react'
import { Bell } from 'lucide-react'
import { useSettings } from '../contexts/SettingsContext'

const input = 'mt-1 w-full bg-surface-soft text-primary px-2 py-2 rounded'
const defaults = {
  planting_time: '10:00', remind_planting: true, care_time: '08:00',
  water_days: 1, rain_mm: null, fertilize_days: null, harvest_days: null, channel: 'default',
}

function after(date, days) {
  if (!date || !days) return ''
  const d = new Date(date + 'T12:00:00')
  d.setDate(d.getDate() + Number(days))
  return d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

export function CareSummary({ plan, date }) {
  if (!plan) return null
  return (
    <div className="text-xs text-green-400 mt-1">
      <Bell className="inline w-3 h-3 mr-1" />
      {[
        plan.remind_planting && plan.planting_time,
        plan.water_days && `Water every ${plan.water_days}d`,
        plan.fertilize_days && `Feed every ${plan.fertilize_days}d`,
        plan.harvest_days && `Harvest ~${after(date, plan.harvest_days)}`,
      ].filter(Boolean).join(' · ')}
    </div>
  )
}

export default function GardenCare({ plan, onChange, date, seed, indoor = false }) {
  const { getSetting, ntfyConfigured } = useSettings()
  const enabled = getSetting('notify_plant_care', '').split(',')
  const push = enabled.includes('ntfy') && ntfyConfigured
  const email = enabled.includes('email') && !!getSetting('email_recipients').trim()
  const available = { ntfy: push, email, default: push || email }
  const maturity = seed?.days_to_maturity
  const estimate = Number(maturity?.match(/^\s*(\d{1,3})(?:\s*[-–]\s*\d+)?\s*(?:days?|Tage)?\s*$/i)?.[1]) || ''
  const change = patch => onChange({ ...plan, ...patch })

  const option = (key, label, initial, unit, max = 365) => (
    <div className="flex items-center justify-between gap-2">
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={plan[key] != null} onChange={e => change({
          [key]: e.target.checked ? initial : null,
          ...(key === 'water_days' && !e.target.checked ? { rain_mm: null } : {}),
        })} />
        {label}
      </label>
      {plan[key] != null && (
        <label className="flex items-center gap-2 shrink-0">
          <input type="number" aria-label={label + ' ' + unit} className="w-16 px-2 py-1 bg-surface-soft rounded"
            required min={key === 'rain_mm' ? 0.1 : 1} step={key === 'rain_mm' ? 0.1 : 1} max={max}
            value={plan[key]} onChange={e => change({ [key]: e.target.value || '' })} />
          {unit}
        </label>
      )}
    </div>
  )

  return (
    <section className="rounded-lg border border-subtle p-3 space-y-3 text-sm text-secondary">
      <label className="flex items-center gap-2 font-medium text-primary">
        <Bell className="w-4 h-4 text-green-400" /> Planting & care reminders
        <input type="checkbox" className="ml-auto" checked={!!plan}
          onChange={e => onChange(e.target.checked ? { ...defaults } : null)} />
      </label>
      {plan && <>
        <div className="grid grid-cols-2 gap-3">
          <label>Planting time
            <input type="time" required className={input} value={plan.planting_time}
              onChange={e => change({ planting_time: e.target.value })} />
          </label>
          <label>Care time
            <input type="time" required className={input} value={plan.care_time}
              onChange={e => change({ care_time: e.target.value })} />
          </label>
        </div>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={plan.remind_planting} onChange={e => change({ remind_planting: e.target.checked })} />
          Remind me at planting time
        </label>
        {option('water_days', 'Check water every', 1, 'days')}
        {plan.water_days != null && !indoor && option('rain_mm', 'Skip watering after', 5, 'mm', 500)}
        {plan.rain_mm != null && <p className="text-xs text-muted">Uses station rainfall since the last scheduled check, or today’s DWD estimate if unavailable. No data keeps the reminder active.</p>}
        {option('fertilize_days', 'Fertilize every', 14, 'days')}
        {option('harvest_days', 'Check harvest after', estimate, 'days', 3650)}
        {maturity && <p className="text-xs text-muted">Seed maturity: {maturity}</p>}
        {date && (
          <div className="text-xs text-green-400 space-y-1">
            {[['water_days', 'First water check'], ['fertilize_days', 'First fertilizer reminder'], ['harvest_days', 'Estimated harvest']].map(([key, label]) =>
              plan[key] && (key === 'harvest_days' || !plan.harvest_days || +plan[key] < +plan.harvest_days)
                ? <div key={key}>{label} · {after(date, plan[key])} · {plan.care_time}</div> : null)}
            {plan.harvest_days && <div>Recurring care stops on the estimated harvest date.</div>}
          </div>
        )}
        <label className="block">Send via
          <select className={input} value={plan.channel} onChange={e => change({ channel: e.target.value })}>
            <option value="default">All enabled Plant Care channels</option>
            <option value="ntfy">ntfy only</option>
            <option value="email">Email only</option>
          </select>
        </label>
        <p className="text-xs text-muted">Shared with the configured topic subscribers or email recipients. Manage channels in Settings → Notification Categories → Plant Care Tasks.</p>
        {!available[plan.channel] && <p role="alert" className="text-xs text-amber-400">No destination available. Enable the channel and configure its topic or recipients to receive reminders.</p>}
      </>}
    </section>
  )
}
