export const label = (p) => p.seed_name || p.plant_name || p.name || 'Plant'
export const day = (iso) => Date.parse(iso + 'T00:00:00Z') / 86400000
export const iso = (n) => new Date(n * 86400000).toISOString().slice(0, 10)
export const fmt = (date) => date?.split('-').reverse().join('.') || '–'
export const intersects = (p, from, until) =>
  (!p.planted_date || !until || p.planted_date <= until) &&
  (!p.occupied_until || !from || p.occupied_until >= from)
const aliases = {
  tomate: 'tomato',
  tomaten: 'tomato',
  paprika: 'pepper',
  chili: 'pepper',
  kartoffel: 'potato',
  aubergine: 'eggplant',
  knoblauch: 'garlic',
  zwiebel: 'onion',
  bohne: 'beans',
  erbse: 'peas',
  gurke: 'cucumber',
  kürbis: 'pumpkin',
  karotte: 'carrot',
  möhre: 'carrot',
  salat: 'lettuce',
  kopfsalat: 'lettuce',
  basilikum: 'basil',
  fenchel: 'fennel',
  kohl: 'cabbage',
  brokkoli: 'broccoli',
  blumenkohl: 'cauliflower',
  grünkohl: 'kale',
  radieschen: 'radish',
  petersilie: 'parsley',
  mais: 'corn',
  spinat: 'spinach',
  erdbeere: 'strawberry',
  sellerie: 'celery',
  erdnuss: 'peanut',
  'solanum lycopersicum': 'tomato',
  'solanum tuberosum': 'potato',
  'ocimum basilicum': 'basil',
  'capsicum annuum': 'pepper',
  'daucus carota': 'carrot',
  'cucumis sativus': 'cucumber',
}
const families = [
  'tomato pepper eggplant potato',
  'beans peas peanut',
  'onion garlic leek',
  'broccoli cabbage cauliflower kale radish',
  'pumpkin zucchini squash cucumber watermelon cantaloupe',
  'carrot celery parsley dill fennel cilantro',
  'beet spinach',
  'basil thyme rosemary oregano mint sage',
]
function crop(p) {
  const name = label(p).trim().toLowerCase()
  return aliases[p.latin_name?.toLowerCase()] || aliases[name] || aliases[name.split(' ')[0]] || name
}
const family = (key) => families.find((group) => group.split(' ').includes(key)) || key

export const rowBed = (bed) => bed.bed_type === 'row' || bed.spacing_type === 'row'

