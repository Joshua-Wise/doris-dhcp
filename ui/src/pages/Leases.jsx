import { useState, useMemo } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { cn } from 'cn'
import { ClockIcon, DownloadIcon } from 'lucide-react'
import { Button } from 'wise-ui/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from 'wise-ui/components/ui/table'
import PageHeader, { Page } from 'wise-ui/layout/PageHeader'
import SearchInput from 'wise-ui/layout/SearchInput'
import SectionCard from 'wise-ui/layout/SectionCard'
import { getAllLeases, getScopes, exportLeasesCsv, createReservation, releaseLease } from '../api/client'
import InlineConfirm from '../components/InlineConfirm'
import IpLink from '../components/IpLink'
import LeaseStatus from '../components/LeaseStatus'
import MacLink from '../components/MacLink'
import OuiLookup from '../components/OuiLookup'
import ScopeFilter from '../components/ScopeFilter'
import ScopeLink from '../components/ScopeLink'
import { classifyState, formatDateTime, stripHwPrefix } from '../lib/format'

function getExpiryUrgency(value) {
  if (!value) return null
  try {
    const expiry = new Date(value)
    const now = Date.now()
    const diff = expiry.getTime() - now
    if (diff < 0) return 'expired'
    if (diff < 3600000) return 'critical' // < 1 hour
    if (diff < 86400000) return 'warning' // < 1 day
    return null
  } catch {
    return null
  }
}

const urgencyText = { critical: 'font-medium text-destructive', warning: 'font-medium text-warning' }
const urgencyRow = { critical: 'bg-destructive/5', warning: 'bg-warning/5' }

function Expiry({ value, urgency }) {
  const urgent = urgency in urgencyText
  return (
    <span className={cn('inline-flex items-center gap-1 text-xs text-muted-foreground', urgent && urgencyText[urgency])}>
      {urgent && <ClockIcon className="size-3.5" />}
      {formatDateTime(value)}
    </span>
  )
}

