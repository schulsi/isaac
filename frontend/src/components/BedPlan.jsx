import React, { useState } from 'react'
import { Pencil, Plus, Trash2 } from 'lucide-react'
import { fmt, label, intersects, placementAdvice, rowBed, spacingMask } from '../gardenPlan'
import { CareSummary } from './GardenCare'

const chip = 'px-3 py-2 rounded-lg text-sm bg-surface-soft hover:bg-surface-hover'
const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const verticalRows = (bed) => rowBed(bed) && bed.layout_cm.row_direction === 'vertical'
const fit = (size, step) => Math.max(1, Math.floor(Math.round(size * 100) / Math.round(step * 100)))
const cellsAt = (bed, date) => bed.plantings.filter((p) => intersects(p, date, date))

export function GardenMap({ beds, selected, select, date, position }) {
  const [drag, setDrag] = useState(null)
  const width = Math.max(400, ...beds.map((b) => b.x_position + b.layout_cm.width)) + 150
  const height = Math.max(250, ...beds.map((b) => b.y_position + b.layout_cm.length)) + 150
  const scale = Math.min(1.6, Math.max(0.18, 850 / width))
  function move(e) {
    if (!drag) return
    const x = drag.bed.x_position + (e.clientX - drag.startX) / scale
    const y = drag.bed.y_position + (e.clientY - drag.startY) / scale
    const snap = (n) => Math.max(0, Math.round(n / 5) * 5)
    setDrag({ ...drag, x: snap(x), y: snap(y) })
  }
  return (
    <section className="rounded-xl border border-subtle bg-surface p-4 space-y-3">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <h3 className="font-semibold">Garden plan</h3>
        <span className="text-xs text-muted">Drag beds to move · Grid 50 cm · Snap 5 cm</span>
      </div>
      <div className="overflow-auto max-h-96 rounded-xl bg-surface-soft">
        <div
          className="relative select-none"
          style={{
            width: width * scale,
            height: height * scale,
            backgroundImage:
              'linear-gradient(#83978a33 1px, transparent 1px),linear-gradient(90deg,#83978a33 1px,transparent 1px)',
            backgroundSize: 50 * scale + 'px ' + 50 * scale + 'px',
          }}
        >
          {beds.map((b) => {
            const active = drag?.bed.id === b.id
            const d = b.layout_cm
            const vertical = verticalRows(b)
            return (
              <button
                key={b.id}
                type="button"
                aria-label={b.name}
                title={b.name}
                className={
                  'absolute touch-none cursor-grab overflow-hidden rounded-lg border-2 text-left text-white ' +
                  (selected?.id === b.id
                    ? 'bg-emerald-800 border-emerald-300 z-10'
                    : 'bg-stone-700 border-stone-500')
                }
                style={{
                  left: (active ? drag.x : b.x_position) * scale,
                  top: (active ? drag.y : b.y_position) * scale,
                  width: d.width * scale,
                  height: d.length * scale,
                  ...(rowBed(b) && {
                    backgroundImage:
                      'linear-gradient(' +
                      (vertical ? 'to right' : 'to bottom') +
                      ', transparent 78%, rgba(120,74,19,.55) 78%)',
                    backgroundSize: vertical ? 100 / b.rows + '% 100%' : '100% ' + 100 / b.rows + '%',
                  }),
                }}
                onClick={() => select(b)}
                onPointerDown={(e) => {
                  if (e.button !== 0) return
                  e.currentTarget.setPointerCapture(e.pointerId)
                  select(b)
                  setDrag({ bed: b, startX: e.clientX, startY: e.clientY, x: b.x_position, y: b.y_position })
                }}
                onPointerMove={move}
                onPointerCancel={() => setDrag(null)}
                onPointerUp={() => {
                  if (active && (drag.x !== b.x_position || drag.y !== b.y_position)) position(b, drag.x, drag.y)
                  setDrag(null)
                }}
              >
                <span
                  className="absolute inset-0 grid gap-px opacity-25"
                  style={{
                    gridTemplateColumns: 'repeat(' + (vertical ? b.rows : b.cols) + ',1fr)',
                    gridTemplateRows: 'repeat(' + (vertical ? b.cols : b.rows) + ',1fr)',
                  }}
                >
                  {cellsAt(b, date).map((p) => (
                    <span
                      key={p.id}
                      style={{
                        gridColumn: (vertical ? p.grid_row : p.grid_col) + 1,
                        gridRow: (vertical ? p.grid_col : p.grid_row) + 1,
                      }}
                      className={p.reserved ? 'bg-sky-300' : 'bg-green-300'}
                    />
                  ))}
                </span>
                <span className="relative block p-2 text-xs font-medium break-words">
                  {b.name}
                  <br />
                  {active ? drag.x + ' / ' + drag.y + ' cm' : d.width + ' × ' + d.length}
                </span>
              </button>
            )
          })}
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {beds.map((b) => (
          <button key={b.id} className={chip} aria-pressed={selected?.id === b.id} onClick={() => select(b)}>
            {b.name} · {cellsAt(b, date).length}/{b.rows * b.cols}
          </button>
        ))}
      </div>
      {selected &&
        beds.some(
          (b) =>
            b.id !== selected.id &&
            b.x_position < selected.x_position + selected.layout_cm.width &&
            b.x_position + b.layout_cm.width > selected.x_position &&
            b.y_position < selected.y_position + selected.layout_cm.length &&
            b.y_position + b.layout_cm.length > selected.y_position,
        ) && <p className="text-sm text-amber-500">Beds overlap. Drag the selected bed or edit its position.</p>}
    </section>
  )
}

