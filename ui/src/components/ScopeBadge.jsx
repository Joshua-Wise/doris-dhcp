import StatusBadge from 'wise-ui/layout/StatusBadge'
import { scopeLevel } from '../lib/scopeLevel'

const badges = {
  normal: { status: 'success', label: 'Active' },
  warning: { status: 'warning', label: 'Warning' },
  inactive: { status: 'neutral', label: 'Inactive' },
}

export default function ScopeBadge({ scope }) {
  const { status, label } = badges[scopeLevel(scope)]
  return <StatusBadge status={status}>{label}</StatusBadge>
}
