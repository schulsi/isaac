import Nursery, { Milestones } from './Nursery'
import { freeSpaces } from '../gardenPlan'
import { sowingWindow } from '../sowing'
import React, { useEffect, useState } from 'react'
import { ArrowRight, Check, ChevronDown, Pencil, Plus, Sprout, X } from 'lucide-react'
import { getSeeds, getGardenBeds, getSeedBatches, createSeedBatch, changeSeedBatch } from '../services/api'
import { useSettings } from '../contexts/SettingsContext'

const stages = ['planned', 'sown', 'germinated', 'pricked', 'growing', 'hardening', 'outdoor', 'harvesting', 'finished']
const labels = ['Plan', 'Sow indoors', 'Confirm germination', 'Prick out', 'Start indoor growth', 'Start hardening', 'Plant outdoors', 'Start harvesting', 'Finish batch']
const input = 'mt-1 px-3 py-2 w-full rounded-lg bg-surface-soft text-primary border border-subtle'
const primary = 'flex items-center justify-center gap-2 rounded-lg bg-green-700 hover:bg-green-600 text-white px-3 py-2 text-sm disabled:opacity-50'
const secondary = 'flex items-center gap-1 rounded-lg bg-surface-soft hover:bg-surface-hover px-3 py-2 text-sm text-secondary'
const fmt = d => d?.split('-').reverse().join('.')
const days = (text, fallback) => Number(text?.match(/^\s*(\d{1,3})(?:\s*[-–]\s*\d+)?\s*(?:days?|Tage)?\s*$/i)?.[1]) || fallback
const failure = e => {
  const d = e.response?.data?.detail
  return Array.isArray(d) ? d.map(x => x.msg).join(' ') : d || 'Could not save changes. Please try again.'
}

