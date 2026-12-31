import { useCallback, useEffect, useRef, useState } from 'react'

import { changeApi } from '../api/client'
import type { LiveAccount, LiveConnection, LiveStatus } from '../api/types'
import { useApi } from '../api/useApi'
import { Panel } from '../components/Panel'
import { useDataSource } from '../context/dataSource'
import { formatDate, formatMoney } from '../lib/format'

const POLL_MS = 4000
/** Between refreshes while Plaid is still fetching a new bank's older transactions. */
const HISTORY_MS = 15000

type Kind = LiveConnection['kind']

export function LiveAccountsPanel() {
  const state = useApi<LiveStatus>('/api/live')
  const { source } = useDataSource()
  return (
    <Panel title="Live accounts" state={state}>
      {(status) =>
        source === 'mock' ? (
          <p className="muted">Switch to Real data to connect your banks.</p>
        ) : status.environment === null ? (
          <Setup />
        ) : (
          <Connected status={status} />
        )
      }
    </Panel>
  )
}

function Setup() {
  return (
    <>
      <p>Connect your banks through Plaid, so new transactions and balances show up without statements.</p>
      <ol className="steps">
        <li>Sign up at <a href="https://dashboard.plaid.com/signup" target="_blank" rel="noreferrer">dashboard.plaid.com</a>.</li>
        <li>Copy your <strong>client ID</strong> and <strong>Sandbox secret</strong> from its Keys page.</li>
        <li>Put them in <code>data/plaid.json</code> (the README shows how), then refresh this page.</li>
      </ol>
    </>
  )
}

function Connected({ status }: { status: LiveStatus }) {
  const { reload } = useDataSource()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { environment, connections, pending, stale } = status
  const real = environment === 'production'
  const full = real && status.logins_used >= status.logins_allowed

  /** Run one change, show what went wrong, and refresh every panel. */
  const run = useCallback(async (change: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await change()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
      reload()
    }
  }, [reload])

  // Once when the page opens, if the last refresh is hours old.
  const checked = useRef(false)
  useEffect(() => {
    if (checked.current) return
    const timer = window.setTimeout(() => {
      checked.current = true
      if (stale) void run(() => changeApi('POST', '/api/live/sync'))
    })
    return () => window.clearTimeout(timer)
  }, [stale, run])

  // While a sign-in page is open, ask whether it is finished.
  const waiting = pending.join()
  useEffect(() => {
    if (!waiting) return
    let stopped = false
    let timer: number
    const ask = async () => {
      try {
        for (const id of waiting.split(',')) {
          const { state } = await changeApi<{ state: string }>('POST', `/api/live/link/${id}/finish`)
          if (state !== 'waiting' && !stopped) reload()
        }
      } catch (err) {
        if (!stopped) setError((err as Error).message)
      }
      if (!stopped) timer = window.setTimeout(ask, POLL_MS)
    }
    timer = window.setTimeout(ask, POLL_MS)
    return () => {
      stopped = true
      window.clearTimeout(timer)
    }
  }, [waiting, reload])

  const fetching = connections.some((c) => !c.history_ready && !c.error)
  useEffect(() => {
    if (!fetching || busy) return
    const timer = window.setTimeout(() => void run(() => changeApi('POST', '/api/live/sync')), HISTORY_MS)
    return () => window.clearTimeout(timer)
  }, [fetching, busy, run])

  const signIn = (body: { kind: Kind } | { connection_id: string; kind?: Kind }) => {
    // Opened right on the click, or the browser would block it as a pop-up.
    const tab = window.open('', '_blank')
    if (tab) tab.opener = null
    void run(async () => {
      try {
        const { url } = await changeApi<{ url: string }>('POST', '/api/live/link', body)
        if (!tab) throw new Error('Your browser blocked the sign-in page. Allow pop-ups for this page and try again')
        tab.location.href = url
      } catch (err) {
        tab?.close()
        throw err
      }
    })
  }

  const connect = (kind: Kind) => {
    const left = status.logins_allowed - status.logins_used
    if (real && !window.confirm(`This uses 1 of your ${left} logins left on Plaid's free plan, for good. Continue?`)) return
    signIn({ kind })
  }

  const disconnect = (c: LiveConnection) => {
    const cost = real ? ' Plaid does not give the login back.' : ''
    if (!window.confirm(`Disconnect ${c.institution} and delete its live data here?${cost}`)) return
    void run(() => changeApi('DELETE', `/api/live/connections/${encodeURIComponent(c.id)}`))
  }

  const undecided = real ? connections.flatMap((c) => c.accounts).filter((a) => a.use_as === null).length : 0

  return (
    <>
      {!real && (
        <p className="muted">
          Test mode with Plaid's made-up banks. Nothing here counts in the other panels. Sign in with user_good and pass_good.
        </p>
      )}
      {undecided > 0 && (
        <div className="alert">
          <strong>⚠ {undecided === 1 ? '1 account needs' : `${undecided} accounts need`} a choice below before counting</strong>
        </div>
      )}
      <div className="controls">
        <button type="button" className="button" disabled={busy || full} onClick={() => connect('bank')}>Connect a bank or card</button>
        <button type="button" className="button" disabled={busy || full} onClick={() => connect('investments')}>Connect investments</button>
        {connections.length > 0 && (
          <button type="button" className="button" disabled={busy} onClick={() => run(() => changeApi('POST', '/api/live/sync'))}>
            {busy ? 'Working…' : 'Refresh now'}
          </button>
        )}
      </div>
      {real && <p className="muted small">{status.logins_used} of {status.logins_allowed} logins used on Plaid's free plan.</p>}
      {waiting && <p className="muted">Waiting for you to finish signing in on the other tab…</p>}
      {error && <p className="error">{error}</p>}
      {connections.map((c) => (
        <ConnectionTable
          key={c.id} connection={c} status={status} busy={busy}
          onSignIn={(kind) => signIn({ connection_id: c.id, kind })} onDisconnect={() => disconnect(c)}
          onChoose={(account, use_as) =>
            run(() => changeApi('POST', `/api/live/connections/${encodeURIComponent(c.id)}/accounts/${encodeURIComponent(account.id)}`, { use_as }))
          }
        />
      ))}
    </>
  )
}

