import { formatChange, formatPercent } from '../lib/format'

/** A gain or loss in dollars and as a share of what was paid. */
export function Gain({ gain, paid }: { gain: number; paid: number }) {
  return (
    <span className={gain < 0 ? 'negative' : 'positive'}>
      {formatChange(gain)}
      {paid > 0 && ` (${gain < 0 ? '−' : '+'}${formatPercent(Math.abs(gain) / paid)})`}
    </span>
  )
}
