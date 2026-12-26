import React, { useState } from 'react'
import { Search, Sprout } from 'lucide-react'
import { getPermapeople } from '../services/api'

const labels = {
  name: 'Name', latin_name: 'Botanical name', variety: 'Variety', grow_zones: 'USDA zones',
  frost_sensitive: 'Frost sensitive', sun_requirement: 'Sun', water_requirement: 'Water', moisture_preference: 'Soil moisture',
  soil_requirements: 'Soil', plant_spacing: 'Plant spacing',
}
export const seedFields = {
  days_to_germination: 'Days to germination', days_to_maturity: 'Days to maturity',
  optimal_germ_temp: 'Germination temperature', indoor_start: 'Indoor start / transplanting',
  sow_months: 'Sowing months', harvest_months: 'Harvest months',
  planting_depth: 'Sowing depth', spacing: 'Plant spacing', row_spacing: 'Row spacing',
  soil_type: 'Soil', ph_range: 'Soil pH', growing_notes: 'Growing notes',
}
const button = 'rounded-lg bg-green-700 hover:bg-green-600 text-white px-3 py-2 disabled:opacity-50'
const show = value => typeof value === 'boolean' ? (value ? 'Yes' : 'No') : String(value).replaceAll('_', ' ')
const empty = value => value == null || value === ''

export default function Permapeople({ seed = false, values, setValues }) {
  const [query, setQuery] = useState(values?.latin_name || values?.name || '')
  const [busy, setBusy] = useState(false)
  const [results, setResults] = useState([])
  const [selected, select] = useState(null)
  const [before, snapshot] = useState({})
  const [checked, check] = useState({})
  const [message, notify] = useState('')
  const [companions, setCompanions] = useState(null)
  // Add Seed uses native form controls. The other editors use React state.
  const read = form => values ?? {
    ...Object.fromEntries(new FormData(form)),
    frost_sensitive: form.elements.namedItem('frost_sensitive').checked,
  }

  async function search(id) {
    if (busy || (!id && query.trim().length < 2)) return
    setBusy(true)
    notify('')
    if (!id) { setResults([]); select(null) }
    try {
      const { data } = await getPermapeople(seed, id ? { companions: id } : { q: query.trim() })
      if (id) setCompanions(data)
      else {
        setResults(data)
        if (!data.length) notify('No matches. Try an English or botanical name.')
      }
    } catch (error) {
      const detail = error.response?.data?.detail
      notify(typeof detail === 'string' ? detail : 'Search failed. You can still enter data manually.')
    } finally { setBusy(false) }
  }

  function preview(item, form) {
    const current = read(form)
    snapshot(current)
    check(Object.fromEntries(Object.keys(item.fields).map(key => [key, empty(current[key])])))
    select(item)
    setCompanions(null)
    notify('')
  }

  function apply(form) {
    const current = read(form)
    const patch = Object.fromEntries(Object.entries(selected.fields).filter(([key]) => checked[key]))
    if (Object.keys(patch).some(key => before[key] !== current[key])) {
      notify('A field changed. Reopen this result to review your edits.')
      return
    }
    const credit = 'Adapted from Permapeople.org · CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/) · ' + selected.url
    const notes = current.notes || ''
    if (!notes.includes(credit)) patch.notes = [notes, credit].filter(Boolean).join('\n')
    if (patch.notes?.length > 5000) {
      notify('Please shorten your notes to leave room for the source link.')
      return
    }
    if (setValues) setValues(old => ({ ...old, ...patch }))
    else for (const [key, value] of Object.entries(patch)) {
      const field = form.elements.namedItem(key)
      if (field.type === 'checkbox') field.checked = value
      else field.value = value
    }
    setResults([])
    select(null)
    notify('Fields added. Review the details below and save to keep them in Isaac.')
  }

  return <details className="rounded-xl border border-subtle bg-surface-soft p-3 text-sm text-primary">
    <summary className="cursor-pointer font-medium"><Sprout className="inline mx-1 text-green-500" size={18}/> Look up on Permapeople</summary>
    <p className="text-xs text-muted my-2">Search by common or botanical name. Only your query is sent to Permapeople when you search.</p>
    <div className="flex gap-2">
      <input placeholder="Tomate, tomato, Solanum…" aria-label="Permapeople search" maxLength={100}
        className="min-w-0 flex-1 rounded-lg bg-surface p-2 border border-subtle" value={query} disabled={busy}
        onChange={e => { setQuery(e.target.value); setResults([]); select(null); notify('') }}
        onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); search() } }}/>
      <button type="button" className={button} disabled={busy || query.trim().length < 2} onClick={() => search()}>
        <Search className="inline mr-1" size={15}/>Search
      </button>
    </div>
    {!selected && results.length > 0 && <div className="mt-2 max-h-56 overflow-y-auto divide-y divide-subtle">
      {results.map(item => <button type="button" key={item.id} className="text-left w-full p-2 hover:bg-surface-hover"
        onClick={e => preview(item, e.currentTarget.form)}>
        {item.german && item.german !== item.name ? item.german + ' · ' : ''}{item.name}
        <span className="block italic text-xs text-muted">{item.fields.latin_name}</span>
      </button>)}
    </div>}
    {selected && <div className="mt-3 space-y-2">
      <button type="button" className="underline" disabled={busy} onClick={() => { select(null); notify('') }}>← Results</button>
      <p className="font-semibold">{selected.name} · <a className="underline" href={selected.url} target="_blank" rel="noreferrer">Permapeople.org</a></p>
      <p className="text-xs text-secondary">Only empty fields are selected. Check a replacement explicitly. The source will be added to Notes.</p>
      {Object.entries(selected.fields).map(([key, value]) => <label key={key} className="flex gap-2 items-start py-1">
        <input type="checkbox" className="mt-1" checked={checked[key]} onChange={e => check({ ...checked, [key]: e.target.checked })}/>
        <span className="break-words min-w-0"><span className="block text-xs text-muted">{labels[key] || seedFields[key]}</span>
          {!empty(before[key]) && <span className="text-muted">{show(before[key])} → </span>}{show(value)}</span>
      </label>)}
      {companions === null
        ? <button type="button" className="underline" disabled={busy} onClick={() => search(selected.id)}>Show companion plants</button>
        : <p>Companions · {companions.map(c => c.german || c.name).join(', ') || 'None listed'}</p>}
      <div><button type="button" className={button} disabled={busy || !Object.values(checked).some(Boolean)}
        onClick={e => apply(e.currentTarget.form)}>Apply selected fields</button></div>
    </div>}
    <p role="status" className="mt-2 text-sm">{busy ? 'Searching…' : message}</p>
    <p className="text-xs text-muted mt-2">Data from <a className="underline" href="https://permapeople.org" target="_blank" rel="noreferrer">Permapeople.org</a> · <a className="underline" href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noreferrer">CC BY-SA 4.0</a></p>
  </details>
}
