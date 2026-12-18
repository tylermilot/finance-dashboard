import type { ReactNode } from 'react'

import type { ApiState } from '../api/useApi'

interface PanelProps<T> {
  title: string
  state: ApiState<T>
  children: (data: T) => ReactNode
}

/** Shared frame for every dashboard panel: title, loading and error states. */
export function Panel<T>({ title, state, children }: PanelProps<T>) {
  return (
    <section className="panel">
      <h2>{title}</h2>
      {state.status === 'loading' && <p className="muted">Loading…</p>}
      {state.status === 'error' && (
        <p className="error">Could not load data: {state.error}. Is the backend running?</p>
      )}
      {state.status === 'ready' && children(state.data)}
    </section>
  )
}
