import { useState } from 'react'

import type { InvestmentAccount, Investments } from '../api/types'
import { useApi } from '../api/useApi'
import { InvestmentChart } from '../charts/InvestmentChart'
import { Panel } from '../components/Panel'
import { formatChange, formatDate, formatMoney, formatPercent } from '../lib/format'

export function InvestmentsPanel() {
  const state = useApi<Investments>('/api/investments')
  // The account whose graph is shown; none means all of them together.
  const [selected, setSelected] = useState<string | null>(null)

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
            <AccountsTable
              accounts={data.accounts}
              selected={selected}
              onSelect={(id) => setSelected(id === selected ? null : id)}
            />
            <Graph data={data} selected={data.accounts.find((a) => a.id === selected)} onClear={() => setSelected(null)} />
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

interface TableProps {
  accounts: InvestmentAccount[]
  selected: string | null
  onSelect: (id: string) => void
}

function AccountsTable({ accounts, selected, onSelect }: TableProps) {
  return (
    <div className="table-scroll">
      <table className="spend-table pick-table">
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
            // The button makes the row reachable by keyboard; its click bubbles up to the row.
            <tr key={a.id} className={a.id === selected ? 'picked' : ''} onClick={() => onSelect(a.id)}>
              <th scope="row">
                <button type="button" aria-pressed={a.id === selected}>{a.name}</button>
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

function Graph({ data, selected, onClear }: { data: Investments; selected?: InvestmentAccount; onClear: () => void }) {
  const { values, put_in_history: putIn } = selected ?? data
  const name = selected?.name ?? 'All accounts'
  return (
    <>
      <div className="graph-head">
        <h3 className="subhead">{name}: worth vs. put in</h3>
        {selected && <button type="button" className="link-button" onClick={onClear}>Show all accounts</button>}
      </div>
      {values.length === 0 || putIn.length === 0 ? (
        <p className="muted">No money going in is on record for this account, so there is nothing to compare.</p>
      ) : (
        <>
          <ul className="chart-key">
            <li><span className="line-key value-key" /> Worth</li>
            <li><span className="line-key put-in-key" /> Put in</li>
          </ul>
          <InvestmentChart key={selected?.id ?? 'all'} name={name} values={values} putIn={putIn} />
          <p className="muted small">
            {selected
              ? values.length < 3 && 'Dots mark the only balances on record for this account.'
              : 'All accounts added up at each month’s end, estimated between statements. Click an account above to see its own graph.'}
          </p>
        </>
      )}
    </>
  )
}
