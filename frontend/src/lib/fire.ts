// The FIRE math. Everything is in today's dollars: the return is what is left after inflation.

export interface Assumptions {
  /** What a year costs you once you stop working. */
  spending: number
  /** What goes into investments each year until then. */
  added: number
  /** Yearly return after inflation, in percent. */
  growth: number
  /** Share of the investments you take out each year, in percent. */
  withdrawal: number
  birthYear: number | null
}

export interface Point {
  date: string
  amount: number
}

/** Past this, a projection says nothing useful. */
export const MAX_YEARS = 60

/** The FIRE number: investments big enough that the yearly withdrawal covers a year's spending. */
export function fireNumber(a: Assumptions): number {
  return a.spending / (a.withdrawal / 100)
}

/** "2030-01-31" + 1 month -> "2030-02-28" */
export function addMonths(iso: string, months: number): string {
  const [y, m, d] = iso.split('-').map(Number)
  const lastDay = new Date(Date.UTC(y, m - 1 + months + 1, 0))
  lastDay.setUTCDate(Math.min(d, lastDay.getUTCDate()))
  return lastDay.toISOString().slice(0, 10)
}

/**
 * Month by month from today's total: grow it, then add that month's money.
 * Ends on the first month at or above the target, or after MAX_YEARS.
 */
export function project(start: Point, a: Assumptions, target: number): { points: Point[]; reached: string | null } {
  const monthly = (1 + a.growth / 100) ** (1 / 12) - 1
  const points = [start]
  let amount = start.amount
  for (let m = 1; amount < target && m <= MAX_YEARS * 12; m++) {
    amount = amount * (1 + monthly) + a.added / 12
    points.push({ date: addMonths(start.date, m), amount })
  }
  return { points, reached: amount >= target ? points[points.length - 1].date : null }
}

export interface Milestone {
  share: number
  amount: number
  /** null when it is not reached within MAX_YEARS. */
  date: string | null
  done: boolean
}

/** When each quarter of the way was passed, or should be. Already passed means at or above it today. */
export function milestones(history: Point[], projection: Point[], target: number): Milestone[] {
  const now = projection[0].amount
  return [0.25, 0.5, 0.75, 1].map((share) => {
    const amount = target * share
    const done = now >= amount
    const from = done ? history : projection
    return { share, amount, done, date: from.find((p) => p.amount >= amount)?.date ?? null }
  })
}

/** The total a year before the last point, or null if the history is shorter than that. */
export function yearEarlier(history: Point[]): number | null {
  if (history.length === 0) return null
  const day = addMonths(history[history.length - 1].date, -12)
  return history.findLast((p) => p.date <= day)?.amount ?? null
}
