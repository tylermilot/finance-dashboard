interface Props {
  /** The two choices, left and right of the switch. */
  off: string
  on: string
  /** What turning it on does, for screen readers. */
  label: string
  checked: boolean
  onChange: (checked: boolean) => void
}

export function Switch({ off, on, label, checked, onChange }: Props) {
  return (
    <label className="switch-row">
      <span className={checked ? '' : 'active'}>{off}</span>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        className={`switch ${checked ? 'on' : ''}`}
        onClick={() => onChange(!checked)}
      >
        <span className="knob" />
      </button>
      <span className={checked ? 'active' : ''}>{on}</span>
    </label>
  )
}
