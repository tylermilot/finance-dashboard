import { useState, type FormEvent } from 'react'

import { changeApi } from '../api/client'
import type { CardStatus, CreditScore } from '../api/types'
import { useDataSource } from '../context/dataSource'
import { formatDate } from '../lib/format'

const BANKCARD = 'FICO Bankcard Score 8'
/** Where people usually see a score, and which kind it is there. */
const KINDS: { model: string; label: string; from: string; low: number; high: number }[] = [
  { model: BANKCARD, label: 'Citi’s FICO score (Bankcard 8)', from: 'Citi', low: 250, high: 900 },
  { model: 'FICO 8', label: 'FICO 8 (most other banks)', from: '', low: 300, high: 850 },
  { model: 'VantageScore 3.0', label: 'VantageScore 3.0', from: '', low: 300, high: 850 },
  { model: 'VantageScore 4.0', label: 'VantageScore 4.0', from: '', low: 300, high: 850 },
]

/** Today as YYYY-MM-DD where you are, not in UTC. */
const today = () => new Date().toLocaleDateString('en-CA')

/** Runs one change, then refreshes the panels. True when it worked. */
function useChange() {
  const { reload } = useDataSource()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = async (change: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await change()
      reload()
      return true
    } catch (err) {
      setError((err as Error).message)
      return false
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, run }
}

export function ScoreForm({ last }: { last: CreditScore | null }) {
  const [open, setOpen] = useState(false)
  return open ? (
    <ScoreFields last={last} onClose={() => setOpen(false)} />
  ) : (
    <p><button type="button" className="button" onClick={() => setOpen(true)}>Add a score</button></p>
  )
}

function ScoreFields({ last, onClose }: { last: CreditScore | null; onClose: () => void }) {
  const { busy, error, run } = useChange()
  const first = KINDS.find((k) => k.model === last?.model) ?? KINDS[0]
  const [model, setModel] = useState(first.model)
  const [score, setScore] = useState('')
  const [date, setDate] = useState(today)
  const [from, setFrom] = useState(last?.model === first.model ? (last.source ?? '') : first.from)
  const [onTime, setOnTime] = useState('')
  const [applications, setApplications] = useState('')
  const kind = KINDS.find((k) => k.model === model)!

  const pick = (next: string) => {
    setModel(next)
    setFrom(KINDS.find((k) => k.model === next)!.from)
  }
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const number = (text: string) => (text.trim() === '' ? null : Number(text))
    const body = {
      date, model, score: Number(score), source: from.trim() || null,
      on_time_percent: number(onTime), inquiries: number(applications),
    }
    if (await run(() => changeApi('POST', '/api/credit/scores', body))) onClose()
  }

  return (
    <form onSubmit={submit}>
      <h3 className="subhead">Add a score</h3>
      <div className="controls">
        <label>
          <span>Kind of score</span>
          <select value={model} onChange={(e) => pick(e.target.value)}>
            {KINDS.map((k) => <option key={k.model} value={k.model}>{k.label}</option>)}
          </select>
        </label>
        <label>
          <span>Score ({kind.low}–{kind.high})</span>
          <input type="number" required autoFocus min={kind.low} max={kind.high} step={1} value={score} onChange={(e) => setScore(e.target.value)} />
        </label>
        <label>
          <span>Date of the score</span>
          <input type="date" required min="1950-01-01" max={today()} value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label>
          <span>Where you saw it</span>
          <input type="text" maxLength={60} value={from} onChange={(e) => setFrom(e.target.value)} />
        </label>
      </div>
      <p className="muted small">Optional, from your credit report:</p>
      <div className="controls">
        <label>
          <span>Payments on time (%)</span>
          <input type="number" min={0} max={100} step="any" value={onTime} onChange={(e) => setOnTime(e.target.value)} />
        </label>
        <label>
          <span>Credit applications, last 12 months</span>
          <input type="number" min={0} step={1} value={applications} onChange={(e) => setApplications(e.target.value)} />
        </label>
      </div>
      {error && <p className="error">{error}</p>}
      <p className="form-buttons">
        <button type="submit" className="button" disabled={busy}>{busy ? 'Saving…' : 'Save score'}</button>
        <button type="button" className="link-button" disabled={busy} onClick={onClose}>Cancel</button>
      </p>
    </form>
  )
}

