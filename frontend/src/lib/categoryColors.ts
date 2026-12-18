import type { CategorySpend } from '../api/types'

export const OTHER = 'Other'

/** CSS color for a category: a fixed slot for the largest all-time categories, gray for the rest. */
export function categoryColor(name: string, colorOrder: string[]): string {
  const slot = colorOrder.indexOf(name)
  return slot === -1 ? 'var(--viz-other)' : `var(--series-${slot + 1})`
}

export interface Slice extends CategorySpend {
  color: string
  /** Categories folded into "Other". */
  members?: CategorySpend[]
}

/** Categories with a color slot keep their own slice; the rest fold into one gray "Other". */
export function foldIntoSlices(categories: CategorySpend[], colorOrder: string[]): Slice[] {
  const own = categories.filter((c) => colorOrder.includes(c.name))
  const rest = categories.filter((c) => !colorOrder.includes(c.name))
  // Largest first for this period (the API sends them sorted); Other always last.
  const slices: Slice[] = own.map((c) => ({ ...c, color: categoryColor(c.name, colorOrder) }))
  if (rest.length) {
    slices.push({
      name: OTHER,
      amount: rest.reduce((sum, c) => sum + c.amount, 0),
      subcategories: [],
      color: 'var(--viz-other)',
      members: rest,
    })
  }
  return slices
}
