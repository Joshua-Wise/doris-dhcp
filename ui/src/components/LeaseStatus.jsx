import StatusBadge from 'wise-ui/layout/StatusBadge'
import { classifyState } from '../lib/format'

export default function LeaseStatus({ state }) {
  const kind = classifyState(state)
  if (kind === 'reserved') return <StatusBadge status="info">Reserved</StatusBadge>
  if (kind === 'active') return <StatusBadge status="success">Active</StatusBadge>
  return <StatusBadge>{state || 'Unknown'}</StatusBadge>
}
