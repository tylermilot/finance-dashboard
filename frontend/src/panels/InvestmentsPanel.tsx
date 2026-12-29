import type { InvestmentAccount, Investments } from '../api/types'
import { useApi } from '../api/useApi'
import { InvestmentChart } from '../charts/InvestmentChart'
import { Panel } from '../components/Panel'
import { formatChange, formatDate, formatMoney, formatPercent } from '../lib/format'

export function InvestmentsPanel() {
  const state = useApi<Investments>('/api/investments')

  return (
    <Panel title="Investments" state={state}>
      {(data) =>
        data.accounts.length === 0 ? (
          <p className="muted">No investment accounts loaded yet for this data source.</p>
        ) : (
          <>
            <div className="headline">
              <div>
                <div className="big">{formatMoney(data.value)}</div>
                <div className="muted">worth now, all investment accounts</div>
              </div>
              <dl className="totals">
                <dt>Put in</dt>
                <dd>{formatMoney(data.put_in)}</dd>
                <dt>Gain</dt>
                <dd><Gain gain={data.gain} putIn={data.put_in} /></dd>
              </dl>
            </div>
            <AccountsTable accounts={data.accounts} />
            <History accounts={data.accounts.filter((a) => a.history.length > 0)} />
          </>
        )
      }
    </Panel>
  )
}

function Gain({ gain, putIn }: { gain: number; putIn: number }) {
  return (
    <span className={gain < 0 ? 'negative' : 'positive'}>
      {formatChange(gain)}
      {putIn > 0 && ` (${gain < 0 ? '−' : '+'}${formatPercent(Math.abs(gain) / putIn)})`}
    </span>
  )
}

function AccountsTable({ accounts }: { accounts: InvestmentAccount[] }) {
  return (
    <div className="table-scroll">
      <table className="spend-table">
        <thead>
          <tr>
            <th scope="col">Account</th>
            <th scope="col" className="num">Put in</th>
            <th scope="col" className="num">Worth now</th>
            <th scope="col" className="num">Gain</th>
          </tr>
        </thead>
        <tbody>
          {accounts.map((a) => (
            <tr key={a.id}>
              <th scope="row">
                {a.name}
                <div className="muted small">{a.institution}, as of {formatDate(a.as_of)}</div>
              </th>
              <td className="num">
                {a.put_in === null ? <span className="muted">not on record</span> : formatMoney(a.put_in)}
                {a.from_employer > 0 && (
                  <div className="muted small">
                    you {formatMoney(a.from_you)} + employer {formatMoney(a.from_employer)}
                  </div>
                )}
              </td>
              <td className="num">{formatMoney(a.value)}</td>
              <td className="num">{a.gain === null || a.put_in === null ? '–' : <Gain gain={a.gain} putIn={a.put_in} />}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function History({ accounts }: { accounts: InvestmentAccount[] }) {
  if (accounts.length === 0) return null
  const points = accounts.flatMap((a) => a.history)
  const max = Math.max(...points.flatMap((p) => [p.value, p.put_in]))
  const dates = points.map((p) => p.date).sort()
  return (
    <>
      <h3 className="subhead">Worth vs. put in, over time</h3>
      <ul className="chart-key">
        <li><span className="line-key value-key" /> Worth</li>
        <li><span className="line-key put-in-key" /> Put in</li>
      </ul>
      <div className="chart-pair">
        {accounts.map((a) => (
          <figure key={a.id}>
            <figcaption>{a.name}</figcaption>
            <InvestmentChart name={a.name} points={a.history} max={max} from={dates[0]} to={dates[dates.length - 1]} />
          </figure>
        ))}
      </div>
    </>
  )
}