export function BedEditor({ initial, save, close, types, error, saving }) {
  const [form, set] = useState(initial)
  const vertical = rowBed(form) && form.row_direction === 'vertical'
  const update = (patch) => set((old) => ({ ...old, ...patch }))
  const input = 'block w-full mt-1 p-2 rounded-lg bg-surface-soft text-primary'
  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-3">
      <form
        className="w-full max-w-md max-h-[92dvh] overflow-auto rounded-xl bg-surface text-primary p-5 space-y-4"
        role="dialog"
        aria-label="Garden bed"
        onSubmit={(e) => {
          e.preventDefault()
          save(form)
        }}
      >
        <h3 className="font-semibold text-lg">{form.id ? 'Edit bed' : 'New garden bed'}</h3>
        <label className="block text-sm">
          Name
          <input
            required
            maxLength={100}
            className={input}
            value={form.name}
            onChange={(e) => update({ name: e.target.value })}
          />
        </label>
        <label className="block text-sm">
          Type
          <select
            className={input}
            value={form.bed_type}
            onChange={(e) =>
              update({ bed_type: e.target.value, spacing_type: e.target.value === 'row' ? 'row' : 'custom' })
            }
          >
            {types.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        {form.bed_type !== 'row' && (
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={rowBed(form)}
              onChange={(e) => update({ spacing_type: e.target.checked ? 'row' : 'custom' })}
            />
            Plant in rows
          </label>
        )}
        {rowBed(form) && (
          <label className="block text-sm">
            Row direction
            <select
              className={input}
              value={form.row_direction || 'horizontal'}
              onChange={(e) => update({ row_direction: e.target.value })}
            >
              <option value="horizontal">↔ Across the width</option>
              <option value="vertical">↕ Along the length</option>
            </select>
          </label>
        )}
        <div className="grid grid-cols-2 gap-3">
          {Object.entries({
            width: 'Width',
            length: 'Length',
            column: rowBed(form) ? 'Within row' : 'Plant spacing',
            row: 'Row spacing',
            x_position: 'From left',
            y_position: 'From top',
          }).map(([k, title]) => (
            <label key={k} className="text-sm">
              {title} (cm)
              <input
                className={input}
                type="number"
                step="0.01"
                min={k.includes('position') ? 0 : 2.54}
                required
                max={['column', 'row'].includes(k) ? 304.8 : k.includes('position') ? 50000 : 3048}
                value={form[k]}
                onChange={(e) => update({ [k]: e.target.value })}
              />
            </label>
          ))}
        </div>
        {form.row > 0 && form.column > 0 && (
          <p className="text-sm text-secondary">
            {fit(vertical ? form.width : form.length, form.row)} rows ×{' '}
            {fit(vertical ? form.length : form.width, form.column)} {rowBed(form) ? 'places per row' : 'columns'}
          </p>
        )}
        {error && (
          <p role="alert" className="text-red-500">
            {error}
          </p>
        )}
        <div className="flex gap-2">
          <button disabled={saving || !form.name.trim()} className="px-4 py-2 bg-green-700 text-white rounded-lg">
            {form.id ? 'Save changes' : 'Create Bed'}
          </button>
          <button type="button" className={chip} onClick={close}>
            Cancel
          </button>
        </div>
      </form>
    </div>
  )
}

