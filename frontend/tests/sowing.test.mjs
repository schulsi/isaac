import test from 'node:test'
import assert from 'node:assert/strict'
import { sowingWindow } from '../src/sowing.js'

test('indoor sowing spans the next frost season and uses calendar days', () => {
  assert.deepEqual(sowingWindow('Start seeds indoors 5-6 weeks before last frost', '05/15', '2026-12-26'), {
    start: '2027-04-03', end: '2027-04-10', start_date: '2027-04-03', outdoor_date: '2027-05-16',
  })
  assert.equal(sowingWindow('5–6 Wochen vor dem letzten Frost', '05/15', '2027-04-08').start_date, '2027-04-08')
  assert.equal(sowingWindow('7 weeks before the last frost', '05/15', '2027-01-03').start, '2027-03-27')
})

test('no calendar suggestion for unclear or invalid data', () => {
  for (const text of [null, 'early spring', '4 weeks after last frost', '12-4 weeks before last frost']) {
    assert.equal(sowingWindow(text, '05/15', '2027-01-01'), null)
  }
  assert.equal(sowingWindow('6 weeks before last frost', '02/31', '2027-01-01'), null)
})
