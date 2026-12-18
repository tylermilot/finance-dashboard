import { useEffect, useState } from 'react'

import { useDataSource } from '../context/dataSource'
import { fetchApi } from './client'

export type ApiState<T> =
  | { status: 'loading' }
  | { status: 'error'; error: string }
  | { status: 'ready'; data: T }

type Settled<T> = { key: string } & ({ ok: true; data: T } | { ok: false; error: string })

/** Fetch an API path for the currently selected data source; refetches when the toggle flips. */
export function useApi<T>(path: string): ApiState<T> {
  const { source } = useDataSource()
  const key = `${source}:${path}`
  const [settled, setSettled] = useState<Settled<T> | null>(null)

  useEffect(() => {
    let cancelled = false
    fetchApi<T>(path, source)
      .then((data) => !cancelled && setSettled({ key, ok: true, data }))
      .catch((err: Error) => !cancelled && setSettled({ key, ok: false, error: err.message }))
    return () => {
      cancelled = true
    }
  }, [key, path, source])

  // A result for a different path/source is stale: show loading until the new one arrives.
  if (!settled || settled.key !== key) return { status: 'loading' }
  return settled.ok ? { status: 'ready', data: settled.data } : { status: 'error', error: settled.error }
}
