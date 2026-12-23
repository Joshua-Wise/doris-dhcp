import { createContext, useCallback, useContext, useLayoutEffect, useMemo, useState, useSyncExternalStore } from 'react'

const DARK_QUERY = '(prefers-color-scheme: dark)'
const THEMES = ['light', 'dark', 'system']
const ThemeContext = createContext(null)
const ConfigContext = createContext(null)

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

// theme.css derives every accent color from these variables
function applyAccent(accent) {
  const { light, dark, foreground } = typeof accent === 'string' ? { light: accent } : (accent ?? {})
  const vars = { '--brand': light, '--brand-dark': dark ?? light, '--brand-foreground': foreground }
  for (const [name, value] of Object.entries(vars)) {
    if (value) document.documentElement.style.setProperty(name, value)
    else document.documentElement.style.removeProperty(name)
  }
}

// Wraps the whole app. Applies the app config's accent and page title, holds
// the light/dark/system choice, and keeps the `dark` class on <html> in step.
export function ThemeProvider({ config, children }) {
  const { name, accent, defaultTheme = 'system', themeStorageKey: storageKey = 'theme' } = config
  const [theme, setThemeState] = useState(() => readStored(storageKey, defaultTheme))
  const systemDark = useSyncExternalStore(subscribeToSystem, () => window.matchMedia(DARK_QUERY).matches)
  const resolvedTheme = theme === 'system' ? (systemDark ? 'dark' : 'light') : theme

  useLayoutEffect(() => {
    document.documentElement.classList.toggle('dark', resolvedTheme === 'dark')
  }, [resolvedTheme])

  useLayoutEffect(() => applyAccent(accent), [accent])

  useLayoutEffect(() => {
    document.title = name
  }, [name])

  const setTheme = useCallback((next) => {
    setThemeState(next)
    try {
      localStorage.setItem(storageKey, next)
    } catch {
      // Storage blocked: the choice lasts until reload
    }
  }, [storageKey])

  const value = useMemo(() => ({ theme, resolvedTheme, setTheme }), [theme, resolvedTheme, setTheme])
  return (
    <ConfigContext.Provider value={config}>
      <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
    </ConfigContext.Provider>
  )
}

export function useTheme() {
  const ctx = useContext(ThemeContext)
  if (!ctx) throw new Error('useTheme must be used within ThemeProvider')
  return ctx
}

export function useAppConfig() {
  const config = useContext(ConfigContext)
  if (!config) throw new Error('useAppConfig must be used within ThemeProvider')
  return config
}
