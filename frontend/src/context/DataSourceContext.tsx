import { useCallback, useEffect, useState, type ReactNode } from 'react'

import { DataSourceContext, type DataSourceName } from './dataSource'

const STORAGE_KEY = 'finance-dashboard:source'

function initialSource(): DataSourceName {
  return localStorage.getItem(STORAGE_KEY) === 'real' ? 'real' : 'mock'
}

export function DataSourceProvider({ children }: { children: ReactNode }) {
  const [source, setSource] = useState<DataSourceName>(initialSource)
  const [version, setVersion] = useState(0)
  const reload = useCallback(() => setVersion((v) => v + 1), [])

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, source)
  }, [source])

  return <DataSourceContext value={{ source, setSource, version, reload }}>{children}</DataSourceContext>
}
