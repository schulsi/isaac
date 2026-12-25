import test from 'node:test'
import assert from 'node:assert/strict'
import { kg, pounds, pricePerKg, pricePerPound, km, miles, euros, celsius, fahrenheit, metric, kmh, mm, displaySettings, apiSetting } from '../src/units.js'

test('zero, missing values and decimal commas', () => {
  assert.equal(celsius(32), 0)
  assert.equal(fahrenheit(0), 32)
  assert.equal(metric(celsius(null)), '–')
  assert.equal(metric(kmh(10)), '16,1')
  assert.equal(metric(mm(1)), '25,4')
})

test('absolute temperatures and temperature differences use different conversions', () => {
  assert.equal(apiSetting('freeze_warning_temp', '0'), '32')
  assert.equal(apiSetting('cold_protection_buffer', '2,5'), '4.5')
  assert.equal(apiSetting('latitude', '52,52'), '52.52')
  assert.equal(apiSetting('smtp_password', 'abc,123'), 'abc,123')
  const settings = { rain_warning_inches: { value: '2' } }
  assert.equal(displaySettings(settings).rain_warning_inches.value, '50,8')
  assert.equal(apiSetting('rain_warning_inches', '50,8'), '2')
  assert.equal(settings.rain_warning_inches.value, '2')
})

test('weights, unit prices, odometer and euros', () => {
  assert.equal(kg(pounds(12.5)), 12.5)
  assert.equal(pricePerKg(pricePerPound(9.95)), 9.95)
  assert.equal(km(100), 161)
  assert.equal(miles(km(100)), 100)
  assert.equal(euros(1250.5).replace(/\s/g, ''), '1.250,50€')
})
