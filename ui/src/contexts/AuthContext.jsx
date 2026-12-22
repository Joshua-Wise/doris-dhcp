import { createContext, useContext, useState, useMemo, useCallback } from 'react'
import { createSession } from '../api/client'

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

export function AuthProvider({ children }) {
  const [token, setToken] = useState(loadStoredToken)
  const user = useMemo(() => (token ? parseJwt(token) : null), [token])

  const login = useCallback(async (credentialResponse) => {
    // Prefer the agent's session token, which outlives Google's 1-hour
    // ID token; both are JWTs with exp/email/name/picture
    const idToken = credentialResponse.credential
    const sessionToken = (await createSession(idToken)) || idToken
    localStorage.setItem('doris-token', sessionToken)
    setToken(sessionToken)
  }, [])

  const logout = useCallback(() => {
    localStorage.removeItem('doris-token')
    setToken(null)
  }, [])

  return (
    <AuthContext.Provider value={{ user, token, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
