import test from 'node:test'
import assert from 'node:assert/strict'
import { freeSpaces, placementAdvice, timeline, peakDemand } from '../src/gardenPlan.js'

const bed = {
  rows: 1,
  cols: 4,
  layout_cm: { row: 30, column: 30 },
  plantings: [
    {
      id: 1,
      grid_row: 0,
      grid_col: 0,
      seed_name: 'Fenchel',
      planted_date: '2027-05-01',
      batch_id: 3,
      reserved: true,
    },
    { id: 2, grid_row: 0, grid_col: 3, seed_name: 'Basilikum', planted_date: '2027-03-01' },
    {
      id: 3,
      grid_row: 0,
      grid_col: 1,
      seed_name: 'Kartoffel',
      planted_date: '2026-04-15',
      occupied_until: '2026-09-10',
      archived: true,
    },
  ],
}

test('capacity includes future reservations only for overlapping dates and excludes own batch', () => {
  assert.equal(freeSpaces(bed, '2027-03-05', '2027-04-30'), 3)
  assert.equal(freeSpaces(bed, '2027-03-05', '2027-05-01'), 2)
  assert.equal(freeSpaces(bed, '2027-03-05', null, 3), 3)
})

test('placement evaluates German crop names, spacing, crop family, neighbours and dates', () => {
  const advice = placementAdvice(
    bed,
    { name: 'Tomate', planted_date: '2027-05-05', spacing_cm: 40 },
    { tomato: { companions: ['basil'], antagonists: ['fennel'] } },
  )
  assert.equal(advice.best(), undefined)
  assert.equal(advice.at(0, 0).score, -Infinity)
  assert.match(advice.at(0, 1).warnings.join(' '), /Too close.*Avoid next to Fenchel.*Crop rotation/)
  assert.equal(advice.previous.id, 3)
})

test('timeline uses frost, actual germination and transplant, and harvest anchor', () => {
  const b = {
    start_date: '2027-03-22',
    outdoor_date: '2027-05-01',
    sensitive: true,
    germination_days: 7,
    prick_days: 12,
    hardening_days: 10,
    maturity_from: 'outdoor',
    maturity_days: 60,
  }
  assert.deepEqual(timeline(b, '05/15'), [
    '2027-03-22',
    '2027-03-29',
    '2027-04-10',
    '2027-04-11',
    '2027-05-06',
    '2027-05-16',
    '2027-07-15',
  ])
  b.history = [
    { label: 'Germinated', date: '2027-03-27' },
    { label: 'Planted outdoors', date: '2027-05-20' },
  ]
  assert.equal(timeline(b, '05/15')[2], '2027-04-08')
  assert.equal(timeline(b, '05/15')[6], '2027-07-19')
})

test('peak demand counts only simultaneous batches at a location', () => {
  const plan = (count, start, end) => ({
    b: { count, location: 'Window' },
    dates: [start, null, null, null, null, end],
  })
  assert.deepEqual(
    peakDemand(
      [
        plan(6, '2026-12-20', '2027-04-01'),
        plan(3, '2027-03-01', '2027-05-12'),
        plan(4, '2027-04-01', '2027-06-01'),
      ],
      2027,
    ),
    [{ location: 'Window', peak: 9, date: '2027-03-01' }],
  )
})

test('row beds skip close rows, honour anchors and distinguish grid beds', () => {
  const field = { rows: 3, cols: 6, layout_cm: { row: 30, column: 10 }, bed_type: 'row', plantings: [] }
  const crop = { spacing: '30–40 cm', row_spacing: '0,6 m', name: 'Tomato' }
  const capacity = (b, cell) => freeSpaces(b, '2027-05-01', null, null, crop, cell)
  assert.equal(capacity(field), 4)
  assert.equal(capacity(field, [1, 2]), 2)
  assert.equal(capacity({ ...field, bed_type: 'raised_bed' }), 6)
  field.plantings.push({ id: 1, grid_row: 0, grid_col: 0, spacing: '16 inches', name: 'Pepper' })
  assert.equal(capacity(field, [0, 4]), 0)
  assert.equal(capacity(field, [1, 5]), 0)
  assert.equal(capacity(field), 3)
  const advice = placementAdvice(field, crop, {})
  assert.equal(advice.best().grid_col, 5)
  assert.match(advice.at(1, 5).warnings.join(' '), /Rows too close/)
})
