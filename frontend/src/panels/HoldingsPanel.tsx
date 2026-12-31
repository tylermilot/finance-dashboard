import { useState } from 'react'

import type { AccountHoldings, HeldNow, Holdings } from '../api/types'
import { useApi } from '../api/useApi'
import { InvestmentChart } from '../charts/InvestmentChart'
import { Gain } from '../components/Gain'
import { Panel } from '../components/Panel'
import { formatDate, formatMoney, formatPercent, formatPrice, formatQuantity } from '../lib/format'

const KINDS: Record<HeldNow['kind'], string> = { stock: 'Stock', etf: 'ETF', fund: 'Fund', crypto: 'Crypto', cash: 'Cash', other: 'Other' }

export function HoldingsPanel() {
  const state = useApi<Holdings>('/api/holdings')
  const [picked, setPicked] = useState<string | null>(null)
  return (
    <Panel title="Holdings" state={state}>
      {({ accounts }) => {
        // The mock and real accounts differ, so a pick may not exist after switching.
        const account = accounts.find((a) => a.id === picked) ?? accounts[0]
        if (!account) return <p className="muted">No holdings loaded yet for this data source.</p>
        return (
          <>
            {accounts.length > 1 && (
              <div className="segmented tabs" role="group" aria-label="Account">
                {accounts.map((a) => (
                  <button key={a.id} type="button" aria-pressed={a.id === account.id} onClick={() => setPicked(a.id)}>
                    {a.name}
                  </button>
                ))}
              </div>
            )}
            <Account key={account.id} account={account} />
          </>
        )
      }}
    </Panel>
  )
}

/** One balance is a dot, not a graph worth opening. */
const hasGraph = (h: HeldNow) => h.values.length > 1

function Account({ account }: { account: AccountHoldings }) {
  // The holding whose graph is shown; none means the whole account.
  const [selected, setSelected] = useState<string | null>(null)
  const held = account.holdings.find((h) => h.symbol === selected)
  const { values, costs } = held ?? account
  const basis = account.basis === 'cost' ? 'Cost' : 'Put in'
  return (
    <>
      <div className="headline">
        <div>
          <div className="big">{formatMoney(account.value)}</div>
          <div className="muted">{account.name}{account.institution !== account.name && `, ${account.institution}`}, as of {formatDate(account.as_of)}</div>
        </div>
        <dl className="totals">
          {account.cost !== null && account.gain !== null && (
            <>
              <dt>{basis}</dt>
              <dd>{formatMoney(account.cost)}</dd>
              <dt>Gain</dt>
              <dd><Gain gain={account.gain} paid={account.cost} /></dd>
            </>
          )}
          {account.yearly_income > 0 && (
            <>
              <dt>Expected dividends a year</dt>
              <dd>{formatMoney(account.yearly_income)}</dd>
            </>
          )}
        </dl>
      </div>
      <HoldingsTable
        holdings={account.holdings}
        showCost={account.basis === 'cost'}
        selected={selected}
        onSelect={(symbol) => setSelected(symbol === selected ? null : symbol)}
      />
      {values.length > 0 && (
        <>
          <div className="graph-head">
            <h3 className="subhead">
              {held?.name ?? 'All holdings'}: worth{costs.length > 0 && ` vs. ${basis.toLowerCase()}`}
            </h3>
            {held && <button type="button" className="link-button" onClick={() => setSelected(null)}>Show all holdings</button>}
          </div>
          <ul className="chart-key">
            <li><span className="line-key value-key" /> Worth</li>
            {costs.length > 0 && <li><span className="line-key put-in-key" /> {basis}</li>}
          </ul>
          <InvestmentChart
            key={held?.symbol ?? 'all'} name={held?.name ?? account.name} values={values} putIn={costs} putInLabel={basis}
          />
        </>
      )}
      <p className="muted small">
        {!held && account.holdings.some(hasGraph) && 'Click a holding to see its own graph. '}
        {account.basis === 'cost'
          ? 'Cost includes dividends that bought more shares, so the gain here can be smaller than under Investments.'
          : 'These statements don’t say what each holding cost, so the gain is for the account as a whole.'}
      </p>
    </>
  )
}

interface TableProps {
  holdings: HeldNow[]
  showCost: boolean
  selected: string | null
  onSelect: (symbol: string) => void
}

function HoldingsTable({ holdings, showCost, selected, onSelect }: TableProps) {
  return (
    <div className="table-scroll">
      <table className="spend-table pick-table">
        <thead>
          <tr>
            <th scope="col">Holding</th>
            <th scope="col" className="num">{holdings.some((h) => h.kind === 'crypto') ? 'Amount' : 'Shares'}</th>
            <th scope="col" className="num">Worth</th>
            {showCost && <th scope="col" className="num">Cost</th>}
            {showCost && <th scope="col" className="num">Gain</th>}
          </tr>
        </thead>
        <tbody>
          {holdings.map((h) => {
            const label = <div className="muted small">{h.symbol === h.name ? '' : `${h.symbol} · `}{KINDS[h.kind]}</div>
            const cells = (
              <>
                <td className="num">
                  {formatQuantity(h.quantity)}
                  <div className="muted small">at {formatPrice(h.price)}</div>
                </td>
                <td className="num">
                  {h.value < 0.005 ? 'under $0.01' : formatMoney(h.value)}
                  <div className="muted small">{h.share < 0.005 ? 'under 1%' : formatPercent(h.share)} of account</div>
                </td>
                {showCost && (
                  <td className="num">
                    {h.cost === null ? '–' : formatMoney(h.cost)}
                    {h.cost !== null && h.quantity > 0 && <div className="muted small">{formatMoney(h.cost / h.quantity)} a share</div>}
                  </td>
                )}
                {showCost && <td className="num">{h.gain === null || h.cost === null ? '–' : <Gain gain={h.gain} paid={h.cost} />}</td>}
              </>
            )
            return hasGraph(h) ? (
              // The button makes the row reachable by keyboard; its click bubbles up to the row.
              <tr key={h.symbol} className={h.symbol === selected ? 'picked' : ''} onClick={() => onSelect(h.symbol)}>
                <th scope="row"><button type="button" aria-pressed={h.symbol === selected}>{h.name}</button>{label}</th>
                {cells}
              </tr>
            ) : (
              <tr key={h.symbol} className="plain"><th scope="row">{h.name}{label}</th>{cells}</tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
