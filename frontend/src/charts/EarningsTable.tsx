import type { EarningsPeriod } from '../api/types'
import { formatMoney, formatPercent, periodName } from '../lib/format'

function Cells({ p }: { p: EarningsPeriod }) {
  return (
    <>
      <td className="num">{formatMoney(p.regular)}</td>
      <td className="num">{formatMoney(p.bonus)}</td>
      <td className="num">{formatMoney(p.gross)}</td>
      <td className="num">{formatMoney(p.take_home)}</td>
      <td className="num">{p.gross > 0 ? formatPercent(p.take_home / p.gross) : '–'}</td>
      <td className="num">{formatMoney(p.employer_match)}</td>
    </>
  )
}

/** Every period's pay, bonus, take-home and employer match. */
export function EarningsTable({ periods, total }: { periods: EarningsPeriod[]; total: EarningsPeriod }) {
  return (
    <div className="table-scroll">
      <table className="spend-table">
        <thead>
          <tr>
            <th scope="col">{periods[0].month === null ? 'Year' : 'Month'}</th>
            <th scope="col" className="num">Regular</th>
            <th scope="col" className="num">Bonus</th>
            <th scope="col" className="num">Gross pay</th>
            <th scope="col" className="num">Take-home</th>
            <th scope="col" className="num">Kept</th>
            <th scope="col" className="num">401(k) match</th>
          </tr>
        </thead>
        <tbody>
          {periods.map((p) => (
            <tr key={periodName(p)}>
              <th scope="row">
                {periodName(p)}
                {p.from_w2 > 0 && <span className="muted"> (W-2)</span>}
                {p.estimated > 0 && <span className="muted"> (estimated)</span>}
              </th>
              <Cells p={p} />
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row">Total</th>
            <Cells p={total} />
          </tr>
        </tfoot>
      </table>
    </div>
  )
}
