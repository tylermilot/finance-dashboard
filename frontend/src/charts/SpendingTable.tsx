import type { CategorySpend } from '../api/types'
import { categoryColor } from '../lib/categoryColors'
import { formatMoney, formatPercent } from '../lib/format'

/** Every category and subcategory with amount and share; the readable view of the pie. */
export function SpendingTable({ categories, total, colorOrder }: { categories: CategorySpend[]; total: number; colorOrder: string[] }) {
  return (
    <table className="spend-table">
      <thead>
        <tr>
          <th scope="col">Category</th>
          <th scope="col" className="num">Amount</th>
          <th scope="col" className="num">Share</th>
        </tr>
      </thead>
      <tbody>
        {categories.flatMap((c) => [
          <tr key={c.name} className="cat-row">
            <th scope="row">
              <span className="swatch" style={{ background: categoryColor(c.name, colorOrder) }} />
              {c.name}
            </th>
            <td className="num">{formatMoney(c.amount)}</td>
            <td className="num">{formatPercent(c.amount / total)}</td>
          </tr>,
          ...c.subcategories.map((s) => (
            <tr key={`${c.name}/${s.name}`} className="sub-row">
              <th scope="row">{s.name}</th>
              <td className="num">{formatMoney(s.amount)}</td>
              <td className="num muted">{formatPercent(s.amount / total)}</td>
            </tr>
          )),
        ])}
      </tbody>
      <tfoot>
        <tr>
          <th scope="row">Total</th>
          <td className="num">{formatMoney(total)}</td>
          <td className="num">100%</td>
        </tr>
      </tfoot>
    </table>
  )
}
