import type { DataSourceName } from '../context/dataSource'

export type QueryParams = Record<string, string | number | undefined>

/** fetch, with a clearer message than "Failed to fetch" when nothing answers. */
async function ask(url: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(url, init)
  } catch {
    throw new Error('The dashboard has stopped running, so nothing was loaded or saved. Start it again and retry')
  }
}

export async function fetchApi<T>(path: string, source: DataSourceName, params: QueryParams = {}): Promise<T> {
  const query = new URLSearchParams({ source })
  for (const [name, value] of Object.entries(params)) {
    if (value !== undefined) query.set(name, String(value))
  }
  const res = await ask(`${path}?${query}`)
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText} from ${path}`)
  }
  return res.json() as Promise<T>
}

/** Ask the backend to change something (live accounts and typed-in credit scores do). The header proves the call comes from this page. */
export async function changeApi<T>(method: 'POST' | 'DELETE', path: string, body?: unknown): Promise<T> {
  const res = await ask(path, {
    method,
    headers: { 'X-Dashboard': '1', ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const answer: unknown = await res.json().catch(() => null)
  if (!res.ok) {
    const detail = (answer as { detail?: unknown } | null)?.detail
    throw new Error(typeof detail === 'string' ? detail : `${res.status} ${res.statusText} from ${path}`)
  }
  return answer as T
}