interface ConnectionProps {
  connection: LiveConnection
  status: LiveStatus
  busy: boolean
  /** kind: to allow reading that too. */
  onSignIn: (kind?: Kind) => void
  onDisconnect: () => void
  onChoose: (account: LiveAccount, useAs: string) => void
}

function ConnectionTable({ connection: c, status, busy, onSignIn, onDisconnect, onChoose }: ConnectionProps) {
  const taken = new Set(status.connections.flatMap((x) => x.accounts).map((a) => a.use_as))
  return (
    <>
      <div className="graph-head">
        <h3 className="subhead">{c.institution}</h3>
        <button type="button" className="link-button" disabled={busy} onClick={onDisconnect}>Disconnect</button>
      </div>
      {c.error && (
        <p className="error">
          {c.error}.{' '}
          {c.needs_login && <button type="button" className="link-button" disabled={busy} onClick={() => onSignIn()}>Sign in again</button>}
        </p>
      )}
      {c.accounts.length === 0 && c.lists_investments && (
        <>
          <p>This login has investment accounts, which need your permission. It uses no new login.</p>
          <p><button type="button" className="button" disabled={busy} onClick={() => onSignIn('investments')}>Allow investments</button></p>
        </>
      )}
      {c.accounts.length > 0 && <div className="table-scroll">
        <table className="spend-table">
          <thead>
            <tr>
              <th scope="col">Account</th>
              <th scope="col" className="num">Balance</th>
              <th scope="col">Counts as</th>
            </tr>
          </thead>
          <tbody>
            {c.accounts.map((a) => (
              <tr key={a.id}>
                <th scope="row">
                  {a.name}
                  {a.mask && <div className="muted small">ending in {a.mask}</div>}
                </th>
                <td className="num">{a.balance === null ? '–' : formatMoney(a.balance)}</td>
                <td>
                  <select
                    aria-label={`What ${a.name} counts as`} value={a.use_as ?? ''} disabled={busy}
                    onChange={(e) => onChoose(a, e.target.value)}
                  >
                    {a.use_as === null && <option value="" disabled>Choose…</option>}
                    {status.statement_accounts
                      .filter((s) => a.could_be.includes(s.id) && (s.id === a.use_as || !taken.has(s.id)))
                      .map((s) => <option key={s.id} value={s.id}>{s.name} · {s.institution}</option>)}
                    <option value="new">A new account</option>
                    <option value="skip">Don't count it</option>
                  </select>
                  {a.statements_until && <div className="muted small">live after {formatDate(a.statements_until)}, statements before</div>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>}
      <p className="muted small">
        {c.last_sync ? `Refreshed ${new Date(c.last_sync).toLocaleString()}. ` : 'Not refreshed yet. '}
        {!c.history_ready && !c.error && 'Plaid is still fetching older transactions. This page keeps checking.'}
      </p>
    </>
  )
}
