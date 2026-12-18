import type { ReactNode } from 'react'

import { useTooltip } from '../components/Tooltip'
import { formatMoney, formatPercent, formatWholeMoney } from '../lib/format'
import type { Slice } from '../lib/categoryColors'

const W = 1000
const LEFT = 120 // room for the source label
const RIGHT = 210 // room for leaf labels
const NODE = 14
const GAP = 10 // between categories
const CHILD_GAP = 3 // between subcategories of one category
const PLOT_H = 440
const LINE = 14 // px a label line needs; nodes with less room show their label on hover

interface Node {
  key: string
  name: string
  amount: number
  color: string
  x: number
  y: number
  h: number
  /** Path shown in the tooltip, e.g. "Food > Groceries". */
  label: string
}

interface Link {
  key: string
  from: Node
  to: Node
  y0: number // top at the source end
  y1: number // top at the target end
  h: number
  color: string
}

function ribbon(l: Link): string {
  const xa = l.from.x + NODE
  const xb = l.to.x
  const mid = (xa + xb) / 2
  return [
    `M${xa},${l.y0}`,
    `C${mid},${l.y0} ${mid},${l.y1} ${xb},${l.y1}`,
    `L${xb},${l.y1 + l.h}`,
    `C${mid},${l.y1 + l.h} ${mid},${l.y0 + l.h} ${xa},${l.y0 + l.h}`,
    'Z',
  ].join(' ')
}

function layout(slices: Slice[], total: number) {
  const x0 = LEFT
  const x2 = W - RIGHT
  const x1 = (x0 + x2) / 2
  const k = (PLOT_H - GAP * Math.max(slices.length - 1, 0)) / total

  const source: Node = { key: 'total', name: 'Spent', amount: total, color: 'var(--viz-source)', x: x0, y: 0, h: total * k, label: 'All spending' }
  source.y = (PLOT_H - source.h) / 2

  const nodes: Node[] = [source]
  const links: Link[] = []
  let y = 0
  let sourceY = source.y
  let childY = 0
  for (const s of slices) {
    const cat: Node = { key: s.name, name: s.name, amount: s.amount, color: s.color, x: x1, y, h: s.amount * k, label: s.name }
    nodes.push(cat)
    links.push({ key: `total>${s.name}`, from: source, to: cat, y0: sourceY, y1: y, h: cat.h, color: s.color })
    sourceY += cat.h

    // Other splits into the categories folded into it; the rest into their subcategories.
    const children = s.members ?? s.subcategories
    const childSum = children.reduce((sum, c) => sum + c.amount, 0)
    const fit = childSum > s.amount ? s.amount / childSum : 1 // a refunded subcategory can't overflow its parent
    let outY = cat.y
    childY = Math.max(childY, cat.y)
    for (const c of children) {
      const h = c.amount * fit * k
      const child: Node = {
        key: `${s.name}>${c.name}`, name: c.name, amount: c.amount, color: s.color,
        x: x2, y: childY, h, label: s.members ? c.name : `${s.name} > ${c.name}`,
      }
      nodes.push(child)
      links.push({ key: child.key, from: cat, to: child, y0: outY, y1: childY, h, color: s.color })
      outY += h
      childY += h + CHILD_GAP
    }
    y += cat.h + GAP
  }
  const height = Math.max(PLOT_H, ...nodes.map((n) => n.y + n.h)) + 4
  return { nodes, links, height }
}

/** Total spending flowing into categories, then into subcategories. */
export function SankeyChart({ slices, total }: { slices: Slice[]; total: number }) {
  const tooltip = useTooltip()
  const { nodes, links, height } = layout(slices, total)

  const tipFor = (label: string, amount: number): ReactNode => (
    <>
      <strong>{label}</strong>
      <div>
        {formatMoney(amount)} · {formatPercent(amount / total)} of spending
      </div>
    </>
  )

  return (
    <div className="viz-frame sankey-frame">
      <svg
        viewBox={`0 -4 ${W} ${height + 4}`}
        className="sankey"
        role="img"
        aria-label="Spending flowing from the total into each category and its subcategories. The table view lists the same amounts."
      >
        <g>
          {links.map((l) => (
            <path
              key={l.key}
              d={ribbon(l)}
              fill={l.color}
              className="sankey-link"
              onMouseMove={(e) => tooltip.show(e, tipFor(l.to.label, l.to.amount))}
              onMouseLeave={tooltip.hide}
            />
          ))}
        </g>
        <g>
          {nodes.map((n) => (
            <rect
              key={n.key}
              x={n.x}
              y={n.y}
              width={NODE}
              height={Math.max(n.h, 1)}
              rx={2}
              fill={n.color}
              className="sankey-node"
              onMouseMove={(e) => tooltip.show(e, tipFor(n.label, n.amount))}
              onMouseLeave={tooltip.hide}
            />
          ))}
        </g>
        <g className="sankey-labels">
          {nodes.map((n) =>
            n.key === 'total' ? (
              <text key={n.key} x={n.x - 10} y={n.y + n.h / 2} textAnchor="end">
                <tspan x={n.x - 10} dy="-0.2em" className="label-strong">Spent</tspan>
                <tspan x={n.x - 10} dy="1.25em">{formatWholeMoney(n.amount)}</tspan>
              </text>
            ) : n.h + (n.x === W - RIGHT ? CHILD_GAP : GAP) >= LINE ? (
              <text key={n.key} x={n.x + NODE + 6} y={n.y + n.h / 2} dy="0.35em">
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
