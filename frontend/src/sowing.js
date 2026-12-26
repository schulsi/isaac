// Work in calendar days, including across daylight-saving changes.
export function sowingWindow(text, frost, today) {
  const match = text?.match(/\b(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\s*(weeks?|Wochen?)\s+(?:before (?:the )?last (?:spring )?frost|vor (?:dem )?letzten Frost)\b/i)
  if (!match || !/^\d{1,2}\/\d{1,2}$/.test(frost)) return null
  const shortest = Number(match[1])
  const longest = Number(match[2] || shortest)
  if (!shortest || longest < shortest || longest > 52) return null
  const [month, day] = frost.split('/').map(Number)
  const year = Number(today.slice(0, 4))
  const shift = (date, days) => new Date(date + days * 86400000).toISOString().slice(0, 10)
  for (const season of [year, year + 1, year + 2]) {
    const date = Date.UTC(season, month - 1, day)
    if (new Date(date).getUTCMonth() !== month - 1) return null
    const end = shift(date, -7 * shortest)
    if (end < today) continue
    const start = shift(date, -7 * longest)
    return { start, end, start_date: start < today ? today : start, outdoor_date: shift(date, 1) }
  }
  return null
}
