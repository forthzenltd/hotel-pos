// Number, money and date formatting for Nepal: lakh grouping, Devanagari digits, Bikram Sambat (BS) dates.
import NepaliDate from 'nepali-date-converter'

export const state = { lang: localStorage.getItem('apple_lang') || 'en' }
const DEV = '०१२३४५६७८९'
export const toDeva = (s) => String(s).replace(/\d/g, (d) => DEV[d])
const dig = (s) => (state.lang === 'ne' ? toDeva(s) : String(s))

// 1234567.5 -> "12,34,567.5"  (Nepali / Indian lakh-crore grouping)
function group(n, dec) {
  const neg = n < 0
  const [i, f] = Math.abs(n).toFixed(dec).split('.')
  let out = i.length > 3 ? i.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ',') + ',' + i.slice(-3) : i
  if (f) out += '.' + f
  return (neg ? '-' : '') + out
}

export const num = (n, dec = 0) => dig(group(Number(n) || 0, dec))
export const qty = (n) => dig(String(Math.round((Number(n) || 0) * 1000) / 1000))

/** Money with .xx only when needed: Rs 540, Rs 671.22 */
export function money(n, { round = false } = {}) {
  n = Number(n) || 0
  const whole = round || Math.abs(n - Math.round(n)) < 0.005
  return (state.lang === 'ne' ? 'रू ' : 'Rs ') + dig(group(n, whole ? 0 : 2))
}

// ---- dates. The server stores Nepal local time as a plain string (no timezone).
const parse = (iso) => {
  if (iso instanceof Date) return iso
  const s = String(iso)
  return s.length <= 10 ? new Date(s + 'T00:00:00') : new Date(s)
}

/** A Date whose local fields show the current time in Nepal (UTC+5:45), whatever the device clock says. */
export const nowNPT = () => new Date(Date.now() + 345 * 60000 + new Date().getTimezoneOffset() * 60000)
export const isoDate = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
export const todayISO = () => isoDate(nowNPT())
export const addDays = (iso, n) => {
  const d = parse(iso)
  d.setDate(d.getDate() + n)
  return isoDate(d)
}

const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
export const adDate = (iso) => {
  const d = parse(iso)
  return `${dig(d.getDate())} ${MON[d.getMonth()]} ${dig(d.getFullYear())}`
}

export function bsDate(iso, { year = true } = {}) {
  try {
    const nd = new NepaliDate(parse(iso))
    return nd.format(year ? 'D MMMM YYYY' : 'D MMMM', state.lang === 'ne' ? 'np' : 'en')
  } catch {
    return ''
  }
}
export const bsISO = (iso) => {
  try { return new NepaliDate(parse(iso)).format('YYYY-MM-DD') } catch { return '' }
}

/** "5 Poush 2083 · 20 Dec 2026" */
export const dateBoth = (iso) => (iso ? `${bsDate(iso)} · ${adDate(iso)}` : '')

export function timeStr(iso) {
  const d = parse(iso)
  let h = d.getHours()
  const m = String(d.getMinutes()).padStart(2, '0')
  const ap = h >= 12 ? 'PM' : 'AM'
  h = h % 12 || 12
  return dig(`${h}:${m}`) + ' ' + ap
}

export const minutesAgo = (iso) => Math.max(0, Math.round((nowNPT() - parse(iso)) / 60000))

/** First day of the current Bikram Sambat month, as an ISO (AD) date. */
export function bsMonthStart() {
  const nd = new NepaliDate(nowNPT())
  return isoDate(new NepaliDate(nd.getYear(), nd.getMonth(), 1).toJsDate())
}
export function bsMonthName() {
  return new NepaliDate(nowNPT()).format('MMMM YYYY', state.lang === 'ne' ? 'np' : 'en')
}

// ---- CSV export that opens correctly in Excel (BOM keeps Nepali text readable)
export function downloadCSV(filename, rows) {
  const esc = (v) => {
    const s = v == null ? '' : String(v)
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s
  }
  const csv = '\ufeff' + rows.map((r) => r.map(esc).join(',')).join('\r\n')
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  Object.assign(document.createElement('a'), { href: url, download: filename }).click()
  URL.revokeObjectURL(url)
}
