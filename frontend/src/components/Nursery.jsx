import React, { useState } from 'react'
import { day, fmt, iso, timeline, peakDemand } from '../gardenPlan'

const milestones = ['Sow', 'Germinate', 'Prick out', 'Grow', 'Harden', 'Plant out', 'Harvest']
const phases = [
  [0, 1, 'bg-amber-500', 'Germinating'],
  [1, 4, 'bg-emerald-600', 'Indoors'],
  [4, 5, 'bg-sky-600', 'Hardening'],
  [5, 6, 'bg-lime-600', 'Outdoors'],
]
const stamp = (date) => fmt(date).slice(0, 5)

export function Milestones({ batch, frost }) {
  const dates = timeline(batch, frost)
  if (!dates.length) return null
  return (
    <div className="space-y-2 bg-surface-soft rounded-xl p-3">
      <p className="text-sm font-semibold">Growing plan</p>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        {dates.map((date, i) => (
          <div key={i} className="border-l-2 border-emerald-500 pl-2">
            <p className="text-xs text-muted">{milestones[i]}</p>
            <p className="text-sm tabular-nums">{fmt(date)}</p>
          </div>
        ))}
      </div>
      {batch.outdoor_date < dates[5] && (
        <p className="text-xs text-amber-500">
          Growth, hardening or frost pushes the estimate past your outdoor target. Review the date and reservation.
        </p>
      )}
    </div>
  )
}

export default function Nursery({ batches, frost, today, edit }) {
  const plans = batches
    .map((b) => ({ b, dates: timeline(b, frost) }))
    .filter((p) => p.dates.length)
    .sort((a, b) => a.dates[0].localeCompare(b.dates[0]))
  const [offset, setOffset] = useState(0)
  if (!plans.length) return null
  const year = Number(today.slice(0, 4))
  const next = plans.find((p) => p.dates[5] >= today)
  const baseYear = Number((next?.dates[0] || today).slice(0, 4))
  const view = baseYear + offset
  const start = day(view + '-01-01'),
    days = day(view + 1 + '-01-01') - start
  const pct = (date) => Math.min(100, Math.max(0, (100 * (day(date) - start)) / days))
  const [month, dom] = frost.split('/').map(Number)
  const last = iso(Date.UTC(view, (month || 5) - 1, dom || 15) / 86400000)
  const visible = plans.filter((p) => day(p.dates[0]) < start + days && day(p.dates[6]) >= start)
  const demand = peakDemand(visible, view)
  return (
    <section className="bg-surface rounded-xl border border-subtle p-4 space-y-3">
      <header className="flex items-center gap-3 flex-wrap">
        <h3 className="font-semibold mr-auto">Nursery calendar</h3>
        <button onClick={() => setOffset(year - baseYear)} className="text-xs text-secondary">
          This year
        </button>
        <button aria-label="Previous year" onClick={() => setOffset(offset - 1)}>
          ←
        </button>
        <strong>{view}</strong>
        <button aria-label="Next year" onClick={() => setOffset(offset + 1)}>
          →
        </button>
      </header>
      <div className="flex flex-wrap gap-3 text-xs text-secondary">
        {phases.map(([, , color, name]) => (
          <span key={name}>
            <span className={'inline-block w-2 h-2 rounded-full mr-1 ' + color} />
            {name}
          </span>
        ))}
        <span className="text-sky-500">┆Last frost {stamp(last)}</span>
      </div>
      <div className="overflow-auto">
        <div className="min-w-[700px]">
          <div className="ml-40 grid grid-cols-12 text-xs text-muted">
            {'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ').map((m) => (
              <span key={m}>{m}</span>
            ))}
          </div>
          {visible.map(({ b, dates }) => (
            <button
              type="button"
              key={b.id}
              onClick={() => edit(b)}
              className="flex items-center text-left w-full py-2 hover:bg-surface-soft border-b border-subtle"
            >
              <span className="w-40 pr-2 truncate text-sm">
                {b.name} #{b.id}
                <span className="block text-xs text-muted">
                  {b.count} · {stamp(dates[0])} → {stamp(dates[5])}
                </span>
              </span>
              <span
                className="block relative flex-1 h-8 rounded bg-surface-soft"
                style={{
                  backgroundImage: 'linear-gradient(90deg,#84998844 1px,transparent 1px)',
                  backgroundSize: '8.33333% 100%',
                }}
              >
                {phases.map(
                  ([a, z, color, name]) =>
                    pct(dates[z]) > pct(dates[a]) && (
                      <span
                        key={name}
                        title={name + ' · ' + fmt(dates[a]) + ' – ' + fmt(dates[z])}
                        className={'absolute top-2 h-4 rounded-sm ' + color}
                        style={{ left: pct(dates[a]) + '%', width: pct(dates[z]) - pct(dates[a]) + '%' }}
                      />
                    ),
                )}
                <span
                  className="absolute inset-y-0 border-l-2 border-dashed border-sky-400"
                  style={{ left: pct(last) + '%' }}
                />
                {view === year && (
                  <span
                    className="absolute inset-y-0 border-l-2 border-red-500"
                    title="Today"
                    style={{ left: pct(today) + '%' }}
                  />
                )}
              </span>
            </button>
          ))}
        </div>
      </div>
      {!visible.length && <p className="text-muted text-sm">No batches scheduled this year.</p>}
      <p className="text-xs text-muted">
        Estimates through first harvest. Select a row to edit. Red line marks today.
      </p>
      {demand.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold">Peak indoor places · {view}</h4>
          <div className="grid gap-2 sm:grid-cols-2 mt-2">
            {demand.map(({ location, peak, date }) => (
              <div key={location} className="rounded-lg bg-surface-soft p-3 text-sm">
                <span className="text-emerald-500 font-semibold">{peak}</span> · {location}
                <span className="float-right text-muted">{fmt(date)}</span>
              </div>
            ))}
          </div>
          <p className="text-xs text-muted mt-2">
            Current counts from sowing through hardening, assuming one place per plant at its listed location.
          </p>
        </div>
      )}
    </section>
  )
}