function distance(text) {
  const m = text?.match(
    /^\s*(\d+(?:[.,]\d+)?)(?:\s*[-–—]\s*\d+(?:[.,]\d+)?)?\s*(cm|mm|inch|in\b|"|″|m\b|feet|foot|ft\b|')/i,
  )
  if (!m) return 0
  return (
    Number(m[1].replace(',', '.')) *
    ({ cm: 1, mm: 0.1, m: 100, feet: 30.48, foot: 30.48, ft: 30.48, "'": 30.48 }[m[2].toLowerCase()] || 2.54)
  )
}

const minimum = (p) => Number(p.spacing_cm) || distance(p.spacing || p.plant_spacing)

// Mirror spacing_slots on the server. Paint spans rather than comparing every pair of cells.
export function spacingMask(bed, neighbours, candidate = {}) {
  const { rows, cols, layout_cm: d } = bed
  const blocked = new Uint8Array(rows * cols)
  const radius = minimum(candidate)
  const gap = rowBed(bed) ? distance(candidate.row_spacing) : 0
  const singleCell = radius <= Math.min(d.column, d.row) && gap <= d.row
  function mark(r, c, other = candidate) {
    if (other === candidate && singleCell) {
      blocked[r * cols + c] = 1
      return
    }
    const spacing = Math.max(radius, minimum(other))
    const between = rowBed(bed) ? Math.max(gap, distance(other.row_spacing)) : 0
    const reach = Math.ceil(Math.max(spacing, between) / d.row)
    for (let y = Math.max(0, r - reach); y <= Math.min(rows - 1, r + reach); y++) {
      const dy = Math.abs(y - r) * d.row
      if (y !== r && dy + 1e-8 < between) {
        blocked.fill(1, y * cols, (y + 1) * cols)
      } else if (y === r || dy + 1e-8 < spacing) {
        const width = Math.max(
          0,
          Math.ceil((Math.sqrt(Math.max(0, spacing ** 2 - dy ** 2)) - 1e-8) / d.column) - 1,
        )
        blocked.fill(1, y * cols + Math.max(0, c - width), y * cols + Math.min(cols, c + width + 1))
      }
    }
  }
  for (const p of neighbours) mark(p.grid_row, p.grid_col, p)
  return { blocked, mark }
}

export function freeSpaces(bed, from, until, batchId, candidate = {}, firstCell = null) {
  const others = bed.plantings.filter(
    (p) => !p.archived && (!batchId || p.batch_id !== batchId) && intersects(p, from, until),
  )
  const { blocked, mark } = spacingMask(bed, others, candidate)
  const preferred = firstCell
    ? [firstCell]
    : batchId
      ? bed.plantings.filter((p) => !p.archived && p.batch_id === batchId).map((p) => [p.grid_row, p.grid_col])
      : []
  let count = 0
  for (const [r, c] of preferred) {
    if (blocked[r * bed.cols + c]) return 0
    mark(r, c)
    count++
  }
  for (let i = 0; i < blocked.length; i++) {
    if (blocked[i]) continue
    count++
    mark(Math.floor(i / bed.cols), i % bed.cols)
  }
  return count
}
// Rank legal positions using neighbours during the requested interval and the previous season.
export function placementAdvice(bed, candidate, chart) {
  const key = crop(candidate)
  const neighbours = bed.plantings.filter(
    (p) => !p.archived && p.id !== candidate.id && intersects(p, candidate.planted_date, candidate.occupied_until),
  )
  const previous = bed.plantings.filter(
    (p) =>
      p.id !== candidate.id &&
      p.occupied_until &&
      p.occupied_until < candidate.planted_date &&
      day(candidate.planted_date) - day(p.occupied_until) <= 365 &&
      family(crop(p)) === family(key),
  )
  const at = (row, col) => {
    const warnings = new Set()
    let score = 0
    for (const p of neighbours) {
      const dr = Math.abs(row - p.grid_row),
        dc = Math.abs(col - p.grid_col)
      if (!dr && !dc) return { score: -Infinity, warnings: ['Occupied during these dates'] }
      const spacing = Math.max(minimum(candidate), minimum(p))
      const gap = rowBed(bed) ? Math.max(distance(candidate.row_spacing), distance(p.row_spacing)) : 0
      if (dr && dr * bed.layout_cm.row + 1e-8 < gap) {
        warnings.add('Rows too close to ' + label(p) + ' · allow ' + gap + ' cm')
        score -= 20
      } else if (Math.hypot(dr * bed.layout_cm.row, dc * bed.layout_cm.column) + 1e-8 < spacing) {
        warnings.add('Too close to ' + label(p) + ' · allow ' + spacing.toFixed(1) + ' cm')
        score -= 20
      }
      if (dr > 1 || dc > 1) continue
      const other = crop(p)
      const related = (kind) => chart[key]?.[kind]?.includes(other) || chart[other]?.[kind]?.includes(key)
      if (related('antagonists')) {
        warnings.add('Avoid next to ' + label(p))
        score -= 50
      } else if (related('companions')) score += 1
    }
    if (previous.some((p) => p.grid_row === row && p.grid_col === col)) {
      warnings.add('Crop rotation · same crop or family here in the last year')
      score -= 10
    }
    const result = { score, warnings: [...warnings], grid_row: row, grid_col: col }
    return result
  }
  function best() {
    const { blocked } = spacingMask(bed, neighbours, candidate)
    // Limit expensive candidate comparisons on very large field grids.
    const stride = Math.max(1, Math.ceil((bed.rows * bed.cols * (neighbours.length + 1)) / 2000000))
    let pick
    for (let r = 0; r < bed.rows; r++)
      for (let c = 0; c < bed.cols; c++) {
        if (blocked[r * bed.cols + c] || (r * bed.cols + c) % stride) continue
        const result = at(r, c)
        if (result.score > (pick?.score ?? -Infinity)) pick = result
      }
    if (!pick && stride > 1) {
      for (let i = 0; i < bed.rows * bed.cols; i++) {
        if (!blocked[i]) return at(Math.floor(i / bed.cols), i % bed.cols)
      }
    }
    return pick
  }
  return { at, best, profile: chart[key], previous: previous[0] }
}

export function timeline(batch, frost) {
  const start = day(batch.sown_on || batch.start_date)
  if (!Number.isFinite(start) || !batch.outdoor_date) return []
  const actual = Object.fromEntries((batch.history || []).map((h) => [h.label, day(h.date)]))
  const germ = actual.Germinated ?? start + Number(batch.germination_days)
  const prick = actual['Pricked out'] ?? germ + Number(batch.prick_days)
  const growth = actual['Growing indoors'] ?? prick + 1
  const [m, d] = frost.split('/').map(Number)
  const afterFrost = Date.UTC(Number(batch.outdoor_date.slice(0, 4)), (m || 5) - 1, (d || 15) + 1) / 86400000
  const target = Math.max(day(batch.outdoor_date), batch.sensitive ? afterFrost : 0)
  const harden = actual['Hardening off'] ?? Math.max(growth, target - Number(batch.hardening_days))
  const outside = actual['Planted outdoors'] ?? Math.max(target, harden + Number(batch.hardening_days))
  const harvest =
    actual.Harvesting ??
    Math.max(outside, (batch.maturity_from === 'outdoor' ? outside : start) + Number(batch.maturity_days))
  return [start, germ, prick, growth, harden, outside, harvest].every(Number.isFinite)
    ? [start, germ, prick, growth, harden, outside, harvest].map(iso)
    : []
}

// Count each indoor slot from sowing until the morning of transplanting.
export function peakDemand(plans, year) {
  const events = new Map()
  for (const { b, dates } of plans) {
    if (['outdoor', 'harvesting', 'finished'].includes(b.stage)) continue
    const from = dates[0] < year + '-01-01' ? year + '-01-01' : dates[0]
    const until = dates[5] > year + 1 + '-01-01' ? year + 1 + '-01-01' : dates[5]
    if (until <= from) continue
    if (!events.has(b.location)) events.set(b.location, new Map())
    const changes = events.get(b.location)
    changes.set(from, (changes.get(from) || 0) + b.count)
    changes.set(until, (changes.get(until) || 0) - b.count)
  }
  return [...events].map(([location, changes]) => {
    let count = 0,
      peak = 0,
      date
    for (const when of [...changes.keys()].sort()) {
      count += changes.get(when)
      if (count > peak) {
        peak = count
        date = when
      }
    }
    return { location, peak, date }
  })
}
