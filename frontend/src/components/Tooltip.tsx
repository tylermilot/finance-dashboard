import { useCallback, useState, type MouseEvent, type ReactNode } from 'react'

interface TipState {
  x: number
  y: number
  content: ReactNode
}

/** A tooltip that follows the pointer inside a position:relative container. */
export function useTooltip() {
  const [tip, setTip] = useState<TipState | null>(null)

  const show = useCallback((event: MouseEvent, content: ReactNode) => {
    const box = (event.currentTarget as Element).closest('.viz-frame')?.getBoundingClientRect()
    if (!box) return
    setTip({ x: event.clientX - box.left, y: event.clientY - box.top, content })
  }, [])
  const hide = useCallback(() => setTip(null), [])

  const node = tip ? (
    <div className="viz-tooltip" style={{ left: tip.x, top: tip.y }} role="status">
      {tip.content}
    </div>
  ) : null
  return { show, hide, node }
}
