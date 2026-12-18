import { useState } from 'react'

import { useTooltip } from '../components/Tooltip'
import { formatMoney, formatPercent } from '../lib/format'
import type { Slice } from '../lib/categoryColors'

const SIZE = 240
const R = SIZE / 2

function point(angle: number, radius = R): [number, number] {
  return [R + radius * Math.sin(angle), R - radius * Math.cos(angle)]
}

function slicePath(start: number, end: number): string {
  const [x0, y0] = point(start)
  const [x1, y1] = point(end)
  const large = end - start > Math.PI ? 1 : 0
  return `M${R},${R} L${x0},${y0} A${R},${R} 0 ${large} 1 ${x1},${y1} Z`
}

/** Pie of spending by category, with a legend that carries every name, amount and share. */
export function PieChart({ slices, total }: { slices: Slice[]; total: number }) {
  const tooltip = useTooltip()
  const [active, setActive] = useState<string | null>(null)

  const arcs = slices.reduce<{ slice: Slice; start: number; end: number }[]>((acc, s) => {
    const start = acc.length ? acc[acc.length - 1].end : 0
    return [...acc, { slice: s, start, end: start + (s.amount / total) * 2 * Math.PI }]
  }, [])

  const tip = (s: Slice) => (
    <>
      <strong>{s.name}</strong>
      <div>
        {formatMoney(s.amount)} · {formatPercent(s.amount / total)}
      </div>
      {s.members && (
        <ul className="tip-list">
          {s.members.map((m) => (
            <li key={m.name}>
              {m.name} {formatMoney(m.amount)}
            </li>
          ))}
        </ul>
      )}
    </>
  )

  return (
    <div className="pie-layout viz-frame">
      <svg
        viewBox={`-4 -4 ${SIZE + 8} ${SIZE + 8}`}
        className="pie"
        role="img"
        aria-label={`Spending by category: ${slices.map((s) => `${s.name} ${formatPercent(s.amount / total)}`).join(', ')}`}
      >
        {arcs.length === 1 ? (
          <circle cx={R} cy={R} r={R} fill={arcs[0].slice.color} />
        ) : (
          arcs.map(({ slice, start, end }) => (
            <path
              key={slice.name}
              d={slicePath(start, end)}
              fill={slice.color}
              className={`pie-slice ${active && active !== slice.name ? 'dimmed' : ''}`}
              onMouseMove={(e) => {
                setActive(slice.name)
                tooltip.show(e, tip(slice))
              }}
              onMouseLeave={() => {
                setActive(null)
                tooltip.hide()
              }}
            />
          ))
        )}
      </svg>
      <ul className="legend">
        {slices.map((s) => (
          <li
            key={s.name}
            className={active && active !== s.name ? 'dimmed' : ''}
            onMouseEnter={() => setActive(s.name)}
            onMouseLeave={() => setActive(null)}
          >
            <span className="swatch" style={{ background: s.color }} />
            <span className="legend-name">
              {s.name}
              {s.members && <span className="muted"> ({s.members.length} categories)</span>}
            </span>
            <span className="legend-value">{formatMoney(s.amount)}</span>
            <span className="legend-share muted">{formatPercent(s.amount / total)}</span>
          </li>
        ))}
      </ul>
      {tooltip.node}
    </div>
  )
}
