import { useState } from 'react'

import type { AccountHoldings, HeldNow, Holdings } from '../api/types'
import { useApi } from '../api/useApi'
import { InvestmentChart } from '../charts/InvestmentChart'
import { Gain } from '../components/Gain'
import { Panel } from '../components/Panel'
import { formatDate, formatMoney, formatPercent } from '../lib/format'

const KINDS: Record<HeldNow['kind'], string> = { stock: 'Stock', etf: 'ETF', fund: 'Fund', cash: 'Cash' }

export function HoldingsPanel() {
  const state = useApi<Holdings>('/api/holdings')
  return (
    <Panel title="Holdings" state={state}>
      {(data) =>
        data.accounts.length === 0 ? (
          <p className="muted">No brokerage holdings loaded yet for this data source.</p>
        ) : (
          data.accounts.map((a) => <Account key={a.id} account={a} />)
        )
      }
    </Panel>
  )
}

function Account({ account }: { account: AccountHoldings }) {
  // The holding whose graph is shown; none means the whole account.
  const [selected, setSelected] = useState<string | null>(null)
  const held = account.holdings.find((h) => h.symbol === selected)
  const { values, costs } = held ?? account
  return (
    <>
      <div className="headline">
        <div>
          <div className="big">{formatMoney(account.value)}</div>
          <div className="muted">{account.name}, {account.institution}, as of {formatDate(account.as_of)}</div>
        </div>
        <dl className="totals">
          <dt>Cost</dt>
          <dd>{formatMoney(account.cost)}</dd>
          <dt>Gain</dt>
          <dd><Gain gain={account.gain} paid={account.cost} /></dd>
          <dt>Expected dividends a year</dt>
          <dd>{formatMoney(account.yearly_income)}</dd>
        </dl>
      </div>
      <HoldingsTable
        holdings={account.holdings}
        selected={selected}
        onSelect={(symbol) => setSelected(symbol === selected ? null : symbol)}
      />
      {values.length > 0 && (
        <>
          <div className="graph-head">
            <h3 className="subhead">{held?.name ?? 'All holdings'}: worth vs. cost</h3>
            {held && <button type="button" className="link-button" onClick={() => setSelected(null)}>Show all holdings</button>}
          </div>
          <ul className="chart-key">
            <li><span className="line-key value-key" /> Worth</li>
            <li><span className="line-key put-in-key" /> Cost</li>
          </ul>
          <InvestmentChart
            key={held?.symbol ?? 'all'} name={held?.name ?? account.name} values={values} putIn={costs} putInLabel="Cost"
          />
        </>
      )}
      <p className="muted small">
        {!held && 'Click a holding with a cost to see its own graph. '}
        Cost includes dividends that bought more shares, so the gain here can be smaller than under Investments.
      </p>
    </>
  )
}

interface TableProps {
  holdings: HeldNow[]
  selected: string | null
  onSelect: (symbol: string) => void
}

function HoldingsTable({ holdings, selected, onSelect }: TableProps) {
  return (
    <div className="table-scroll">
      <table className="spend-table pick-table">
        <thead>
          <tr>
            <th scope="col">Holding</th>
            <th scope="col" className="num">Shares</th>
            <th scope="col" className="num">Worth</th>
            <th scope="col" className="num">Cost</th>
            <th scope="col" className="num">Gain</th>
          </tr>
        </thead>
        <tbody>
          {holdings.map((h) => {
            const name = <>{h.name}</>
            const label = <div className="muted small">{h.symbol} · {KINDS[h.kind]}</div>
            const cells = (
              <>
                <td className="num">
                  {h.quantity.toLocaleString('en-US')}
                  <div className="muted small">at {formatMoney(h.price)}</div>
                </td>
                <td className="num">
                  {formatMoney(h.value)}
                  <div className="muted small">{h.share < 0.005 ? 'under 1%' : formatPercent(h.share)} of account</div>
                </td>
                <td className="num">
                  {h.cost === null ? '–' : formatMoney(h.cost)}
                  {h.cost !== null && h.quantity > 0 && <div className="muted small">{formatMoney(h.cost / h.quantity)} a share</div>}
                </td>
                <td className="num">{h.gain === null || h.cost === null ? '–' : <Gain gain={h.gain} paid={h.cost} />}</td>
              </>
            )
            return h.values.length === 0 ? (
              <tr key={h.symbol} className="plain"><th scope="row">{name}{label}</th>{cells}</tr>
            ) : (
              // The button makes the row reachable by keyboard; its click bubbles up to the row.
              <tr key={h.symbol} className={h.symbol === selected ? 'picked' : ''} onClick={() => onSelect(h.symbol)}>
                <th scope="row"><button type="button" aria-pressed={h.symbol === selected}>{name}</button>{label}</th>
                {cells}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
