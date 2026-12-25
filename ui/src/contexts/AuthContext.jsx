import { createContext, useContext, useState, useMemo, useCallback } from 'react'
import { collectSession } from '../api/client'

const AuthContext = createContext(null)

function parseJwt(token) {
  try {
    const base64Url = token.split('.')[1]
    const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/')
    return JSON.parse(atob(base64))
  } catch {
    return null
  }
}

export function isTokenExpired(token) {
  const payload = parseJwt(token)
  if (!payload?.exp) return true
  return Date.now() >= payload.exp * 1000
}

function loadStoredToken() {
  const stored = localStorage.getItem('doris-token')
  if (stored && !isTokenExpired(stored)) return stored
  localStorage.removeItem('doris-token')
  return null
}

// The agent hands a new session over once, but StrictMode runs effects twice
let collecting = null
function collectSessionOnce() {
  collecting ??= collectSession().finally(() => {
    collecting = null
  })
  return collecting
}

export function AuthProvider({ children }) {
  const [token, setToken] = useState(loadStoredToken)
  const user = useMemo(() => (token ? parseJwt(token) : null), [token])

  const completeSignIn = useCallback(async () => {
    const sessionToken = await collectSessionOnce()
    localStorage.setItem('doris-token', sessionToken)
    setToken(sessionToken)
  }, [])

  const logout = useCallback(() => {
    localStorage.removeItem('doris-token')
    setToken(null)
  }, [])

  return (
    <AuthContext.Provider value={{ user, token, completeSignIn, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