export default function Leases() {
  const queryClient = useQueryClient()
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [scopeFilter, setScopeFilter] = useState('all')
  const [reservingIp, setReservingIp] = useState(null)
  const [releasingIp, setReleasingIp] = useState(null)

  const reserveMutation = useMutation({
    mutationFn: (data) => createReservation(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['allLeases'] })
      queryClient.invalidateQueries({ queryKey: ['allReservations'] })
      setReservingIp(null)
    },
  })

  const releaseMutation = useMutation({
    mutationFn: ({ scopeId, ipAddress }) => releaseLease(scopeId, ipAddress),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['allLeases'] })
      setReleasingIp(null)
    },
  })

  const { data: leases, isLoading } = useQuery({
    queryKey: ['allLeases'],
    queryFn: getAllLeases,
  })

  const { data: scopes } = useQuery({
    queryKey: ['scopes'],
    queryFn: getScopes,
  })

  const scopeNames = useMemo(() => {
    if (!scopes) return {}
    return Object.fromEntries(scopes.map(s => [s.ScopeId, s.Name || s.ScopeId]))
  }, [scopes])

  const counts = useMemo(() => {
    if (!leases) return { active: 0, reserved: 0, expired: 0, expiringSoon: 0 }
    return leases.reduce((acc, l) => {
      const c = classifyState(l.AddressState)
      acc[c] = (acc[c] || 0) + 1
      if (getExpiryUrgency(l.LeaseExpiryTime) === 'warning' || getExpiryUrgency(l.LeaseExpiryTime) === 'critical') {
        acc.expiringSoon++
      }
      return acc
    }, { active: 0, reserved: 0, expired: 0, expiringSoon: 0 })
  }, [leases])

  const uniqueScopes = useMemo(() => {
    if (!leases) return []
    return [...new Set(leases.map(l => l.ScopeId))].sort()
  }, [leases])

  const filtered = useMemo(() => {
    if (!leases) return []
    let result = leases

    if (statusFilter === 'expiring') {
      result = result.filter(l => {
        const u = getExpiryUrgency(l.LeaseExpiryTime)
        return u === 'warning' || u === 'critical'
      })
    } else if (statusFilter !== 'all') {
      result = result.filter(l => classifyState(l.AddressState) === statusFilter)
    }

    if (scopeFilter !== 'all') {
      result = result.filter(l => l.ScopeId === scopeFilter)
    }

    if (search.trim()) {
      const q = search.toLowerCase()
      const qNorm = q.replace(/[-:.]/g, '')
      result = result.filter(l =>
        (l.IPAddress || '').toLowerCase().includes(q) ||
        (l.HostName || '').toLowerCase().includes(q) ||
        (l.ClientId || '').toLowerCase().replace(/[-:.]/g, '').includes(qNorm)
      )
    }

    return result
  }, [leases, statusFilter, scopeFilter, search])

  const pills = [
    { key: 'active', label: 'Active', count: counts.active, selected: 'border-success/30 bg-success/10 text-success' },
    { key: 'reserved', label: 'Reserved', count: counts.reserved, selected: 'border-info/30 bg-info/10 text-info' },
    { key: 'expired', label: 'Expired', count: counts.expired, selected: 'border-foreground/20 bg-muted text-foreground' },
    { key: 'expiring', label: 'Expiring Soon', count: counts.expiringSoon, selected: 'border-warning/30 bg-warning/10 text-warning' },
  ]

  function renderActions(lease) {
    if (classifyState(lease.AddressState) === 'reserved') return null
    if (reservingIp === lease.IPAddress) {
      return (
        <InlineConfirm
          pending={reserveMutation.isPending}
          onConfirm={() => reserveMutation.mutate({
            scope_id: lease.ScopeId,
            ip_address: lease.IPAddress,
            client_id: stripHwPrefix(lease.ClientId),
            name: lease.HostName || '',
          })}
          onCancel={() => setReservingIp(null)}
        />
      )
    }
    if (releasingIp === lease.IPAddress) {
      return (
        <InlineConfirm
          destructive
          label="Confirm release"
          pending={releaseMutation.isPending}
          onConfirm={() => releaseMutation.mutate({ scopeId: lease.ScopeId, ipAddress: lease.IPAddress })}
          onCancel={() => setReleasingIp(null)}
        />
      )
    }
    return (
      <div className="flex items-center justify-end gap-1">
        <Button
          variant="ghost"
          size="xs"
          className="text-muted-foreground hover:text-primary"
          title="Convert to reservation"
          onClick={() => { setReservingIp(lease.IPAddress); setReleasingIp(null) }}
        >
          Reserve
        </Button>
        <Button
          variant="ghost"
          size="xs"
          className="text-muted-foreground hover:text-destructive"
          title="Release this lease"
          onClick={() => { setReleasingIp(lease.IPAddress); setReservingIp(null) }}
        >
          Release
        </Button>
      </div>
    )
  }

  return (
    <Page>
      <PageHeader
        title="All Leases"
        description={leases ? `${leases.length} total leases across all scopes` : 'Loading...'}
        actions={
          <Button variant="outline" onClick={exportLeasesCsv}>
            <DownloadIcon />
            Export CSV
          </Button>
        }
      />

      <div className="mb-6 flex flex-wrap items-center gap-2">
        {pills.map(({ key, label, count, selected }) => (
          <button
            key={key}
            type="button"
            aria-pressed={statusFilter === key}
            onClick={() => setStatusFilter(statusFilter === key ? 'all' : key)}
            className={cn(
              'inline-flex items-center gap-1.5 rounded-full border bg-card px-3.5 py-1.5 text-sm font-medium text-muted-foreground transition hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
              statusFilter === key && selected,
            )}
          >
            <span className="font-bold">{count}</span>
            {label}
          </button>
        ))}
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SearchInput value={search} onChange={setSearch} placeholder="IP, hostname, MAC..." className="w-full sm:w-80" />
        <ScopeFilter value={scopeFilter} onChange={setScopeFilter} scopeIds={uniqueScopes} scopeNames={scopeNames} />
        <span className="text-sm text-muted-foreground sm:ml-auto">{filtered.length} results</span>
      </div>

      {isLoading && <p className="text-muted-foreground">Loading leases...</p>}

      {filtered.length > 0 && (
        <SectionCard>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>IP Address</TableHead>
                <TableHead>MAC Address</TableHead>
                <TableHead>Hostname</TableHead>
                <TableHead>Scope</TableHead>
                <TableHead>Expiry</TableHead>
                <TableHead>Status</TableHead>
                <TableHead><span className="sr-only">Actions</span></TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {filtered.slice(0, 200).map((lease, i) => {
                const urgency = getExpiryUrgency(lease.LeaseExpiryTime)
                return (
                  <TableRow key={`${lease.IPAddress}-${lease.ScopeId}-${i}`} className={urgencyRow[urgency]}>
                    <TableCell><IpLink ip={lease.IPAddress} /></TableCell>
                    <TableCell>
                      <MacLink mac={lease.ClientId} />
                      <OuiLookup mac={lease.ClientId} />
                    </TableCell>
                    <TableCell className="max-w-48 truncate" title={lease.HostName || undefined}>{lease.HostName || '—'}</TableCell>
                    <TableCell><ScopeLink scopeId={lease.ScopeId} name={scopeNames[lease.ScopeId]} /></TableCell>
                    <TableCell><Expiry value={lease.LeaseExpiryTime} urgency={urgency} /></TableCell>
                    <TableCell><LeaseStatus state={lease.AddressState} /></TableCell>
                    <TableCell className="text-right">{renderActions(lease)}</TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
          {filtered.length > 200 && (
            <div className="border-t px-4 py-3 text-center text-sm text-muted-foreground">
              Showing 200 of {filtered.length} results. Use filters to narrow down.
            </div>
          )}
        </SectionCard>
      )}

      {!isLoading && filtered.length === 0 && leases && (
        <SectionCard>
          <p className="py-16 text-center text-muted-foreground">No leases match your filters</p>
        </SectionCard>
      )}
    </Page>
  )
}
