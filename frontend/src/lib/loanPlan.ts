// Splitting a monthly amount over several loans. Interest is added once a month, before the payment.

export interface PlannedLoan {
  id: string
  balance: number
  /** Yearly interest, in percent. */
  rate: number
  /** The payment the lender expects each month. */
  payment: number
}

/** interest: highest rate first, which costs the least. balance: smallest loan first, which closes a loan soonest. */
export type Strategy = 'interest' | 'balance'

export interface LoanResult {
  id: string
  /** The first month's payment, and how much of it is on top of the expected one. */
  pay: number
  extra: number
  /** Months until it is paid off, and the interest until then. */
  months: number
  interest: number
}

export interface Plan {
  /** In the order the extra money goes to them. */
  loans: LoanResult[]
  months: number
  interest: number
}

/** 100 years; a loan still open by then isn't being paid off. */
const MAX_MONTHS = 1200
const DONE = 0.005

/** What the lenders expect in the first month; less for a loan that is almost paid off. */
export function leastPayment(loans: PlannedLoan[]): number {
  return loans.reduce((sum, l) => sum + Math.min(l.payment, l.balance * (1 + l.rate / 1200)), 0)
}

export function inOrder(loans: PlannedLoan[], strategy: Strategy): PlannedLoan[] {
  return [...loans].sort((a, b) =>
    strategy === 'interest' ? b.rate - a.rate || a.balance - b.balance : a.balance - b.balance || b.rate - a.rate,
  )
}

/**
 * Pays every loan its expected payment and puts the rest of the budget on the first one still open. The budget stays the
 * same when a loan is done, so its payment moves on to the next. Without a budget, each loan just gets its own payment.
 * null when the budget is under the expected payments, or a loan would never be paid off.
 */
export function plan(loans: PlannedLoan[], strategy: Strategy, budget: number | null): Plan | null {
  if (budget !== null && budget < leastPayment(loans) - DONE) return null
  const open = inOrder(loans, strategy).map((l) => ({
    ...l, left: l.balance, result: { id: l.id, pay: 0, extra: 0, months: 0, interest: 0 } as LoanResult,
  }))
  let month = 0
  while (open.some((l) => l.left > DONE)) {
    if (++month > MAX_MONTHS) return null
    const active = open.filter((l) => l.left > DONE)
    const paid = new Map<string, number>()
    for (const l of active) {
      const charge = (l.left * l.rate) / 1200
      l.left += charge
      l.result.interest += charge
      paid.set(l.id, Math.min(l.payment, l.left))
    }
    let spare = budget === null ? 0 : budget - [...paid.values()].reduce((a, b) => a + b, 0)
    for (const l of active) {
      const expected = paid.get(l.id)!
      const extra = Math.max(0, Math.min(spare, l.left - expected))
      spare -= extra
      l.left -= expected + extra
      if (month === 1) Object.assign(l.result, { pay: expected + extra, extra })
      if (l.left <= DONE) l.result.months = month
    }
  }
  const results = open.map((l) => l.result)
  return { loans: results, months: month, interest: results.reduce((sum, l) => sum + l.interest, 0) }
}
