import { createContext, useContext } from 'react'

export type DataSourceName = 'mock' | 'real'

export interface DataSourceValue {
  source: DataSourceName
  setSource: (source: DataSourceName) => void
}

export const DataSourceContext = createContext<DataSourceValue | null>(null)

export function useDataSource(): DataSourceValue {
  const value = useContext(DataSourceContext)
  if (!value) throw new Error('useDataSource must be used inside DataSourceProvider')
  return value
}