export function Advice({ bed, form, setForm, chart, crop }) {
  if (!crop) return null
  const candidate = {
    ...form,
    name: crop.name,
    latin_name: crop.latin_name,
    spacing: crop.spacing || crop.plant_spacing,
    row_spacing: crop.row_spacing,
  }
  const advice = placementAdvice(bed, candidate, chart)
  const current = advice.at(form.grid_row, form.grid_col)
  return (
    <div className="space-y-2 bg-surface-soft p-3 text-sm rounded-lg">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>
          {candidate.spacing ? 'Crop spacing · ' + candidate.spacing : 'Placement'} · {bed.layout_cm.column} ×{' '}
          {bed.layout_cm.row} cm grid
          {rowBed(bed) && crop.row_spacing && ' · Row spacing: ' + crop.row_spacing}
        </span>
        <button
          type="button"
          className="px-3 py-2 rounded-lg bg-emerald-700 text-white"
          onClick={() => {
            const pick = advice.best()
            if (pick) setForm({ ...form, grid_row: pick.grid_row, grid_col: pick.grid_col })
            else window.alert('No cell fits these dates and spacing.')
          }}
        >
          Suggest a spot
        </button>
      </div>
      {advice.previous && (
        <p className="text-amber-500">
          Rotation · {label(advice.previous)} grew in this bed within the previous year. Consider another bed.
        </p>
      )}
      {current.warnings.map((w) => (
        <p className="text-amber-500" key={w}>
          {w}
        </p>
      ))}
      {advice.profile ? (
        <p className="text-xs text-secondary">
          Good with {advice.profile.companions?.join(', ')} · Avoid{' '}
          {advice.profile.antagonists?.join(', ') || 'none listed'}
        </p>
      ) : (
        <p className="text-xs text-muted">No matching companion profile.</p>
      )}
    </div>
  )
}

