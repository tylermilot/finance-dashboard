import type { DataSourceName } from '../context/dataSource'

export type QueryParams = Record<string, string | number | undefined>

export async function fetchApi<T>(path: string, source: DataSourceName, params: QueryParams = {}): Promise<T> {
  const query = new URLSearchParams({ source })
  for (const [name, value] of Object.entries(params)) {
    if (value !== undefined) query.set(name, String(value))
  }
  const res = await fetch(`${path}?${query}`)
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText} from ${path}`)
  }
  return res.json() as Promise<T>
}
