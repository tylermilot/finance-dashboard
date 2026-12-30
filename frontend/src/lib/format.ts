const money = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })
const tinyNumber = new Intl.NumberFormat('en-US', { maximumSignificantDigits: 2 })
const smallNumber = new Intl.NumberFormat('en-US', { maximumSignificantDigits: 4 })
const wholeMoney = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 })

/** $1,234.56 */
export function formatMoney(amount: number): string {
  return money.format(amount)
}

/** $1,235: for chart labels where cents are noise. */
export function formatWholeMoney(amount: number): string {
  return wholeMoney.format(amount)
}

/** $1,234.56, or enough digits to tell a tiny price from zero: $0.0000038 */
export function formatPrice(price: number): string {
  return price === 0 || price >= 0.1 ? formatMoney(price) : `$${tinyNumber.format(price)}`
}

/** 1,234.567 shares, or 0.0008503 of a coin. */
export function formatQuantity(quantity: number): string {
  return quantity >= 1 ? quantity.toLocaleString('en-US') : smallNumber.format(quantity)
}

/** 42% */
export function formatPercent(share: number): string {
  return `${Math.round(share * 100)}%`
}

/** "2030-01-31" -> "Jan 31, 2030", read as a calendar date (no time zone shift). */
export function formatDate(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** 3 -> "Mar" */
export function monthName(month: number): string {
  return MONTHS[month - 1]
}

/** "Mar" for a month, "2030" for a whole year. */
export function periodName(p: { year: number; month: number | null }): string {
  return p.month === null ? String(p.year) : monthName(p.month)
}

/** +$1,234.56 or −$1,234.56 */
export function formatChange(amount: number): string {
  return `${amount < 0 ? '−' : '+'}${formatMoney(Math.abs(amount))}`
}

/** "2030-03-14" -> "Mar 2030" */
export function formatMonth(iso: string): string {
  return `${monthName(Number(iso.slice(5, 7)))} ${iso.slice(0, 4)}`
}
