import { useEffect, useState } from 'react'

import { Switch } from './Switch'

// index.html reads the same key, to set the theme before the first paint.
const STORAGE_KEY = 'finance-dashboard:theme'

type Theme = 'light' | 'dark'

/** Follows the system's setting until you pick one; the colors for each are in index.css. */
export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(() => (document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'))

  useEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])

  useEffect(() => {
    const system = window.matchMedia('(prefers-color-scheme: dark)')
    const follow = () => {
      if (!localStorage.getItem(STORAGE_KEY)) setTheme(system.matches ? 'dark' : 'light')
    }
    system.addEventListener('change', follow)
    return () => system.removeEventListener('change', follow)
  }, [])

  const pick = (dark: boolean) => {
    const next = dark ? 'dark' : 'light'
    localStorage.setItem(STORAGE_KEY, next)
    setTheme(next)
  }
  return <Switch off="Light" on="Dark" label="Use dark mode" checked={theme === 'dark'} onChange={pick} />
}
