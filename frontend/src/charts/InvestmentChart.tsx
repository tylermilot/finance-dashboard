import { useState, type MouseEvent } from 'react'

import type { DatedAmount } from '../api/types'
import { useTooltip } from '../components/Tooltip'
import { formatChange, formatDate, formatMoney, formatWholeMoney, monthName } from '../lib/format'
import { tickStep } from '../lib/ticks'

const W = 1000
const H = 300
const LEFT = 70
const RIGHT = 24
const TOP = 26 // room for the label above the last value
const BOTTOM = 30
const PLOT = H - TOP - BOTTOM
// Fewer balances than this say too little about the path between them: draw dots, not a line.
const MIN_LINE = 3

const day = (iso: string) => Date.parse(iso) / 86_400_000

/** First days of quarters for a short range, of years for a long one. */
function dateTicks(from: string, to: string): string[] {
  const months = day(to) - day(from) < 500 ? ['01', '04', '07', '10'] : ['01']
  const out: string[] = []
  for (let year = Number(from.slice(0, 4)); year <= Number(to.slice(0, 4)); year++) {
    for (const m of months) out.push(`${year}-${m}-01`)
  }
  return out.filter((d) => d >= from && d <= to)
}

/** The latest amount on or before a day. */
function amountOn(series: DatedAmount[], date: string): number {
  return series.reduce((found, p) => (p.date <= date ? p.amount : found), 0)
}

interface Props {
  name: string
  values: DatedAmount[]
  /** Empty when it isn't known; then only the worth is drawn. */
  putIn: DatedAmount[]
  /** What to call the second line. */
  putInLabel?: string
}

/** What investments were worth over time against the money put in. */
export function InvestmentChart({ name, values, putIn, putInLabel = 'Put in' }: Props) {
  const tooltip = useTooltip()
  const [active, setActive] = useState<string | null>(null)
  const hasLine = values.length >= MIN_LINE
  const last = values[values.length - 1]
  const from = [values[0], ...putIn.slice(0, 1)].map((p) => p.date).sort()[0]
  const to = last.date
  const max = Math.max(...values.map((p) => p.amount), ...putIn.map((p) => p.amount), 1)
  const step = tickStep(max)
  const top = Math.ceil(max / step) * step
  const span = Math.max(day(to) - day(from), 1)
  const x = (iso: string) => LEFT + ((day(iso) - day(from)) / span) * (W - LEFT - RIGHT)
  const y = (amount: number) => TOP + PLOT * (1 - amount / top)
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step)

  // Money goes in on one day, so this line moves in steps.
  const putInPath = `M${x(from)},${y(0)} ${putIn.map((p) => `H${x(p.date)} V${y(p.amount)}`).join(' ')} H${x(to)}`
  const valuePath = values.map((p, i) => `${i ? 'L' : 'M'}${x(p.date)},${y(p.amount)}`).join(' ')
  const stops = hasLine ? values.map((p) => p.date) : [...new Set([...putIn, ...values].map((p) => p.date))].sort()
  const valueOn = (date: string) => values.find((p) => p.date === date)?.amount

  const onMove = (e: MouseEvent<SVGRectElement>) => {
    const box = e.currentTarget.getBoundingClientRect()
    const at = LEFT + ((e.clientX - box.left) / box.width) * (W - LEFT - RIGHT)
    const date = stops.reduce((best, d) => (Math.abs(x(d) - at) < Math.abs(x(best) - at) ? d : best))
    const value = valueOn(date)
    const paid = amountOn(putIn, date)
    setActive(date)
    tooltip.show(
      e,
      <>
        <strong>{formatDate(date)}</strong>
        {value !== undefined && <div><span className="line-key value-key" /> Worth {formatMoney(value)}</div>}
        {putIn.length > 0 && <div><span className="line-key put-in-key" /> {putInLabel} {formatMoney(paid)}</div>}
        {value !== undefined && putIn.length > 0 && <div>Gain {formatChange(value - paid)}</div>}
      </>,
    )
  }
  const activeValue = active === null ? undefined : valueOn(active)

  return (
    <div className="viz-frame">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="lines"
        role="img"
        aria-label={`${name}, ${formatDate(from)} to ${formatDate(to)}: worth ${formatWholeMoney(last.amount)}${putIn.length > 0 ? `, ${putInLabel.toLowerCase()} ${formatWholeMoney(amountOn(putIn, to))}` : ''}.`}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={LEFT} x2={W - RIGHT} y1={y(t)} y2={y(t)} className={t === 0 ? 'axis' : 'gridline'} />
            <text x={LEFT - 10} y={y(t)} dy="0.35em" textAnchor="end" className="tick">{formatWholeMoney(t)}</text>
          </g>
        ))}
        {dateTicks(from, to).map((d) => (
          <text key={d} x={x(d)} y={H - 8} textAnchor="middle" className="tick">
            {`${monthName(Number(d.slice(5, 7)))} ${d.slice(0, 4)}`}
          </text>
        ))}
        {putIn.length > 0 && <path d={putInPath} className="put-in-line" />}
        {hasLine ? (
          <path d={valuePath} className="value-line" />
        ) : (
          values.map((p) => <circle key={p.date} cx={x(p.date)} cy={y(p.amount)} r={5} className="value-dot" />)
        )}
        <text x={x(to)} y={y(last.amount) - 12} textAnchor="end" className="end-label">
          {formatWholeMoney(last.amount)}
        </text>
        {active !== null && (
          <>
            <line x1={x(active)} x2={x(active)} y1={TOP} y2={TOP + PLOT} className="crosshair" />
            {putIn.length > 0 && <circle cx={x(active)} cy={y(amountOn(putIn, active))} r={4} className="put-in-dot" />}
            {activeValue !== undefined && <circle cx={x(active)} cy={y(activeValue)} r={5} className="value-dot" />}
          </>
        )}
        <rect
          x={LEFT} y={TOP} width={W - LEFT - RIGHT} height={PLOT} fill="transparent"
          onMouseMove={onMove}
          onMouseLeave={() => { setActive(null); tooltip.hide() }}
        />
      </svg>
      {tooltip.node}
    </div>
  )
}
