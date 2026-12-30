import { useDataSource } from '../context/dataSource'
import { Switch } from './Switch'

export function SourceToggle() {
  const { source, setSource } = useDataSource()
  return (
    <Switch
      off="Mock data" on="Real data" label="Use real data"
      checked={source === 'real'} onChange={(real) => setSource(real ? 'real' : 'mock')}
    />
  )
}
