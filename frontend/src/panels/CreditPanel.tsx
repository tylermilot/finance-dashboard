import type { CardStatus, Credit, CreditFactor } from '../api/types'
import { useApi } from '../api/useApi'
import { Panel } from '../components/Panel'
import { useDataSource } from '../context/dataSource'
import { formatDate, formatMoney, formatMonth, formatPercent, formatWholeMoney } from '../lib/format'
import { OpenedForm, ScoreChange, ScoreForm, ScoreHistory } from './CreditForms'

export function CreditPanel() {
  const state = useApi<Credit>('/api/credit')
  const real = useDataSource().source === 'real'
  return (
    <Panel title="Credit" state={state}>
      {(credit) =>
        credit.cards.length === 0 ? (
          <p className="muted">No credit cards loaded yet for this data source.</p>
        ) : (
          <>
            <UnusedAlert cards={credit.cards} />
            <Headline credit={credit} real={real} />
            {real && <ScoreForm last={credit.score} />}
            {credit.history.length > 0 && <ScoreHistory scores={credit.history} editable={real} />}
            <h3 className="subhead">Last purchase on each card</h3>
            <CardTable cards={credit.cards} />
            <h3 className="subhead">What makes up your score</h3>
            <Factors factors={credit.factors} />
            {real && <OpenedForm cards={credit.cards.filter((c) => c.level !== 'not_yours')} />}
            <p className="muted small">
              The weights are FICO’s; other scores use the same factors with different weights. Ratings come from your
              statements, so your credit report may show more.
            </p>
          </>
        )
      }
    </Panel>
  )
}

const NEEDS_USE: CardStatus['level'][] = ['overdue', 'urgent', 'soon']

function timeLeft(card: CardStatus): string {
  const left = card.days_left ?? 0
  return left <= 0 ? 'a year is up' : left === 1 ? '1 day left' : `${left} days left`
}

function UnusedAlert({ cards }: { cards: CardStatus[] }) {
  const due = cards.filter((c) => NEEDS_USE.includes(c.level))
  if (due.length === 0) return null
  const serious = due.some((c) => c.level !== 'soon')
  return (
    <div className={`alert ${serious ? 'serious' : ''}`} role="status">
      <strong>
        ⚠ {due.length === 1 ? 'Use this card soon' : `Use these ${due.length} cards soon`} so {due.length === 1 ? 'it isn’t' : 'they aren’t'} closed
        for inactivity
      </strong>
      <ul>
        {due.map((c) => (
          <li key={c.id}>
            <strong>{c.name}</strong> ({c.institution}): buy something by {formatDate(c.use_by!)}, {timeLeft(c)}
          </li>
        ))}
      </ul>
    </div>
  )
}

function Headline({ credit: { score, used, limit }, real }: { credit: Credit; real: boolean }) {
  return (
    <div className="headline">
      {score ? (
        <div>
          <div className="big">{score.score}</div>
          <div className="muted">
            {score.band ? `${score.band}, ` : `out of ${score.high}, `}{score.model}{score.source && ` from ${score.source}`}, {formatDate(score.date)}
          </div>
        </div>
      ) : (
        <div>
          <div className="big muted">No score yet</div>
          <div className="muted">{real ? 'Your bank or card app may show it for free, such as Citi’s.' : 'Switch to Real data to add yours.'}</div>
        </div>
      )}
      <dl className="totals">
        {score?.change != null && (
          <>
            <dt>Since the last score</dt>
            <dd><ScoreChange change={score.change} /> points</dd>
          </>
        )}
        {limit > 0 && (
          <>
            <dt>Credit used</dt>
            <dd>{formatPercent(used / limit)}</dd>
            <dt>Total limit</dt>
            <dd>{formatWholeMoney(limit)}</dd>
          </>
        )}
      </dl>
    </div>
  )
}

const LEVELS: Record<CardStatus['level'], string> = {
  ok: '✓ Fine', soon: '⚠ Use soon', urgent: '⚠ Use now', overdue: '⚠ Over a year', unknown: '? No purchase found',
  not_yours: 'Authorized user',
}
const LEVEL_TONES: Record<CardStatus['level'], string> = {
  ok: 'good', soon: 'warn', urgent: 'bad', overdue: 'bad', unknown: 'none', not_yours: 'none',
}

function CardTable({ cards }: { cards: CardStatus[] }) {
  return (
    <div className="table-scroll">
      <table className="spend-table">
        <thead>
          <tr>
            <th scope="col">Card</th>
            <th scope="col">Last purchase</th>
            <th scope="col" className="num">How long ago</th>
            <th scope="col" className="num">Use by</th>
            <th scope="col" className="num">Credit used</th>
            <th scope="col">Status</th>
          </tr>
        </thead>
        <tbody>
          {cards.map((c) => (
            <tr key={c.id}>
              <th scope="row">
                {c.name}
                <div className="muted small">{c.institution}{c.since_known && c.since && `, since ${formatMonth(c.since)}`}</div>
              </th>
              <td>
                {c.last_used ? formatDate(c.last_used) : '–'}
                {c.last_amount !== null && <div className="muted small clip">{formatMoney(c.last_amount)}, {c.last_purchase}</div>}
              </td>
              <td className="num">
                {c.days_since === null ? '–' : `${c.days_since} days`}
                {c.known_until && <div className="muted small">seen to {formatDate(c.known_until)}</div>}
              </td>
              <td className="num">{c.use_by ? formatDate(c.use_by) : '–'}</td>
              <td className="num">
                {c.limit && c.balance !== null ? formatPercent(Math.max(c.balance, 0) / c.limit) : '–'}
                {c.limit !== null && <div className="muted small">of {formatWholeMoney(c.limit)}</div>}
              </td>
              <td><span className={`pill ${LEVEL_TONES[c.level]}`}>{LEVELS[c.level]}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted small">
        “Seen to” is the newest statement loaded for the card, so a later purchase won’t show yet. Payments and fees don’t count
        as use. There is no set rule for when a card gets closed; a year is a common one.
      </p>
    </div>
  )
}

const RATINGS: Record<CreditFactor['rating'], [string, string]> = {
  good: ['good', '✓ Good'], okay: ['warn', '● Okay'], improve: ['bad', '⚠ Needs work'], unknown: ['none', '? Need more info'],
}

function Factors({ factors }: { factors: CreditFactor[] }) {
  return (
    <ul className="factors">
      {factors.map((f) => {
        const [tone, label] = RATINGS[f.rating]
        return (
          <li key={f.name}>
            <div className="factor-head">
              <span><strong>{f.name}</strong> <span className="muted">{f.weight}% of your score</span></span>
              <span className={`pill ${tone}`}>{label}</span>
            </div>
            <div className="weight" aria-hidden="true"><div style={{ width: `${f.weight}%` }} /></div>
            <div>{f.finding}</div>
            <div className="muted"><strong>What to do:</strong> {f.action}</div>
          </li>
        )
      })}
    </ul>
  )
}
