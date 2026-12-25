// Sensor readings and thresholds retain their original units in the API.
export const celsius = f => f == null || f === '' ? '' : Number(((f - 32) / 1.8).toFixed(2))
export const fahrenheit = c => c == null || c === '' ? '' : Number((Number(c) * 1.8 + 32).toFixed(3))
export const mm = inches => inches == null ? null : inches * 25.4
export const kmh = mph => mph == null ? null : mph * 1.609344
export const metric = (n, digits = 1) => n == null || n === '' ? '–' :
  Number(n).toLocaleString('de-DE', { maximumFractionDigits: digits })

const thresholds = {
  frost_warning_temp: ['°C', celsius, fahrenheit],
  freeze_warning_temp: ['°C', celsius, fahrenheit],
  heat_warning_temp: ['°C', celsius, fahrenheit],
  cold_protection_buffer: ['°C difference', f => f / 1.8, c => c * 1.8],
  wind_warning_speed: ['km/h', kmh, speed => speed / 1.609344],
  rain_warning_inches: ['mm', mm, rain => rain / 25.4],
}

export function displaySettings(settings) {
  const result = { ...settings }
  for (const [key, [unit, convert]] of Object.entries(thresholds)) {
    const field = settings[key]
    if (field && field.value !== '' && field.value != null) {
      result[key] = { ...field, value: metric(convert(Number(field.value)), 2), description: unit }
    }
  }
  return result
}

export function apiSetting(key, value) {
  if (!thresholds[key] && !['latitude', 'longitude'].includes(key)) return value
  const normalized = value.trim().replace(',', '.')
  if (!normalized || !Number.isFinite(Number(normalized))) throw new Error('Invalid number')
  return thresholds[key] ? String(Number(thresholds[key][2](Number(normalized)).toFixed(4))) : normalized
}

const kgPerPound = 0.45359237
export const kg = lbs => lbs == null ? '' : Number((lbs * kgPerPound).toFixed(2))
export const pounds = weight => Number((Number(weight) / kgPerPound).toFixed(5))
export const pricePerKg = price => price == null ? '' : Number((price / kgPerPound).toFixed(2))
export const pricePerPound = price => Number((price * kgPerPound).toFixed(6))
export const km = miles => miles == null ? '' : Math.round(miles * 1.609344)
export const miles = distance => Math.round(distance / 1.609344)
export const euros = amount => Number(amount).toLocaleString('de-DE', { style: 'currency', currency: 'EUR' })
