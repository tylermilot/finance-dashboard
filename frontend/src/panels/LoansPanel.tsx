import type { Loan, Loans } from '../api/types'
import { useApi } from '../api/useApi'
import { Panel } from '../components/Panel'
import { useDataSource } from '../context/dataSource'
import { formatDate, formatMoney, formatMonth, formatPercent } from '../lib/format'
import { LoanPlanner } from './LoanPlanner'

export function LoansPanel() {
  const state = useApi<Loans>('/api/loans')
  const { source } = useDataSource()
  return (
    <Panel title="Loans" state={state}>
      {(data) => {
        const { loans, found } = data
        const open = loans.filter((l) => l.state === 'open')
        const unknown = loans.filter((l) => l.state === 'unknown')
        const paidOff = loans.filter((l) => l.state === 'paid_off')
        if (loans.length + found.length === 0)
          return <p className="muted">No loans. Add any you have to <code>data/loans.json</code> (the README shows how).</p>
        return (
          <>
            <div className="headline">
              <div>
                <div className="big">{open.length === 0 && unknown.length > 0 ? 'Not known yet' : formatMoney(data.total)}</div>
                <div className="muted">
                  {open.length === 0 && unknown.length > 0 ? 'the balances below are missing' : 'still owed, credit cards not included'}
                </div>
              </div>
              {open.length > 0 && (
                <dl className="totals">
                  <dt>Payments a month</dt>
                  <dd>{formatMoney(data.monthly)}</dd>
                  <dt>Open loans</dt>
                  <dd>{open.length}</dd>
                </dl>
              )}
            </div>
            {open.length > 0 ? (
              <>
                <OpenLoans loans={open} />
                <LoanPlanner key={source} loans={open} storageKey={`loans:${source}`} />
              </>
            ) : (
              <p className="muted small">A payment planner shows up here once you have a loan with a balance.</p>
            )}
            <PaymentsTable title="Balance needed" loans={unknown}
              note="Payments show up on your statements, but not what is left to pay. Add the balance, or 0 if it’s paid off." />
            <PaymentsTable title="Paid off" loans={paidOff} />
            {found.length > 0 && (
              <>
                <h3 className="subhead">Payments to a loan that isn’t on your list</h3>
                <ul className="small">
                  {found.map((f) => (
                    <li key={f.description}>
                      {f.description}: {formatMoney(f.paid)} in {f.payments === 1 ? '1 payment' : `${f.payments} payments`}, last on {formatDate(f.last)}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </>
        )
      }}
    </Panel>
  )
}

function OpenLoans({ loans }: { loans: Loan[] }) {
  return (
    <div className="table-scroll">
      <table className="spend-table">
        <thead>
          <tr>
            <th scope="col">Loan</th>
            <th scope="col" className="num">Still owed</th>
            <th scope="col" className="num">Paid down</th>
            <th scope="col" className="num">Payment</th>
            <th scope="col" className="num">Done by</th>
          </tr>
        </thead>
        <tbody>
          {loans.map((l) => (
            <tr key={l.id}>
              <th scope="row">
                {l.name}
                <div className="muted small">{l.lender}{l.rate !== null && `, ${l.rate}% interest`}</div>
              </th>
              <td className="num">
                {formatMoney(l.balance!)}
                <div className="muted small">as of {formatDate(l.as_of!)}</div>
              </td>
              <td className="num">
                {l.original === null ? '–' : formatPercent(Math.max(0, 1 - l.balance! / l.original))}
                {l.original !== null && <div className="muted small">of {formatMoney(l.original)}</div>}
              </td>
              <td className="num">
                {l.payment === null ? '–' : <>{formatMoney(l.payment)}<span className="muted"> / month</span></>}
                {l.last_payment && <div className="muted small">last on {formatDate(l.last_payment)}</div>}
              </td>
              <td className="num">
                {l.payoff ? formatMonth(l.payoff) : '–'}
                {l.interest_left !== null && <div className="muted small">{formatMoney(l.interest_left)} more interest</div>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted small">“Done by” assumes you keep paying the same amount each month.</p>
    </div>
  )
}

function PaymentsTable({ title, loans, note }: { title: string; loans: Loan[]; note?: string }) {
  if (loans.length === 0) return null
  return (
    <>
      <h3 className="subhead">{title}</h3>
      {note && <p className="muted small">{note}</p>}
      <div className="table-scroll">
        <table className="spend-table">
          <thead>
            <tr>
              <th scope="col">Loan</th>
              <th scope="col" className="num">Payments found</th>
              <th scope="col" className="num">Paid</th>
              <th scope="col" className="num">Last payment</th>
            </tr>
          </thead>
          <tbody>
            {loans.map((l) => (
              <tr key={l.id}>
                <th scope="row">{l.name}<div className="muted small">{l.lender}</div></th>
                <td className="num">{l.payments}</td>
                <td className="num">{formatMoney(l.paid)}</td>
                <td className="num">{l.last_payment ? formatDate(l.last_payment) : '–'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
