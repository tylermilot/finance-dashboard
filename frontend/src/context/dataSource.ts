import { createContext, useContext } from 'react'

export type DataSourceName = 'mock' | 'real'

export interface DataSourceValue {
  source: DataSourceName
  setSource: (source: DataSourceName) => void
  /** Goes up by one with every reload(), which makes each panel fetch its data again. */
  version: number
  reload: () => void
}

export const DataSourceContext = createContext<DataSourceValue | null>(null)

export function useDataSource(): DataSourceValue {
  const value = useContext(DataSourceContext)
  if (!value) throw new Error('useDataSource must be used inside DataSourceProvider')
  return value
}
