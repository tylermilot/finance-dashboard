import { useDataSource } from '../context/dataSource'

export function SourceToggle() {
  const { source, setSource } = useDataSource()
  const isReal = source === 'real'

  return (
    <label className="source-toggle">
      <span className={isReal ? '' : 'active'}>Mock data</span>
      <button
        type="button"
        role="switch"
        aria-checked={isReal}
        aria-label="Use real data"
        className={`switch ${isReal ? 'on' : ''}`}
        onClick={() => setSource(isReal ? 'mock' : 'real')}
      >
        <span className="knob" />
      </button>
      <span className={isReal ? 'active' : ''}>Real data</span>
    </label>
  )
}
