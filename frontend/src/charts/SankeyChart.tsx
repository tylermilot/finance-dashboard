import type { ReactNode } from 'react'

import type { Flow, FlowNode } from '../api/types'
import { useTooltip } from '../components/Tooltip'
import { categoryColor } from '../lib/categoryColors'
import { formatMoney, formatPercent, formatWholeMoney } from '../lib/format'

const W = 1000
const LEFT = 120 // room for the first column's labels
const RIGHT = 190 // room for the last column's labels
const NODE = 14
const GAP = 10 // between nodes in a column
const LEAF_GAP = 3 // in the last column, where nodes are many and small
const PLOT_H = 520
const LINE = 14 // px a label needs; nodes with less room show their label on hover

const NEUTRAL: Record<string, string> = {
  income: 'var(--viz-source)',
  take_home: 'var(--viz-source)',
  other_income: 'var(--viz-other-income)',
  savings: 'var(--viz-unspent)', // unspent money of an earlier period
  deduction: 'var(--viz-deduction)',
  unspent: 'var(--viz-unspent)',
}

const SOURCE_LABEL = 34 // px a two-line label in the first column needs

interface Placed extends FlowNode {
  x: number
  y: number
  h: number
  fill: string
}

interface Ribbon {
  key: string
  from: Placed
  to: Placed
  y0: number
  y1: number
  h: number
}

function ribbon(r: Ribbon): string {
  const xa = r.from.x + NODE
  const xb = r.to.x
  const mid = (xa + xb) / 2
  return [
    `M${xa},${r.y0}`,
    `C${mid},${r.y0} ${mid},${r.y1} ${xb},${r.y1}`,
    `L${xb},${r.y1 + r.h}`,
    `C${mid},${r.y1 + r.h} ${mid},${r.y0 + r.h} ${xa},${r.y0 + r.h}`,
    'Z',
  ].join(' ')
}

function layout(flow: Flow, colorOrder: string[]) {
  const columns = Math.max(...flow.nodes.map((n) => n.column)) + 1
  const last = columns - 1
  const gapOf = (c: number) => (c === last && columns > 2 ? LEAF_GAP : GAP)
  const byColumn = Array.from({ length: columns }, (_, c) => flow.nodes.filter((n) => n.column === c))
  // One scale for every column, set by whichever column needs the most room.
  const k = Math.min(
    ...byColumn.map((nodes, c) => {
      const total = nodes.reduce((sum, n) => sum + n.amount, 0)
      return total > 0 ? (PLOT_H - gapOf(c) * Math.max(nodes.length - 1, 0)) / total : Infinity
    }),
  )
  const xOf = (c: number) => LEFT + (c * (W - LEFT - RIGHT)) / Math.max(columns - 1, 1)

  const placed = new Map<string, Placed>()
  const parents = new Map<string, string[]>()
  for (const l of flow.links) parents.set(l.target, [...(parents.get(l.target) ?? []), l.source])

  byColumn.forEach((nodes, c) => {
    let cursor = 0
    const heights = nodes.map((n) => n.amount * k)
    const span = heights.reduce((a, b) => a + b, 0) + gapOf(c) * Math.max(nodes.length - 1, 0)
    if (c === 0) cursor = Math.max((PLOT_H - span) / 2, 0) // the source column sits centered
    nodes.forEach((n, i) => {
      // Start no higher than the node's parent, so ribbons run level or downhill.
      const parentY = Math.min(...(parents.get(n.id) ?? []).map((p) => placed.get(p)?.y ?? 0), Infinity)
      const y = c > 0 && Number.isFinite(parentY) ? Math.max(cursor, parentY) : cursor
      const fill = NEUTRAL[n.color] ?? categoryColor(n.color, colorOrder)
      placed.set(n.id, { ...n, x: xOf(c), y, h: heights[i], fill })
      cursor = y + heights[i] + gapOf(c)
    })
  })

  const outUsed = new Map<string, number>()
  const inUsed = new Map<string, number>()
  const ribbons: Ribbon[] = []
  for (const l of flow.links) {
    const from = placed.get(l.source)
    const to = placed.get(l.target)
    if (!from || !to) continue
    const h = l.amount * k
    const y0 = from.y + (outUsed.get(from.id) ?? 0)
    const y1 = to.y + (inUsed.get(to.id) ?? 0)
    outUsed.set(from.id, (outUsed.get(from.id) ?? 0) + h)
    inUsed.set(to.id, (inUsed.get(to.id) ?? 0) + h)
    ribbons.push({ key: `${l.source}>${l.target}`, from, to, y0, y1, h })
  }

  const nodes = [...placed.values()]
  const height = Math.max(PLOT_H, ...nodes.map((n) => n.y + n.h)) + 4
  // First-column labels sit at their node's middle, moved apart where nodes are too small for that.
  const sources = nodes.filter((n) => n.column === 0)
  const sourceLabelY = new Map<string, number>()
  let lowest = SOURCE_LABEL / 2 - SOURCE_LABEL
  for (const n of sources) {
    lowest = Math.max(n.y + n.h / 2, lowest + SOURCE_LABEL)
    sourceLabelY.set(n.id, lowest)
  }
  let highest = height - SOURCE_LABEL / 2 + SOURCE_LABEL
  for (const n of [...sources].reverse()) {
    highest = Math.min(sourceLabelY.get(n.id) ?? 0, highest - SOURCE_LABEL)
    sourceLabelY.set(n.id, highest)
  }
  // Room for a label: the node plus the gap down to the next node in its column.
  const room = (n: Placed) => n.h + gapOf(n.column)
  return { nodes, ribbons, height, room, sourceLabelY }
}

