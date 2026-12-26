import React, { useEffect, useState } from 'react'
import { getSeedBatches } from '../services/api'
import { day, iso, fmt, freeSpaces, rowBed } from '../gardenPlan'

const input = 'block w-full bg-surface-soft text-primary px-3 py-2 rounded'

export default function BatchReservation({ bed, cell, reserve, saving, cancel }) {
  const [batches, setBatches] = useState(null)
  const [failed, setFailed] = useState(false)
  const [batch, setBatch] = useState(null)
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [count, setCount] = useState(1)

  useEffect(() => {
    getSeedBatches().then(({ data }) => setBatches(data.batches.filter(b =>
      !b.reservation_bed_id && !['outdoor', 'harvesting', 'finished'].includes(b.stage)
    ))).catch(() => setFailed(true))
  }, [])

  const capacity = freeSpaces(bed, start, end, null, batch || {}, cell)
  const blocked = cell && !capacity

  function submit(e) {
    e.preventDefault()
    if (!batch || blocked || saving) return
    reserve(batch.id, {
      ...batch, action: 'edit', when: batch.start_date, reservation_bed_id: bed.id,
      reserve_count: Number(count), outdoor_date: start, bed_until: end || null, first_cell: cell,
    })
  }

  return <form className="space-y-3 text-sm text-secondary" onSubmit={submit}>
    {failed ? <p role="alert">Could not load batches. Close and try again.</p>
      : !batches ? <p>Loading batches…</p>
      : !batches.length ? <p>No unreserved indoor batches. Create one or edit an existing reservation in Batches.</p>
      : <label className="block">Indoor batch
        <select required className={input} value={batch?.id || ''} onChange={e => {
          const selected = batches.find(b => b.id === Number(e.target.value))
          setBatch(selected)
          setStart(selected.outdoor_date)
          setCount(selected.count)
          setEnd('')
        }}>
          <option value="" disabled>Choose a batch</option>
          {batches.map(b => <option key={b.id} value={b.id}>
            #{b.id} · {b.name} {b.variety} × {b.count} · {b.location} · {fmt(b.start_date)}
          </option>)}
        </select>
      </label>}
    {batch && <>
      <label className="block">Planned outdoor date
        <input required type="date" className={input} min={iso(day(batch.sown_on || batch.start_date) + 1)}
          value={start} onChange={e => setStart(e.target.value)} />
      </label>
      <label className="block">Last day in bed (optional)
        <input type="date" className={input} min={start} value={end} onChange={e => setEnd(e.target.value)} />
      </label>
      <p>Plant spacing · {batch.spacing || 'Bed grid'}
        {rowBed(bed) && ' · Rows: ' + (batch.row_spacing || bed.layout_cm.row + ' cm')}</p>
      <label className="block">Places in {bed.name} · {capacity} free
        <input required type="number" className={input} min={1} max={Math.min(batch.count, capacity)}
          value={count} onChange={e => setCount(e.target.value)} />
      </label>
      {blocked && <p role="alert">This cell is occupied or too close to another planting. Change dates or choose another cell.</p>}
      <p>This updates the batch’s outdoor date. Confirm transplanting later in Batches.</p>
    </>}
    <div className="flex gap-2">
      <button disabled={!batch || saving || blocked || !capacity} className="flex-1 rounded bg-green-700 text-white p-2 disabled:opacity-50">Reserve places</button>
      <button type="button" disabled={saving} onClick={cancel}>Cancel</button>
    </div>
  </form>
}
