import { createContext, useCallback, useContext, useLayoutEffect, useMemo, useState, useSyncExternalStore } from 'react'

const DARK_QUERY = '(prefers-color-scheme: dark)'
const THEMES = ['light', 'dark', 'system']
const ThemeContext = createContext(null)

function subscribeToSystem(onChange) {
  const mql = window.matchMedia(DARK_QUERY)
  mql.addEventListener('change', onChange)
  return () => mql.removeEventListener('change', onChange)
}

function readStored(storageKey, fallback) {
  try {
    const stored = localStorage.getItem(storageKey)
    return THEMES.includes(stored) ? stored : fallback
  } catch {
    return fallback
  }
}

// Holds the light/dark/system choice and keeps the `dark` class on <html>
// in step with it. Each app passes its own storageKey.
export function ThemeProvider({ storageKey = 'theme', defaultTheme = 'system', children }) {
  const [theme, setThemeState] = useState(() => readStored(storageKey, defaultTheme))
  const systemDark = useSyncExternalStore(subscribeToSystem, () => window.matchMedia(DARK_QUERY).matches)
  const resolvedTheme = theme === 'system' ? (systemDark ? 'dark' : 'light') : theme

  useLayoutEffect(() => {
    document.documentElement.classList.toggle('dark', resolvedTheme === 'dark')
  }, [resolvedTheme])

  const setTheme = useCallback((next) => {
    setThemeState(next)
    try {
      localStorage.setItem(storageKey, next)
    } catch {
      // Storage blocked: the choice lasts until reload
    }
  }, [storageKey])

  const value = useMemo(() => ({ theme, resolvedTheme, setTheme }), [theme, resolvedTheme, setTheme])
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}

export function useTheme() {
  const ctx = useContext(ThemeContext)
  if (!ctx) throw new Error('useTheme must be used within ThemeProvider')
  return ctx
}
