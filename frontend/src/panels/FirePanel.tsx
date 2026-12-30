import { useState } from 'react'

import type { Fire } from '../api/types'
import { useApi } from '../api/useApi'
import { FireChart } from '../charts/FireChart'
import { Panel } from '../components/Panel'
import { useDataSource } from '../context/dataSource'
import { fireNumber, MAX_YEARS, milestones, project, yearEarlier, type Assumptions, type Milestone } from '../lib/fire'
import { formatDate, formatMoney, formatMonth, formatPercent, formatWholeMoney } from '../lib/format'

const GROWTH = 5
const WITHDRAWAL = 4
/** How far the return is moved each way to show how much the date depends on it. */
const GROWTH_RANGE = 2

/** What was typed into each box, as text; a box left out or blank uses its default. */
type Typed = Partial<Record<keyof Assumptions, string>>

export function FirePanel() {
  const state = useApi<Fire>('/api/fire')
  const { source } = useDataSource()
  return (
    <Panel title="FIRE" state={state}>
      {(data) =>
        data.history.length === 0 ? (
          <p className="muted">No investment accounts loaded yet for this data source.</p>
        ) : (
          <Calculator key={source} data={data} storageKey={`fire:${source}`} />
        )
      }
    </Panel>
  )
}

// Kept in this browser only, separately for mock and real data.
function load(key: string): Typed {
  try {
    return JSON.parse(localStorage.getItem(key) ?? '{}') as Typed
  } catch {
    return {}
  }
}

function Calculator({ data, storageKey }: { data: Fire; storageKey: string }) {
  const [typed, setTyped] = useState<Typed>(() => load(storageKey))
  const save = (next: Typed) => {
    setTyped(next)
    localStorage.setItem(storageKey, JSON.stringify(next))
  }

  const defaults: Assumptions = {
    spending: Math.round(data.yearly_spending),
    added: Math.round(data.added_by_you + data.added_by_employer),
    growth: GROWTH,
    withdrawal: WITHDRAWAL,
    birthYear: null,
  }
  const thisYear = Number(data.history[data.history.length - 1].date.slice(0, 4))
  const read = (name: keyof Assumptions, min: number, max: number) => {
    const n = Number(typed[name])
    return typed[name]?.trim() && n >= min && n <= max ? n : null
  }
  const used: Assumptions = {
    spending: read('spending', 1, 1e8) ?? defaults.spending,
    added: read('added', 0, 1e8) ?? defaults.added,
    growth: read('growth', -10, 20) ?? defaults.growth,
    withdrawal: read('withdrawal', 0.5, 20) ?? defaults.withdrawal,
    birthYear: read('birthYear', thisYear - 110, thisYear),
  }

  const field = (name: keyof Assumptions, label: string, step: number) => (
    <label>
      <span>{label}</span>
      <input
        type="number" step={step} value={typed[name] ?? defaults[name] ?? ''}
        placeholder={String(defaults[name] ?? 'optional')}
        onChange={(e) => save({ ...typed, [name]: e.target.value })}
      />
    </label>
  )

  return (
    <>
      {used.spending > 0 ? (
        <Result data={data} used={used} />
      ) : (
        <p className="muted">No spending is on record, so enter what a year costs you to get started.</p>
      )}
      <div className="graph-head">
        <h3 className="subhead">Assumptions</h3>
        {Object.keys(typed).length > 0 && (
          <button type="button" className="link-button" onClick={() => save({})}>Back to my numbers</button>
        )}
      </div>
      <div className="controls">
        {field('spending', 'Spending a year ($)', 1000)}
        {field('added', 'Added a year ($)', 1000)}
        {field('growth', 'Return after inflation (%)', 0.5)}
        {field('withdrawal', 'Withdrawn a year (%)', 0.25)}
        {field('birthYear', 'Birth year', 1)}
      </div>
      <p className="muted small">
        {data.year_from && data.year_to && (
          <>
            From {formatMonth(data.year_from)} to {formatMonth(data.year_to)} you spent {formatMoney(data.yearly_spending)} and
            added {formatMoney(data.added_by_you)}, plus {formatMoney(data.added_by_employer)} from your employer.{' '}
          </>
        )}
        Everything is in today's dollars. Spending leaves out taxes and anything your job pays for, like health insurance,
        so add those if you would pay them yourself. This is an estimate, not advice: real returns go up and down.
      </p>
    </>
  )
}

function Result({ data, used }: { data: Fire; used: Assumptions }) {
  const target = fireNumber(used)
  const now = data.history[data.history.length - 1]
  const { points, reached } = project(now, used, target)
  const before = yearEarlier(data.history)
  const at = (growth: number) => {
    const date = project(now, { ...used, growth }, target).reached
    return date === null ? `not within ${MAX_YEARS} years` : date.slice(0, 4)
  }
  const age = (date: string) => (used.birthYear === null ? '' : `, around age ${Number(date.slice(0, 4)) - used.birthYear}`)
  const done = now.amount >= target

  return (
    <>
      <div className="headline">
        <div>
          <div className="big">{formatPercent(Math.floor((now.amount / target) * 100) / 100)}</div>
          <div className="muted">
            of the way{before !== null && `, up from ${formatPercent(Math.floor((before / target) * 100) / 100)} a year earlier`}
          </div>
        </div>
        <dl className="totals">
          <dt>FIRE number</dt>
          <dd>{formatWholeMoney(target)}</dd>
          <dt>Invested, {formatDate(now.date)}</dt>
          <dd>{formatWholeMoney(now.amount)}</dd>
          <dt>Estimated date</dt>
          <dd>{done ? 'Reached' : reached ? `${formatMonth(reached)}${age(reached)}` : `Not within ${MAX_YEARS} years`}</dd>
        </dl>
      </div>
      <ul className="chart-key">
        <li><span className="line-key value-key" /> Invested so far</li>
        {!done && <li><span className="line-key projected-key" /> Projected</li>}
      </ul>
      <FireChart history={data.history} projection={points} target={target} />
      {!done && (
        <p className="muted small">
          With returns of {used.growth - GROWTH_RANGE}% a year instead of {used.growth}%: {at(used.growth - GROWTH_RANGE)}.
          With {used.growth + GROWTH_RANGE}%: {at(used.growth + GROWTH_RANGE)}.
        </p>
      )}
      <Milestones rows={milestones(data.history, points, target)} age={age} />
    </>
  )
}

function Milestones({ rows, age }: { rows: Milestone[]; age: (date: string) => string }) {
  return (
    <>
      <h3 className="subhead">Milestones</h3>
      <div className="table-scroll">
        <table className="spend-table">
          <thead>
            <tr>
              <th scope="col">Milestone</th>
              <th scope="col" className="num">Invested</th>
              <th scope="col" className="num">When</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((m) => (
              <tr key={m.share}>
                <th scope="row">{m.share === 1 ? 'FIRE' : formatPercent(m.share)}</th>
                <td className="num">{formatWholeMoney(m.amount)}</td>
                <td className="num">
                  {m.date === null ? `Not within ${MAX_YEARS} years` : `${m.done ? '✓ ' : 'about '}${formatMonth(m.date)}${age(m.date)}`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