function outdoorDate(start, frost) {
  const date = new Date(start + 'T12:00:00')
  const [month, day] = frost.split('/').map(Number)
  const target = new Date(date.getFullYear(), month - 1, day + 1, 12)
  if (date.getMonth() >= 9) target.setFullYear(date.getFullYear() + 1)
  date.setDate(date.getDate() + 42)
  return [date, target].map(d => [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-')).sort().pop()
}

function BatchForm({ batch, existing, action, today, frost, seeds, beds, close, saved }) {
  const { getSetting, ntfyConfigured } = useSettings()
  const next = action === 'advance' ? stages[stages.indexOf(batch.stage) + 1] : batch?.stage || 'planned'
  const outside = ['outdoor', 'harvesting'].includes(next)
  const transplant = action === 'advance' && next === 'outdoor'
  const creation = !batch
  const planning = next === 'planned' && action !== 'finish'
  const start = existing?.start_date || today
  const seed = seeds.find(s => s.id === existing?.seed_id)
  const care = existing?.care_plan
  const [form, set] = useState(() => ({
    seed_id: seed?.id || '', event_id: existing?.id, start_date: start, count: 1, location: 'Windowsill',
    planting_time: care?.planting_time || '10:00', care_time: care?.care_time || '08:00', return_time: '18:00',
    water_days: care ? care.water_days : 1, fertilize_days: care?.fertilize_days ?? null, rain_mm: null,
    germination_days: days(seed?.days_to_germination, 7), maturity_days: care?.harvest_days || days(seed?.days_to_maturity, 75),
    maturity_from: 'sown', prick_days: 14, hardening_days: 10, harvest_interval: 3, min_c: 5,
    outdoor_date: outdoorDate(start, frost), channel: care?.channel || 'default',
    ...batch, ...(transplant && batch.reserve_count ? {count: Math.min(batch.count, batch.reserve_count)} : {}), bed_id: batch?.bed_id || batch?.reservation_bed_id || null, action, when: planning && batch ? batch.start_date : today, note: '',
  }))
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const update = patch => set(old => ({ ...old, ...patch }))
  const selectedBed = beds.find(b=>b.id===Number(form.reservation_bed_id))
  const spaces = b => freeSpaces(b, transplant ? form.when : form.outdoor_date,form.bed_until,batch?.id,selectedSeed || batch || {})
  const selectedSeed = seeds.find(s => s.id === Number(form.seed_id))
  const suggestion = creation && !existing && sowingWindow(selectedSeed?.indoor_start, frost, today)
  const enabled = getSetting('notify_plant_care').split(',')
  const push = ntfyConfigured && enabled.includes('ntfy')
  const mail = !!getSetting('email_recipients').trim() && enabled.includes('email')
  const available = { default: push || mail, email: mail, ntfy: push, off: true }
  const title = creation ? 'New indoor batch' : action === 'edit' ? 'Edit batch' : action === 'finish' ? 'Finish batch' : action === 'pick' ? 'Record harvest' : labels[stages.indexOf(next)]
  const field = (key, label, type = 'number', attrs = {}) => (
    <label className="block text-xs text-secondary">{label}
      <input type={type} required className={input} value={form[key] ?? ''}
        min={type === 'number' ? 1 : undefined} {...attrs}
        onChange={e => update({ [key]: e.target.value, ...(key==='count' && form.reserve_count > Number(e.target.value) ? {reserve_count:null} : {}) })} />
    </label>
  )
  const interval = (key, label, initial, min = 1) => (
    <div className="flex items-center justify-between gap-2 text-sm">
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={form[key] != null} onChange={e => update({
          [key]: e.target.checked ? initial : null,
          ...(key === 'water_days' ? { rain_mm: null } : {}),
        })} />{label}
      </label>
      {form[key] != null && <input aria-label={label} type="number" required min={min} max={min === 1 ? 365 : 500}
        step={min} className="w-20 rounded bg-surface-soft px-2 py-1" value={form[key]} onChange={e => update({ [key]: e.target.value, ...(key==='count' && form.reserve_count > Number(e.target.value) ? {reserve_count:null} : {}) })} />}
    </div>
  )
  const submit = async e => {
    e.preventDefault()
    if (saving) return
    setSaving(true)
    setError('')
    try {
      if (creation) await createSeedBatch(form)
      else await changeSeedBatch(batch.id, form)
      saved()
    } catch (e) { setError(failure(e)) } finally { setSaving(false) }
  }
  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-3">
      <form role="dialog" aria-modal="true" aria-label={title} onSubmit={submit}
        className="w-full max-w-lg max-h-[92dvh] overflow-y-auto rounded-xl bg-surface p-5 space-y-4 text-primary">
        <header className="flex justify-between gap-2 items-center">
          <h3 className="text-lg font-semibold">{title}{batch && ` · ${batch.name} #${batch.id}`}</h3>
          <button type="button" aria-label="Close" onClick={close}><X size={18} /></button>
        </header>
        {creation && <label className="block text-sm">Seed
          <select className={input} required disabled={!!existing} value={form.seed_id} onChange={e => {
            const s = seeds.find(row => row.id === Number(e.target.value))
            update({ seed_id: e.target.value, germination_days: days(s?.days_to_germination, 7), maturity_days: days(s?.days_to_maturity, 75) })
          }}>
            <option value="">Select a seed…</option>
            {seeds.map(s => <option key={s.id} value={s.id}>{s.name} {s.variety}</option>)}
          </select>
          {!seeds.length && <span className="text-amber-400">Add a seed under Garden → Seeds first.</span>}
        </label>}
        {creation && (selectedSeed?.indoor_start || selectedSeed?.optimal_germ_temp) &&
          <div className="rounded-lg bg-surface-soft p-3 text-sm space-y-1">
            {selectedSeed.indoor_start && <p>{selectedSeed.indoor_start}</p>}
            {selectedSeed.optimal_germ_temp && <p>Germination · {selectedSeed.optimal_germ_temp}</p>}
            {suggestion && <>
              <p>Sow indoors · {fmt(suggestion.start)}{suggestion.start !== suggestion.end && ' – ' + fmt(suggestion.end)}</p>
              <p>Earliest target after last frost · {fmt(suggestion.outdoor_date)}. Check the forecast before planting.</p>
              <button type="button" className={primary}
                onClick={() => update({ start_date: suggestion.start_date, outdoor_date: suggestion.outdoor_date })}>
                Use suggested dates
              </button>
            </>}
          </div>}
        {action === 'finish' ? <p className="text-sm text-secondary">End reminders, archive the linked plant and release occupied bed spaces. Journal entries and batch history stay available.</p> : <>
          <div className="grid grid-cols-2 gap-3">
            {(action !== 'edit' || planning) && field(creation ? 'start_date' : 'when', planning ? 'Planned sowing date' : 'Actual date', 'date', planning ? {} : { max: today })}
            {(planning || (action === 'advance' && next !== 'harvesting')) && field('count', planning ? 'Seeds planned' : next === 'germinated' ? 'Seeds germinated' : transplant ? 'Plants to move' : 'Current count', 'number', { max: planning ? 10000 : batch?.count })}
            {!outside && field('location', 'Location', 'text', { maxLength: 150 })}
            {planning && field('planting_time', 'Sowing reminder', 'time')}
          </div>
          {action === 'advance' && batch.target && batch.target > today && <p className="text-sm text-amber-300">
            Suggested date: {fmt(batch.target)}. Confirm now only if you already completed this step.
          </p>}
          {!outside && <div className="border border-subtle p-3 rounded-xl space-y-2">
          <label className="text-sm block">Reserve outdoor space
            <select className={input} value={form.reservation_bed_id || ''} onChange={e=>update({
              reservation_bed_id:Number(e.target.value)||null, reserve_count:null,
            })}>
              <option value="">No reservation</option>
              {beds.map(b=><option key={b.id} value={b.id}>{b.name} · {spaces(b)} free</option>)}
            </select>
          </label>
          {selectedBed && <>
            <label className="block text-xs text-secondary">Places to reserve (blank = all surviving plants)
              <input className={input} type="number" min="1" max={form.count} placeholder={String(form.count)}
                value={form.reserve_count ?? ''} onChange={e=>update({reserve_count:Number(e.target.value)||null})}/>
            </label>
            <p className="text-xs text-muted">From {fmt(form.outdoor_date)} · Move reserved cells in Layout. A smaller batch releases surplus cells.</p>
          </>}
        </div>}
        {transplant && <label className="block text-sm">Target bed
            <select className={input} required value={form.bed_id || ''} onChange={e => update({ bed_id: e.target.value })}>
              <option value="">Select a bed…</option>
              {beds.map(b => <option key={b.id} value={b.id}>{b.name} · {spaces(b)} free</option>)}
            </select>
            <span className="text-xs text-muted">Reserved cells are used first in the same bed. Only the selected count continues.</span>
            {!beds.length && <span className="block text-amber-400">Create a bed in Garden → Layout first.</span>}
          </label>}
          {batch?.advice && <p className="rounded-lg bg-amber-500/10 p-3 text-sm text-amber-300">{batch.advice}</p>}
          <div className="rounded-lg border border-subtle p-3 space-y-3">
            <h4 className="text-sm font-semibold">Care for this stage</h4>
            <div className="grid grid-cols-2 gap-3">
              {field('care_time', 'Morning check', 'time')}
              {field('return_time', 'Evening / bring inside', 'time')}
            </div>
            {interval('water_days', 'Check water every X days', 1)}
            {outside && form.water_days != null && interval('rain_mm', 'Skip water check after X mm', 5, 0.1)}
            {interval('fertilize_days', 'Fertilize every X days', 14)}
            <label className="block text-xs text-secondary">Reminders
              <select className={input} value={form.channel} onChange={e => update({ channel: e.target.value })}>
                <option value="default">All enabled Plant Care channels</option>
                <option value="ntfy">ntfy only</option><option value="email">Email only</option><option value="off">Off</option>
              </select>
            </label>
            {!available[form.channel] && <p className="text-xs text-amber-400">Configure a destination and enable it in Settings → Notification Categories → Plant Care Tasks.</p>}
            <p className="text-xs text-muted">Shared notifications include the crop and location. Indoor care ignores rain.</p>
          </div>
          {(selectedBed || outside) && <label className="block text-sm">Last day in bed (optional)
            <input className={input} type="date" value={form.bed_until || ''} onChange={e=>update({bed_until:e.target.value || null})}/>
            <span className="text-xs text-muted">Leave blank until finished. This date controls space only. Finish the batch to end care.</span>
          </label>}
          <details open={creation || transplant}>
            <summary className="cursor-pointer text-sm font-medium">Timing & weather</summary>
            <p className="text-xs text-muted my-2">Editable estimates. Last frost: {frost.split('/').reverse().join('.')}.
              {selectedSeed && ` Seed data: germination ${selectedSeed.days_to_germination || 'unknown'}, maturity ${selectedSeed.days_to_maturity || 'unknown'}.`}</p>
            <div className="grid grid-cols-2 gap-3">
              {field('outdoor_date', 'Target outdoor date', 'date')}
              {field('min_c', 'Minimum temperature (°C)', 'number', { min: -30, max: 45, step: 0.5 })}
              {field('germination_days', 'Germination (days)')}
              {field('prick_days', 'Days after germination to prick out')}
              {field('hardening_days', 'Hardening (days)')}
              {field('maturity_days', 'Days to maturity')}
              <label className="text-xs text-secondary">Count maturity from
                <select className={input} value={form.maturity_from} onChange={e => update({ maturity_from: e.target.value })}>
                  <option value="sown">Sowing</option><option value="outdoor">Transplanting</option>
                </select>
              </label>
              {field('harvest_interval', 'Harvest checks (days)')}
            </div>
          </details>
          {!outside && <Milestones batch={{...form, sensitive:batch?.sensitive ?? selectedSeed?.frost_sensitive, start_date:creation?form.start_date:planning?form.when:form.start_date}} frost={frost}/>}
        </>}
        {!creation && action !== 'edit' && field('note', 'Journal note (optional)', 'text', { required: false, maxLength: 1000 })}
        {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" className={secondary} onClick={close}>Cancel</button>
          <button className={primary} disabled={saving}><Check size={16} />{saving ? 'Saving…' : creation ? 'Plan batch' : action === 'edit' ? 'Save changes' : title}</button>
        </div>
      </form>
    </div>
  )
}

export default function SeedBatches({ existing, clearExisting }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [modal, setModal] = useState(existing ? { action: 'create', existing } : null)
  const [archive, setArchive] = useState(false)
  const load = async () => {
    try {
      setError('')
      const [result, seeds, beds] = await Promise.all([getSeedBatches(), getSeeds({ limit: 500 }), getGardenBeds()])
      setData({ ...result.data, seeds: seeds.data, beds: beds.data })
    } catch (e) { setError(e.response?.data?.detail || 'Could not load seed batches.') }
  }
  useEffect(() => { load() }, [])
  const close = () => { setModal(null); clearExisting() }
  if (error) return <div role="alert">{error} <button className={secondary} onClick={load}>Reload</button></div>
  if (!data) return <p className="text-muted">Loading batches…</p>
  const visible = data.batches.filter(b => (b.stage === 'finished') === archive)
  return (
    <div className="space-y-4">
      <header className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h2 className="font-semibold text-lg">Indoor starts</h2>
          <p className="text-sm text-muted">Confirm each step when it happens. Isaac adjusts the dates and records it in the journal.</p>
        </div>
        <button className={primary} onClick={() => setModal({ action: 'create' })}><Plus size={16}/>New batch</button>
      </header>
      <div className="flex gap-2 items-center text-sm flex-wrap">
        {['Active', 'Finished'].map((name, i) => <button key={name} onClick={() => setArchive(!!i)} className={archive === !!i ? primary : secondary}>{name}</button>)}
        <span className="ml-auto text-muted">Last frost · {data.last_frost.split('/').reverse().join('.')}{data.low != null && `  ·  DWD low (48 h) ${data.low} °C`}</span>
      </div>
      {!archive && <Nursery batches={visible} frost={data.last_frost} today={data.today} edit={batch=>setModal({batch, action:'edit'})}/>}
      {!visible.length && <div className="rounded-xl border border-dashed border-subtle p-8 text-center text-secondary">
        <Sprout className="mx-auto mb-2 text-green-400" />{archive ? 'No finished batches.' : 'Plan a new batch or select Track batch on an indoor start in Planner.'}
      </div>}
      <div className="grid gap-4 lg:grid-cols-2 items-start">
        {visible.map(b => {
          const index = stages.indexOf(b.stage)
          const pick = b.stage === 'harvesting'
          return <article key={b.id} className="rounded-xl bg-surface border border-subtle p-4 space-y-3">
            <div className="flex items-start gap-2 justify-between">
              <div>
                <h3 className="font-semibold">{b.name} {b.variety} <span className="text-muted">#{b.id}</span></h3>
                <p className="text-sm text-secondary">{b.count} · {b.location} · {fmt(b.since)}</p>
              </div>
              {!archive && <button className={secondary} onClick={() => setModal({ batch: b, action: 'edit' })}><Pencil size={14}/>Edit</button>}
            </div>
            {b.reservation_bed_id && <p className="text-sm text-sky-500">Reserved · {data.beds.find(bed=>bed.id===b.reservation_bed_id)?.name} × {b.reserve_count || b.count} from {fmt(b.outdoor_date)}</p>}
            {!archive && <details><summary className="cursor-pointer text-sm text-secondary">Growing plan</summary><Milestones batch={b} frost={data.last_frost}/></details>}
            <div className="flex gap-1" aria-hidden="true">
              {stages.map((s, i) => <div key={s} className={`h-1 rounded-full flex-1 ${i <= index ? 'bg-green-500' : 'bg-surface-hover'}`} />)}
            </div>
            <div className="flex items-center gap-2 flex-wrap text-sm">
              <span className="font-medium text-green-400">{b.label}</span>
              {b.sown_count && <span>Sown {b.sown_count}</span>}
              {b.germinated_count && <span>Germinated {b.germinated_count}</span>}
              {b.planted_count && <span>Outdoors {b.planted_count}</span>}
            </div>
            {!archive && <>
              <div className="rounded-lg bg-surface-soft p-3 text-sm space-y-1">
                <p className="font-medium">{b.prompt} · {fmt(b.target)}</p>
                {b.advice && <p className="text-amber-300">{b.advice}</p>}
                <p className="text-xs text-muted">{b.channel === 'off' ? 'Reminders off' : [
                  b.stage === 'planned' ? `Sow at ${b.planting_time}` : b.care_time,
                  b.water_days && `Water every ${b.water_days}d`, b.fertilize_days && `Feed every ${b.fertilize_days}d`,
                  b.stage === 'hardening' && `Inside at ${b.return_time}`, b.rain_mm && `Skip at ${b.rain_mm} mm`,
                ].filter(Boolean).join(' · ')}</p>
              </div>
              <div className="flex gap-2 flex-wrap">
                <button className={primary} onClick={() => setModal({ batch: b, action: pick ? 'pick' : 'advance' })}>
                  {pick ? 'Record harvest' : labels[index + 1]}<ArrowRight size={16}/>
                </button>
                <button className={secondary} onClick={() => setModal({ batch: b, action: 'finish' })}>Finish batch</button>
              </div>
            </>}
            {b.history.length > 0 && <details className="text-sm">
              <summary className="flex items-center gap-1 cursor-pointer text-muted"><ChevronDown size={16}/>History ({b.history.length})</summary>
              {b.history.map((entry, i) => <div key={i} className="mt-2 border-l-2 border-green-600 pl-2 break-words">
                {fmt(entry.date)} · {entry.label} · {entry.count} · {entry.location}
                {entry.note && <p className="text-secondary">{entry.note}</p>}
              </div>)}
            </details>}
          </article>
        })}
      </div>
      {modal && <BatchForm {...modal} today={data.today} frost={data.last_frost} seeds={data.seeds} beds={data.beds}
        close={close} saved={() => { close(); setArchive(modal.action === 'finish'); load() }} />}
    </div>
  )
}