/** editable: on real data, where a mistyped score can be removed. */
export function ScoreHistory({ scores, editable }: { scores: CreditScore[]; editable: boolean }) {
  const { busy, error, run } = useChange()
  const remove = (s: CreditScore) => {
    if (!window.confirm(`Remove the ${s.score} from ${formatDate(s.date)}?`)) return
    void run(() => changeApi('DELETE', `/api/credit/scores/${s.date}?${new URLSearchParams({ model: s.model })}`))
  }
  return (
    <>
      <h3 className="subhead">Score history</h3>
      <div className="table-scroll">
        <table className="spend-table">
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col" className="num">Score</th>
              <th scope="col" className="num">Change</th>
              <th scope="col">Kind</th>
              {editable && <th scope="col"><span className="visually-hidden">Remove</span></th>}
            </tr>
          </thead>
          <tbody>
            {scores.map((s) => (
              <tr key={s.date + s.model}>
                <th scope="row">{formatDate(s.date)}</th>
                <td className="num">{s.score}</td>
                <td className="num"><ScoreChange change={s.change} /></td>
                <td>{s.model}{s.source && <div className="muted small">{s.source}</div>}</td>
                {editable && (
                  <td className="num">
                    <button
                      type="button" className="link-button" disabled={busy} onClick={() => remove(s)}
                      aria-label={`Remove the score from ${formatDate(s.date)}`}
                    >
                      Remove
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {error && <p className="error">{error}</p>}
      <p className="muted small">Change is from the last score of the same kind; different kinds can’t be compared.</p>
    </>
  )
}

export function ScoreChange({ change }: { change: number | null }) {
  if (change === null) return <>–</>
  if (change === 0) return <>0</>
  return <span className={change < 0 ? 'negative' : 'positive'}>{change < 0 ? `−${-change}` : `+${change}`}</span>
}

export function OpenedForm({ cards }: { cards: CardStatus[] }) {
  const [open, setOpen] = useState(false)
  const missing = cards.filter((c) => !c.since_known).length
  return open ? (
    <OpenedFields cards={cards} onClose={() => setOpen(false)} />
  ) : (
    <p>
      <button type="button" className="link-button" onClick={() => setOpen(true)}>
        {missing > 0 ? `Add when your cards were opened (${missing} missing)` : 'Change when your cards were opened'}
      </button>
    </p>
  )
}

function OpenedFields({ cards, onClose }: { cards: CardStatus[]; onClose: () => void }) {
  const { busy, error, run } = useChange()
  const [days, setDays] = useState<Record<string, string>>(
    () => Object.fromEntries(cards.map((c) => [c.id, c.since_known && c.since ? c.since : ''])),
  )
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const body = Object.fromEntries(Object.entries(days).map(([id, day]) => [id, day || null]))
    if (await run(() => changeApi('POST', '/api/credit/opened', body))) onClose()
  }
  return (
    <form onSubmit={submit}>
      <h3 className="subhead">When each card was opened</h3>
      <p className="muted small">Your credit report lists these. Leave a card empty if you don’t know.</p>
      <div className="controls">
        {cards.map((c) => (
          <label key={c.id}>
            <span>{c.name}</span>
            <input
              type="date" min="1950-01-01" max={today()} value={days[c.id]}
              onChange={(e) => setDays({ ...days, [c.id]: e.target.value })}
            />
          </label>
        ))}
      </div>
      {error && <p className="error">{error}</p>}
      <p className="form-buttons">
        <button type="submit" className="button" disabled={busy}>{busy ? 'Saving…' : 'Save dates'}</button>
        <button type="button" className="link-button" disabled={busy} onClick={onClose}>Cancel</button>
      </p>
    </form>
  )
}
