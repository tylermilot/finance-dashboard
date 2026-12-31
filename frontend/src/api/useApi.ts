import { useEffect, useState } from 'react'

import { useDataSource } from '../context/dataSource'
import { fetchApi, type QueryParams } from './client'

export type ApiState<T> =
  | { status: 'loading' }
  | { status: 'error'; error: string }
  | { status: 'ready'; data: T }

type Settled<T> = { key: string } & ({ ok: true; data: T } | { ok: false; error: string })

/** Fetch an API path for the currently selected data source; refetches when the toggle or params change, or on reload(). */
export function useApi<T>(path: string, params: QueryParams = {}): ApiState<T> {
  const { source, version } = useDataSource()
  const paramKey = JSON.stringify(params)
  const key = `${source}:${path}:${paramKey}`
  const [settled, setSettled] = useState<Settled<T> | null>(null)

  useEffect(() => {
    let cancelled = false
    fetchApi<T>(path, source, JSON.parse(paramKey) as QueryParams)
      .then((data) => !cancelled && setSettled({ key, ok: true, data }))
      .catch((err: Error) => !cancelled && setSettled({ key, ok: false, error: err.message }))
    return () => {
      cancelled = true
    }
  }, [key, path, source, paramKey, version])

  // A result for a different path/source/params is stale: show loading until the new one arrives.
  if (!settled || settled.key !== key) return { status: 'loading' }
  return settled.ok ? { status: 'ready', data: settled.data } : { status: 'error', error: settled.error }
}
