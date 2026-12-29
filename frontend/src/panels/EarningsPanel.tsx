import { useState } from 'react'

import type { Earnings } from '../api/types'
import { useApi } from '../api/useApi'
import { EarningsChart } from '../charts/EarningsChart'
import { EarningsTable } from '../charts/EarningsTable'
import { Panel } from '../components/Panel'
import { formatMoney, formatPercent } from '../lib/format'

type View = 'chart' | 'table'

export function EarningsPanel() {
  const [year, setYear] = useState<number | undefined>()
  const [view, setView] = useState<View>('chart')
  const state = useApi<Earnings>('/api/earnings', { year })

  return (
    <Panel title="Money earned" state={state}>
      {(data) => (
        <>
          <div className="controls">
            <label>
              <span className="muted">Year</span>
              <select value={year ?? ''} onChange={(e) => setYear(e.target.value ? Number(e.target.value) : undefined)}>
                <option value="">All years</option>
                {/* Keep the chosen year listed even if the other data source has no pay for it. */}
                {[...new Set([...data.years, ...(year === undefined ? [] : [year])])].sort().map((y) => (
                  <option key={y} value={y}>{y}</option>
                ))}
              </select>
            </label>
            <div className="segmented" role="group" aria-label="View">
              {(['chart', 'table'] as const).map((v) => (
                <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}>
                  {v === 'chart' ? 'Chart' : 'Table'}
                </button>
              ))}
            </div>
          </div>
          {data.total === null ? (
            <p className="muted">No pay recorded for {year ?? 'this data source'}.</p>
          ) : (
            <>
              <div className="headline">
                <div>
                  <div className="big">{formatMoney(data.total.gross)}</div>
                  <div className="muted">gross pay, {year ?? 'all years'}</div>
                </div>
                <dl className="totals">
                  <dt>Take-home pay</dt>
                  <dd>
                    {formatMoney(data.total.take_home)}
                    {data.total.gross > 0 && ` (${formatPercent(data.total.take_home / data.total.gross)})`}
                  </dd>
                  <dt>Employer 401(k) match, on top</dt>
                  <dd>{formatMoney(data.total.employer_match)}</dd>
                </dl>
              </div>
              {view === 'chart' ? (
                <EarningsChart periods={data.periods} />
              ) : (
                <EarningsTable periods={data.periods} total={data.total} />
              )}
            </>
          )}
        </>
      )}
    </Panel>
  )
}