/** Income flowing into taxes, retirement and take-home pay, then into spending. */
export function SankeyChart({ flow, colorOrder }: { flow: Flow; colorOrder: string[] }) {
  const tooltip = useTooltip()
  if (flow.nodes.length === 0) return null
  const { nodes, ribbons, height, room, sourceLabelY } = layout(flow, colorOrder)
  const base = nodes.filter((n) => n.column === 0).reduce((sum, n) => sum + n.amount, 0)

  const tipFor = (label: string, amount: number): ReactNode => (
    <>
      <strong>{label}</strong>
      <div>
        {formatMoney(amount)} · {formatPercent(amount / base)} of money in
      </div>
    </>
  )

  return (
    <div className="viz-frame sankey-frame">
      <svg
        viewBox={`0 -4 ${W} ${height + 4}`}
        className="sankey"
        role="img"
        aria-label="Income flowing into taxes, retirement, health insurance and take-home pay, then into spending categories and subcategories."
      >
        <g>
          {ribbons.map((r) => (
            <path
              key={r.key}
              d={ribbon(r)}
              fill={r.to.fill}
              className="sankey-link"
              onMouseMove={(e) => tooltip.show(e, tipFor(r.to.label, r.h > 0 ? r.to.amount : 0))}
              onMouseLeave={tooltip.hide}
            />
          ))}
        </g>
        <g>
          {nodes.map((n) => (
            <rect
              key={n.id}
              x={n.x}
              y={n.y}
              width={NODE}
              height={Math.max(n.h, 1)}
              rx={2}
              fill={n.fill}
              className="sankey-node"
              onMouseMove={(e) => tooltip.show(e, tipFor(n.label, n.amount))}
              onMouseLeave={tooltip.hide}
            />
          ))}
        </g>
        <g className="sankey-labels">
          {nodes.map((n) =>
            n.column === 0 ? (
              <text key={n.id} x={n.x - 10} y={sourceLabelY.get(n.id)} textAnchor="end">
                <tspan x={n.x - 10} dy="-0.2em" className="label-strong">{n.name}</tspan>
                <tspan x={n.x - 10} dy="1.25em">{formatWholeMoney(n.amount)}</tspan>
              </text>
            ) : room(n) >= LINE ? (
              <text key={n.id} x={n.x + NODE + 6} y={n.y + n.h / 2} dy="0.35em">
                <tspan className="label-strong">{n.name}</tspan>
                <tspan className="label-muted"> {formatWholeMoney(n.amount)}</tspan>
              </text>
            ) : null,
          )}
        </g>
      </svg>
      {tooltip.node}
    </div>
  )
}
