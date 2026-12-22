const BASE_URL = '/api'
const API_KEY_STORAGE = 'doris-api-key'

export function getApiKey() {
  return localStorage.getItem(API_KEY_STORAGE) || ''
}

export function setApiKey(key) {
  if (key) {
    localStorage.setItem(API_KEY_STORAGE, key)
  } else {
    localStorage.removeItem(API_KEY_STORAGE)
  }
}

function authHeaders() {
  const headers = {}
  const key = getApiKey()
  if (key) headers['X-API-Key'] = key
  // Google ID token stored by AuthContext; the agent verifies it when
  // DORIS_GOOGLE_CLIENT_ID is configured
  const token = localStorage.getItem('doris-token')
  if (token) headers['Authorization'] = `Bearer ${token}`
  return headers
}

async function fetchJSON(path, options = {}) {
  const res = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers: { ...authHeaders(), ...(options.headers || {}) },
  })
  if (!res.ok) {
    const body = await res.text().catch(() => '')
    throw new Error(`${res.status} ${res.statusText}: ${body}`)
  }
  if (res.status === 204) return null
  return res.json()
}

async function downloadFile(path, filename) {
  const res = await fetch(`${BASE_URL}${path}`, { headers: authHeaders() })
  if (!res.ok) {
    const body = await res.text().catch(() => '')
    throw new Error(`${res.status} ${res.statusText}: ${body}`)
  }
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

// Trade a Google ID token (1-hour lifetime) for the agent's longer-lived
// session token. Returns null when the agent can't issue one (e.g. an
// agent older than v0.7.1), so callers can keep the Google token.
export async function createSession(googleToken) {
  try {
    const res = await fetch(`${BASE_URL}/auth/session`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${googleToken}` },
    })
    if (!res.ok) return null
    return (await res.json()).token
  } catch {
    return null
  }
}

export function getHealth() {
  return fetchJSON('/health')
}

export function getScopes() {
  return fetchJSON('/scopes')
}

export function getLeases(scopeId) {
  return fetchJSON(`/scopes/${encodeURIComponent(scopeId)}/leases`)
}

export function getReservations(scopeId) {
  return fetchJSON(`/scopes/${encodeURIComponent(scopeId)}/reservations`)
}

export function getAllLeases() {
  return fetchJSON('/leases')
}

export function getAllReservations() {
  return fetchJSON('/reservations')
}

export function searchLeases(query) {
  return fetchJSON(`/leases/search?q=${encodeURIComponent(query)}`)
}

export function getSyncStatus() {
  return fetchJSON('/sync/status')
}

export function triggerSync() {
  return fetchJSON('/sync', { method: 'POST' })
}

export function getUtilizationHistory(hours = 168) {
  return fetchJSON(`/history?hours=${hours}`)
}

export function getAlertThresholds() {
  return fetchJSON('/history/thresholds')
}

export function getScopeOptions(scopeId) {
  return fetchJSON(`/scopes/${encodeURIComponent(scopeId)}/options`)
}

export function globalSearch(query) {
  return fetchJSON(`/search?q=${encodeURIComponent(query)}`)
}

export function lookupOui(mac) {
  return fetchJSON(`/oui?mac=${encodeURIComponent(mac)}`)
}

export function createReservation(data) {
  return fetchJSON('/reservations', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
}

export function deleteReservation(scopeId, ipAddress) {
  return fetchJSON(`/reservations/${encodeURIComponent(scopeId)}/${encodeURIComponent(ipAddress)}`, {
    method: 'DELETE',
  })
}

export function releaseLease(scopeId, ipAddress) {
  return fetchJSON(`/leases/${encodeURIComponent(scopeId)}/${encodeURIComponent(ipAddress)}`, {
    method: 'DELETE',
  })
}

export function setScopeState(scopeId, state) {
  return fetchJSON(`/scopes/${encodeURIComponent(scopeId)}/state`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ state }),
  })
}

export function getMe() {
  return fetchJSON('/users/me')
}

export function getUsers() {
  return fetchJSON('/users')
}

export function addUser(data) {
  return fetchJSON('/users', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
}

export function deleteUser(email) {
  return fetchJSON(`/users/${encodeURIComponent(email)}`, {
    method: 'DELETE',
  })
}

export function getDevice(mac) {
  return fetchJSON(`/devices/${encodeURIComponent(mac)}`)
}

export function getDeviceHistory(mac) {
  return fetchJSON(`/devices/${encodeURIComponent(mac)}/history`)
}

export function getIpInfo(ip) {
  return fetchJSON(`/ips/${encodeURIComponent(ip)}`)
}

export function exportScopesCsv() {
  return downloadFile('/scopes/export/csv', 'scopes.csv')
}

export function exportLeasesCsv() {
  return downloadFile('/leases/export/csv', 'leases.csv')
}
