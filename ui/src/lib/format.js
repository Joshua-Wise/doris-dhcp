export function subnetToCidr(mask) {
  if (!mask) return ''
  return mask.split('.').reduce((acc, octet) => acc + (parseInt(octet) >>> 0).toString(2).replace(/0/g, '').length, 0)
}

export function formatDateTime(value) {
  if (!value) return '—'
  try {
    const d = new Date(value)
    return d.toLocaleDateString(undefined, { month: 'numeric', day: 'numeric', year: 'numeric' }) +
      ' ' + d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
  } catch {
    return value
  }
}

// Ethernet ClientIds can carry a leading hardware-type byte
export function stripHwPrefix(clientId) {
  if (!clientId) return ''
  const parts = clientId.split('-')
  if (parts.length === 7) return parts.slice(1).join('-')
  return clientId
}

export function classifyState(state) {
  const s = (state || '').toLowerCase()
  if (s.includes('reservation')) return 'reserved'
  if (s.includes('active')) return 'active'
  if (s.includes('expired') || s.includes('inactive')) return 'expired'
  return 'other'
}
