import type { Subscription, Subscriptions } from '../api/types'
import { useApi } from '../api/useApi'
import { Panel } from '../components/Panel'
import { formatDate, formatMoney, formatMonth } from '../lib/format'

export function SubscriptionsPanel() {
  const state = useApi<Subscriptions>('/api/subscriptions')

  return (
    <Panel title="Subscriptions" state={state}>
      {(data) =>
        data.current.length + data.previous.length === 0 ? (
          <p className="muted">
            No subscriptions found. List yours in <code>data/subscriptions.json</code> (the README shows how).
          </p>
        ) : (
          <>
            <div className="headline">
              <div>
                <div className="big">{formatMoney(data.per_month)}</div>
                <div className="muted">a month, with yearly ones spread out</div>
              </div>
              <dl className="totals">
                <dt>A year</dt>
                <dd>{formatMoney(data.per_year)}</dd>
                <dt>Running now</dt>
                <dd>{data.current.length}</dd>
              </dl>
            </div>
            {data.current.length > 0 && <CurrentTable subscriptions={data.current} />}
            {data.previous.length > 0 && <PreviousTable subscriptions={data.previous} />}
            <Notes data={data} />
          </>
        )
      }
    </Panel>
  )
}

function Price({ sub }: { sub: Subscription }) {
  return (
    <>
      {formatMoney(sub.price)}
      <span className="muted"> / {sub.every}</span>
      {sub.shared && <div className="muted small">your share</div>}
    </>
  )
}

function CurrentTable({ subscriptions }: { subscriptions: Subscription[] }) {
  return (
    <>
      <h3 className="subhead">Current</h3>
      <div className="table-scroll">
        <table className="spend-table">
          <thead>
            <tr>
              <th scope="col">Subscription</th>
              <th scope="col" className="num">Price</th>
              <th scope="col" className="num">Per month</th>
              <th scope="col" className="num">Next charge</th>
              <th scope="col" className="num">Paid so far</th>
            </tr>
          </thead>
          <tbody>
            {subscriptions.map((s) => (
              <tr key={s.name}>
                <th scope="row">
                  {s.name}
                  <div className="muted small">since {formatMonth(s.periods[s.periods.length - 1].first)}</div>
                </th>
                <td className="num"><Price sub={s} /></td>
                <td className="num">{formatMoney(s.per_month)}</td>
                <td className="num">
                  {s.next_due && formatDate(s.next_due)}
                  {s.awaiting_statement && <div className="muted small">not on a statement yet</div>}
                </td>
                <td className="num">{formatMoney(s.paid)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

function period({ first, last }: Subscription['periods'][number]): string {
  const [from, to] = [formatMonth(first), formatMonth(last)]
  return from === to ? from : `${from} – ${to}`
}

function PreviousTable({ subscriptions }: { subscriptions: Subscription[] }) {
  return (
    <>
      <h3 className="subhead">Previous</h3>
      <div className="table-scroll">
        <table className="spend-table">
          <thead>
            <tr>
              <th scope="col">Subscription</th>
              <th scope="col" className="num">Last price</th>
              <th scope="col" className="num">Charged</th>
              <th scope="col" className="num">Paid in total</th>
            </tr>
          </thead>
          <tbody>
            {subscriptions.map((s) => (
              <tr key={s.name}>
                <th scope="row">{s.name}</th>
                <td className="num"><Price sub={s} /></td>
                <td className="num">
                  {s.periods.map((p) => (
                    <div key={p.first}>{period(p)}</div>
                  ))}
                </td>
                <td className="num">{formatMoney(s.paid)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

function Notes({ data }: { data: Subscriptions }) {
  return (
    <>
      {data.possible.length > 0 && (
        <>
          <h3 className="subhead">Might be a subscription</h3>
          <p className="muted small">The same amount three months in a row, and not on your list:</p>
          <ul className="small">
            {data.possible.map((p) => (
              <li key={`${p.description}-${p.price}`}>
                {p.description}: {formatMoney(p.price)}, last on {formatDate(p.last)}
              </li>
            ))}
          </ul>
        </>
      )}
      {data.not_found.length > 0 && (
        <p className="muted small">On your list, but no charge found: {data.not_found.join(', ')}</p>
      )}
    </>
  )
}
