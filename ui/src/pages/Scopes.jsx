import { useState, useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { ChevronRightIcon, DownloadIcon, NetworkIcon } from 'lucide-react'
import { Button } from 'wise-ui/components/ui/button'
import { Card } from 'wise-ui/components/ui/card'
import PageHeader, { Page } from 'wise-ui/layout/PageHeader'
import SearchInput from 'wise-ui/layout/SearchInput'
import { getScopes, exportScopesCsv } from '../api/client'
import ScopeBadge from '../components/ScopeBadge'
import UtilizationBar from '../components/UtilizationBar'
import { subnetToCidr } from '../lib/format'
import { scopeLevel } from '../lib/scopeLevel'

const percentColor = { normal: 'text-primary', warning: 'text-warning', inactive: 'text-muted-foreground' }

function Stat({ label, value }) {
  return (
    <div>
      <p className="text-[10px] font-semibold tracking-wider text-muted-foreground uppercase">{label}</p>
      <p className="text-sm font-bold">{value}</p>
    </div>
  )
}

function ScopeCard({ scope }) {
  const stats = scope.statistics
  const pct = stats?.PercentageInUse ?? 0
  const used = stats?.AddressesInUse ?? 0
  const free = stats?.AddressesFree ?? 0
  const level = scopeLevel(scope)

  return (
    <Link to={`/scopes/${scope.ScopeId}`} className="group rounded-xl focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
      <Card className="h-full gap-0 p-5 transition-all group-hover:border-foreground/20 group-hover:shadow-md">
        <div className="mb-3 flex items-start justify-between gap-2">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
              <NetworkIcon className="size-5" />
            </div>
            <div className="min-w-0">
              <h2 className="truncate font-semibold">{scope.Name || scope.ScopeId}</h2>
              <p className="font-mono text-xs text-muted-foreground">{scope.ScopeId}/{subnetToCidr(scope.SubnetMask)}</p>
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <ScopeBadge scope={scope} />
            <ChevronRightIcon className="size-4 text-muted-foreground/60 transition group-hover:text-foreground" />
          </div>
        </div>

        {stats && (
          <>
            <div className="mb-4">
              <div className="mb-1.5 flex items-center justify-between text-sm">
                <span className="text-muted-foreground">{used} / {used + free} IPs used</span>
                <span className={`font-semibold ${percentColor[level]}`}>{Math.round(pct)}%</span>
              </div>
              <UtilizationBar pct={pct} level={level} />
            </div>
            <div className="flex gap-6 border-t pt-3">
              <Stat label="Available" value={free} />
              <Stat label="Reserved" value={stats.ReservedAddress ?? 0} />
              {scope.LeaseDuration && <Stat label="Lease" value={scope.LeaseDuration} />}
            </div>
          </>
        )}
      </Card>
    </Link>
  )
}

export default function Scopes() {
  const [filter, setFilter] = useState('all')
  const [search, setSearch] = useState('')

  const { data: scopes, isLoading } = useQuery({
    queryKey: ['scopes'],
    queryFn: getScopes,
  })

  const filtered = useMemo(() => {
    if (!scopes) return []
    let result = scopes
    if (filter === 'active') result = result.filter(s => s.State === 'Active')
    if (filter === 'inactive') result = result.filter(s => s.State !== 'Active')
    if (search.trim()) {
      const q = search.toLowerCase()
      result = result.filter(s =>
        (s.Name || '').toLowerCase().includes(q) ||
        (s.ScopeId || '').includes(q) ||
        (s.Description || '').toLowerCase().includes(q)
      )
    }
    return result
  }, [scopes, filter, search])

  const tabs = [
    { key: 'all', label: 'All' },
    { key: 'active', label: 'Active' },
    { key: 'inactive', label: 'Inactive' },
  ]

  return (
    <Page>
      <PageHeader
        title="DHCP Scopes"
        description={`${scopes ? `${scopes.length} scopes configured` : 'Loading...'} — click a scope to view leases`}
        actions={
          <Button variant="outline" onClick={exportScopesCsv}>
            <DownloadIcon />
            Export CSV
          </Button>
        }
      />

      <div className="mb-6 flex flex-wrap items-center gap-3">
        <SearchInput value={search} onChange={setSearch} placeholder="Search scopes, subnets..." className="w-full max-w-md" />
        <div className="flex gap-1 rounded-lg border bg-card p-1">
          {tabs.map(({ key, label }) => (
            <Button
              key={key}
              size="sm"
              variant={filter === key ? 'default' : 'ghost'}
              aria-pressed={filter === key}
              onClick={() => setFilter(key)}
              className="h-7"
            >
              {label}
            </Button>
          ))}
        </div>
      </div>

      {isLoading && <p className="text-muted-foreground">Loading scopes...</p>}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {filtered.map((scope) => (
          <ScopeCard key={scope.ScopeId} scope={scope} />
        ))}
      </div>

      {filtered.length === 0 && scopes && (
        <div className="flex h-40 items-center justify-center text-muted-foreground">
          No scopes match your filter
        </div>
      )}
    </Page>
  )
}
