import type { DataSourceName } from '../context/dataSource'

export async function fetchApi<T>(path: string, source: DataSourceName): Promise<T> {
  const url = `${path}?${new URLSearchParams({ source })}`
  const res = await fetch(url)
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText} from ${path}`)
  }
  return res.json() as Promise<T>
}
