import { useState } from 'react'

import type { Loan } from '../api/types'
import { addMonths } from '../lib/fire'
import { formatMoney, formatMonth } from '../lib/format'
import { leastPayment, plan, type Plan, type PlannedLoan, type Strategy } from '../lib/loanPlan'

const STRATEGIES: Record<Strategy, { name: string; why: string }> = {
  interest: { name: 'Highest interest first', why: 'Costs the least interest overall.' },
  balance: { name: 'Smallest loan first', why: 'Closes your first loan soonest, but can cost more interest.' },
}

interface Typed {
  budget?: string
  strategy?: Strategy
}

// Kept in this browser only, separately for mock and real data.
function load(key: string): Typed {
  try {
    return JSON.parse(localStorage.getItem(key) ?? '{}') as Typed
  } catch {
    return {}
  }
}

/** "1 month", "14 months", "2 years", "2 years 3 months" */
function duration(months: number): string {
  const [years, rest] = [Math.floor(months / 12), months % 12]
  const part = (n: number, unit: string) => (n === 0 ? '' : `${n} ${unit}${n === 1 ? '' : 's'}`)
  return months < 24 ? part(months, 'month') : [part(years, 'year'), part(rest, 'month')].filter(Boolean).join(' ')
}

export function LoanPlanner({ loans, storageKey }: { loans: Loan[]; storageKey: string }) {
  const [typed, setTyped] = useState<Typed>(() => load(storageKey))
  const save = (next: Typed) => {
    setTyped(next)
    localStorage.setItem(storageKey, JSON.stringify(next))
  }

  const usable = loans.filter((l) => l.rate !== null && l.payment !== null)
  const left = loans.filter((l) => !usable.includes(l))
  const missing = left.length > 0 && (
    <p className="muted small">
      Not in the plan, because the interest rate or payment is missing: {left.map((l) => l.name).join(', ')}. Add them
      to <code>data/loans.json</code>.
    </p>
  )
  if (usable.length === 0) return missing || null

  const planned: PlannedLoan[] = usable.map((l) => ({ id: l.id, balance: l.balance!, rate: l.rate!, payment: l.payment! }))
  const least = leastPayment(planned)
  const strategy: Strategy = typed.strategy === 'balance' ? 'balance' : 'interest'
  const amount = Number(typed.budget)
  const budget = typed.budget?.trim() && Number.isFinite(amount) ? amount : least
  const result = plan(planned, strategy, budget)

  return (
    <>
      <h3 className="subhead">Payment planner</h3>
      <div className="controls">
        <label>
          <span>I can pay a month ($)</span>
          <input
            type="number" min={0} step={25} value={typed.budget ?? least.toFixed(2)} placeholder={least.toFixed(2)}
            onChange={(e) => save({ ...typed, budget: e.target.value })}
          />
        </label>
        <div className="segmented" role="group" aria-label="Payment strategy">
          {(Object.keys(STRATEGIES) as Strategy[]).map((s) => (
            <button key={s} type="button" aria-pressed={s === strategy} onClick={() => save({ ...typed, strategy: s })}>
              {STRATEGIES[s].name}
            </button>
          ))}
        </div>
      </div>
      {result ? (
        <Result
          result={result} loans={usable} strategy={strategy}
          now={plan(planned, strategy, null)}
          other={plan(planned, strategy === 'interest' ? 'balance' : 'interest', budget)}
        />
      ) : budget < least ? (
        <p className="error">Your loans need at least {formatMoney(least)} a month to cover their regular payments.</p>
      ) : (
        <p className="error">At {formatMoney(budget)} a month the interest grows faster than you pay it off. Try a higher amount.</p>
      )}
      {missing}
    </>
  )
}

interface ResultProps {
  result: Plan
  loans: Loan[]
  strategy: Strategy
  /** Every loan just getting its regular payment; null when that never pays them off. */
  now: Plan | null
  other: Plan | null
}

function Result({ result, loans, strategy, now, other }: ResultProps) {
  // Payments start the month after the newest balance.
  const start = loans.map((l) => l.as_of!).sort()[loans.length - 1]
  const saved = now ? now.interest - result.interest : 0
  const sooner = now ? now.months - result.months : 0
  const difference = other ? other.interest - result.interest : 0
  return (
    <>
      <p>
        Debt-free by <strong>{formatMonth(addMonths(start, result.months))}</strong>, paying{' '}
        <strong>{formatMoney(result.interest)}</strong> more in interest.{' '}
        {saved >= 0.01 && (
          <span className="positive">
            That saves {formatMoney(saved)}{sooner > 0 && ` and ${duration(sooner)}`} compared with only the regular payments.
          </span>
        )}
        {!now && 'With only the regular payments, the loans would never be paid off.'}
      </p>
      <div className="table-scroll">
        <table className="spend-table">
          <thead>
            <tr>
              <th scope="col">Order</th>
              <th scope="col" className="num">Interest rate</th>
              <th scope="col" className="num">Pay this month</th>
              <th scope="col" className="num">Paid off</th>
              <th scope="col" className="num">Interest left</th>
            </tr>
          </thead>
          <tbody>
            {result.loans.map((r, i) => {
              const loan = loans.find((l) => l.id === r.id)!
              return (
                <tr key={r.id}>
                  <th scope="row">{i + 1}. {loan.name}</th>
                  <td className="num">{loan.rate}%</td>
                  <td className="num">
                    <strong>{formatMoney(r.pay)}</strong>
                    <div className="muted small">{r.extra >= 0.01 ? `${formatMoney(r.extra)} extra` : 'regular payment'}</div>
                  </td>
                  <td className="num">{formatMonth(addMonths(start, r.months))}</td>
                  <td className="num">{formatMoney(r.interest)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="muted small">
        {STRATEGIES[strategy].why}{' '}
        {difference >= 0.01 && `Here it saves ${formatMoney(difference)} over the other order. `}
        {difference <= -0.01 && `Here it costs ${formatMoney(-difference)} more than the other order. `}
        {result.loans.length > 1 && 'When a loan is paid off, move its whole payment to the next one on the list. '}
        Tell your lender that anything extra goes toward the principal. This is an estimate that assumes the rates stay the same.
      </p>
    </>
  )
}