export function BedDetail({
  bed,
  date,
  setDate,
  today,
  chart,
  edit,
  remove,
  open,
  move,
  showBatches,
  removePlant,
}) {
  const [moving, setMoving] = useState(null)
  const active = cellsAt(bed, date)
  const inRows = rowBed(bed)
  const vertical = verticalRows(bed)
  const { blocked } = spacingMask(
    bed,
    active.filter((p) => !p.archived && p.id !== moving),
    active.find((p) => p.id === moving),
  )
  const map = new Map(active.map((p) => [p.grid_row * bed.cols + p.grid_col, p]))
  const year = Number(date.slice(0, 4))
  const d = bed.layout_cm
  const warnings = new Set()
  const cellSize = Math.min(82, Math.max(42, 500 / bed.cols))
  const rowSize = Math.max(40, Math.min(110, (cellSize * d.row) / d.column))
  const [page, setPage] = useState(0)
  const count = bed.rows * bed.cols
  const rowsPerPage = Math.max(1, Math.floor(1500 / bed.cols))
  const startRow = Math.min(page * rowsPerPage, bed.rows - 1)
  const plants = bed.plantings.filter((p) => !p.archived)
  const conflict = new Set()
  const visible = active.filter((p) => p.grid_row >= startRow && p.grid_row < startRow + rowsPerPage)
  const analysis = { ...bed, plantings: active }
  for (const p of visible) {
    if (p.archived) continue
    const advice = placementAdvice(analysis, p, chart).at(p.grid_row, p.grid_col)
    if (advice.warnings.length) conflict.add(p.id)
    advice.warnings.forEach((w) => warnings.add(label(p) + ' · ' + w))
  }
  const past = bed.plantings.filter((p) => p.occupied_until && p.occupied_until < date)
  const seasonal = bed.plantings.filter((p) =>
    intersects(
      p,
      date.slice(0, 7) + '-01',
      new Date(Date.UTC(year, Number(date.slice(5, 7)), 0)).toISOString().slice(0, 10),
    ),
  )
  async function drop(id, row, col) {
    if (id && (await move(id, row, col))) setMoving(null)
  }
  return (
    <section className="bg-surface p-4 rounded-xl border border-subtle space-y-4">
      <header className="flex flex-wrap gap-2 items-center">
        <div className="mr-auto">
          <h3 className="text-lg font-semibold">{bed.name}</h3>
          <p className="text-xs text-muted">
            {bed.bed_type.replaceAll('_', ' ')} · {d.width} × {d.length} cm · {bed.rows} rows × {bed.cols}{' '}
            {inRows ? 'places per row' : 'columns'}·{' '}
            {inRows
              ? (vertical ? '↕ Lengthwise' : '↔ Across') +
                ' · ' +
                d.column +
                ' cm within rows · ' +
                d.row +
                ' cm between rows'
              : d.column + ' × ' + d.row + ' cm grid'}
          </p>
        </div>
        <button className={chip} onClick={edit}>
          <Pencil size={14} className="inline" /> Edit bed
        </button>
        <button className={chip} aria-label="Delete bed" onClick={remove}>
          <Trash2 size={16} className="text-red-500" />
        </button>
      </header>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <button className={chip} aria-label="Previous season" onClick={() => setDate(year - 1 + '-01-01')}>
          ←
        </button>
        <input
          type="date"
          aria-label="View garden on"
          value={date}
          onChange={(e) => {
            if (e.target.value) setDate(e.target.value)
          }}
          className={chip}
        />
        <button className={chip} aria-label="Next season" onClick={() => setDate(year + 1 + '-01-01')}>
          →
        </button>
        <button className={chip} onClick={() => setDate(today)}>
          Today
        </button>
        <span className="text-muted">
          {active.length} / {count} places on {fmt(date)}
        </span>
        <button className="ml-auto bg-emerald-700 text-white rounded-lg px-3 py-2" onClick={() => open()}>
          <Plus size={16} className="inline" /> Add Plant
        </button>
      </div>
      <div className="grid grid-cols-6 lg:grid-cols-12 gap-1">
        {months.map((m, i) => {
          const first = year + '-' + String(i + 1).padStart(2, '0') + '-01'
          const last = new Date(Date.UTC(year, i + 1, 0)).toISOString().slice(0, 10)
          const items = bed.plantings.filter((p) => intersects(p, first, last))
          const n = new Set(items.map((p) => p.grid_row + ':' + p.grid_col)).size
          return (
            <button
              key={m}
              className={
                'rounded-md bg-surface-soft p-2 text-xs ' +
                (date.slice(0, 7) === first.slice(0, 7) ? 'ring-2 ring-emerald-500' : '')
              }
              title={[...new Set(items.map(label))].join(', ') || 'Empty'}
              onClick={() =>
                setDate(
                  items.length && !items.some((p) => intersects(p, first, first))
                    ? items.map((p) => p.planted_date).sort()[0]
                    : first,
                )
              }
            >
              {m}
              <span className="block my-1 font-semibold">{n}</span>
              <span className="block h-1 rounded bg-emerald-500" style={{ width: (100 * n) / count + '%' }} />
            </button>
          )
        })}
      </div>
      <p className="text-xs text-muted">
        Monthly counts include any use during that month. Select a date for the exact layout.
      </p>
      <p className="text-sm">
        {months[Number(date.slice(5, 7)) - 1]} {year} ·{' '}
        {[...new Set(seasonal.map(label))].join(', ') || 'No crops planned'}
      </p>
      {past.length > 0 && (
        <p className="text-xs text-muted">
          Previous crops ·{' '}
          {[...new Set(past.map((p) => label(p) + ' (' + p.occupied_until.slice(0, 4) + ')'))].join(', ')}
        </p>
      )}
      <div className="flex gap-3 items-center text-xs flex-wrap">
        <span className="text-green-500">● Planted</span>
        <span className="text-sky-500">● Reserved</span>
        <span className="text-amber-500">● Check neighbours</span>
        {moving ? (
          <button className={chip} onClick={() => setMoving(null)}>
            Choose an empty cell · Cancel move
          </button>
        ) : (
          <span>Drag to move or tap a crop, then an empty cell.</span>
        )}
      </div>
      <p className="text-xs text-muted">
        Striped cells mark spacing buffers. Manual placement is possible with a warning.
      </p>
      <div className="overflow-auto max-h-[55vh] rounded-xl bg-surface-soft p-3">
        <div
          className="grid gap-1"
          style={{
            ...(vertical
              ? {
                  gridAutoFlow: 'column',
                  gridTemplateRows: '2rem repeat(' + bed.cols + ',' + cellSize + 'px)',
                  gridAutoColumns: Math.max(60, rowSize) + 'px',
                  columnGap: 14,
                }
              : {
                  gridTemplateColumns: (inRows ? '5rem ' : '') + 'repeat(' + bed.cols + ',' + cellSize + 'px)',
                  rowGap: inRows ? 14 : 4,
                }),
            width: 'max-content',
          }}
        >
          {Array.from({ length: Math.min(rowsPerPage, bed.rows - startRow) * bed.cols }, (_, i) => {
            const index = startRow * bed.cols + i,
              row = Math.floor(index / bed.cols),
              col = index % bed.cols
            const p = map.get(index)
            const buffer = !p && blocked[index] === 1
            const title = (p ? label(p) : buffer ? 'Spacing buffer' : 'Empty') + ' (' + row + ',' + col + ')'
            return (
              <React.Fragment key={index}>
                {inRows && col === 0 && (
                  <span
                    className={
                      'sticky z-10 bg-amber-900 text-amber-50 flex items-center justify-center text-xs font-medium ' +
                      (vertical ? 'top-0 rounded-t-lg' : 'left-0 rounded-l-lg')
                    }
                  >
                    Row {row + 1}
                  </span>
                )}
                <button
                  title={title}
                  aria-label={title}
                  disabled={p?.archived}
                  draggable={!!p && !p.archived}
                  onDragStart={(e) => e.dataTransfer.setData('application/x-isaac-cell', String(p.id))}
                  onDragOver={(e) => {
                    if (!p) e.preventDefault()
                  }}
                  onDrop={(e) => {
                    e.preventDefault()
                    if (!p) drop(Number(e.dataTransfer.getData('application/x-isaac-cell')), row, col)
                  }}
                  onClick={() =>
                    p ? setMoving(moving === p.id ? null : p.id) : moving ? drop(moving, row, col) : open(row, col)
                  }
                  style={{
                    height: vertical ? cellSize : rowSize,
                    backgroundImage: buffer
                      ? 'repeating-linear-gradient(135deg, transparent 0 5px, rgba(217,150,35,.28) 5px 8px)'
                      : undefined,
                  }}
                  className={
                    'rounded-lg text-xs truncate px-1 border ' +
                    (!p
                      ? (inRows ? 'bg-amber-700/10 ' : '') +
                        'border-dashed border-subtle hover:bg-surface-hover text-muted'
                      : 'text-white ' +
                        (p.reserved ? 'bg-sky-800 ' : 'bg-emerald-800 ') +
                        (conflict.has(p.id) ? 'border-amber-400 ' : 'border-transparent ') +
                        (moving === p.id ? 'ring-2 ring-sky-400' : ''))
                  }
                >
                  {p ? label(p) : buffer ? '·' : '+'}
                </button>
              </React.Fragment>
            )
          })}
        </div>
      </div>
      {bed.rows > rowsPerPage && (
        <div>
          <button className={chip} disabled={!page} onClick={() => setPage(page - 1)}>
            Previous rows
          </button>
          <button className={chip} disabled={startRow + rowsPerPage >= bed.rows} onClick={() => setPage(page + 1)}>
            Next rows
          </button>
        </div>
      )}
      {[...warnings].map((w) => (
        <p key={w} className="text-sm text-amber-500">
          {w}
        </p>
      ))}
      <h4 className="font-semibold">Season plan</h4>
      {!plants.length && <p className="text-sm text-muted">Choose an empty cell or reserve places in Batches.</p>}
      {plants
        .filter((p, i) => !p.batch_id || plants.findIndex((x) => x.batch_id === p.batch_id) === i)
        .map((p) => (
          <div key={p.id} className="flex gap-2 items-center border-t border-subtle pt-2 text-sm">
            <button className="text-left mr-auto" onClick={() => (p.batch_id ? showBatches() : open(0, 0, p))}>
              <span className="font-medium">
                {label(p)}{' '}
                {p.batch_id
                  ? ' · ' +
                    (p.reserved ? 'Reserved' : 'Batch') +
                    ' #' +
                    p.batch_id +
                    ' × ' +
                    plants.filter((x) => x.batch_id === p.batch_id).length
                  : ' ✎'}
              </span>
              <span className="block text-xs text-muted">
                {fmt(p.planted_date)} – {fmt(p.occupied_until)}{' '}
                {p.expected_harvest_date && ' · Harvest ' + fmt(p.expected_harvest_date)}
              </span>
              <CareSummary plan={p.care_plan} date={p.planted_date} />
            </button>
            {p.planted_date && (
              <button className={chip} onClick={() => setDate(p.planted_date)}>
                Show
              </button>
            )}
            {!p.batch_id && (
              <button className={chip} aria-label={'Remove ' + label(p)} onClick={() => removePlant(p.id)}>
                <Trash2 size={15} />
              </button>
            )}
          </div>
        ))}
    </section>
  )
}
