import { useState } from 'react'

import type { Spending } from '../api/types'
import { useApi } from '../api/useApi'
import { PieChart } from '../charts/PieChart'
import { SankeyChart } from '../charts/SankeyChart'
import { SpendingTable } from '../charts/SpendingTable'
import { Panel } from '../components/Panel'
import { foldIntoSlices } from '../lib/categoryColors'
import { formatMoney, monthName } from '../lib/format'

type View = 'pie' | 'table'

export function SpendingPanel() {
  const [year, setYear] = useState<number | undefined>()
  const [month, setMonth] = useState<number | undefined>()
  const [view, setView] = useState<View>('pie')
  const state = useApi<Spending>('/api/spending', { year, month })

  return (
    <Panel title="Spending by category" state={state}>
      {(data) => {
        const months = year !== undefined ? (data.months[String(year)] ?? []) : []
        const slices = foldIntoSlices(data.categories, data.color_order)
        const periodLabel =
          year === undefined ? 'all time' : month === undefined ? String(year) : `${monthName(month)} ${year}`
        return (
          <>
            <div className="controls">
              <label>
                <span className="muted">Year</span>
                <select
                  value={year ?? ''}
                  onChange={(e) => {
                    setYear(e.target.value ? Number(e.target.value) : undefined)
                    setMonth(undefined)
                  }}
                >
                  <option value="">All time</option>
                  {data.years.map((y) => (
                    <option key={y} value={y}>{y}</option>
                  ))}
                </select>
              </label>
              <label>
                <span className="muted">Month</span>
                <select
                  value={month ?? ''}
                  disabled={year === undefined}
                  onChange={(e) => setMonth(e.target.value ? Number(e.target.value) : undefined)}
                >
                  <option value="">All months</option>
                  {months.map((m) => (
                    <option key={m} value={m}>{monthName(m)}</option>
                  ))}
                </select>
              </label>
              <div className="segmented" role="group" aria-label="View">
                {(['pie', 'table'] as const).map((v) => (
                  <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}>
                    {v === 'pie' ? 'Pie chart' : 'Table'}
                  </button>
                ))}
              </div>
            </div>

            {data.categories.length === 0 ? (
              <p className="muted">No categorized spending for {periodLabel}.</p>
            ) : (
              <>
                <div className="headline">
                  <div>
                    <div className="big">{formatMoney(data.total)}</div>
                    <div className="muted">spent from take-home pay, {periodLabel}</div>
                  </div>
                  {data.uncategorized > 0 && (
                    <div className="muted small">
                      Not included: {formatMoney(data.uncategorized)} with no category yet
                    </div>
                  )}
                </div>
                {view === 'pie' ? (
                  <PieChart slices={slices} total={data.total} />
                ) : (
                  <SpendingTable categories={data.categories} total={data.total} colorOrder={data.color_order} />
                )}
                <h3 className="subhead">From pay to spending</h3>
                <SankeyChart flow={data.flow} colorOrder={data.color_order} />
              </>
            )}
          </>
        )
      }}
    </Panel>
  )
}
