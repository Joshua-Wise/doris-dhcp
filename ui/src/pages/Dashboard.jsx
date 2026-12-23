import { useState, useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { ArrowRightIcon, CircleCheckIcon, ListIcon, NetworkIcon, TriangleAlertIcon } from 'lucide-react'
import { Card } from 'wise-ui/components/ui/card'
import PageHeader, { Page } from 'wise-ui/layout/PageHeader'
import SearchInput from 'wise-ui/layout/SearchInput'
import SectionCard from 'wise-ui/layout/SectionCard'
import StatusBadge from 'wise-ui/layout/StatusBadge'
import { getScopes, getUtilizationHistory, getAlertThresholds } from '../api/client'
import DonutChart from '../components/DonutChart'
import UtilizationBar from '../components/UtilizationBar'
import { subnetToCidr } from '../lib/format'

function StatCard({ icon: Icon, label, value, subtitle }) {
  return (
    <Card className="flex-row items-start gap-4 p-5">
      <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
        <Icon className="size-5" />
      </div>
      <div>
        <p className="text-sm text-muted-foreground">{label}</p>
        <p className="text-2xl font-bold">{value}</p>
        <p className="mt-0.5 text-xs text-muted-foreground">{subtitle}</p>
      </div>
    </Card>
  )
}

function ChartCard({ title, description, children }) {
  return (
    <Card className="gap-0 p-6">
      <h2 className="font-semibold">{title}</h2>
      <p className="mb-6 text-sm text-muted-foreground">{description}</p>
      {children}
    </Card>
  )
}

function Legend({ items }) {
  return (
    <div className="mt-4 flex items-center gap-6 text-sm text-muted-foreground">
      {items.map(({ label, className }) => (
        <span key={label} className="flex items-center gap-2">
          <span className={`size-2.5 rounded-full ${className}`} />
          {label}
        </span>
      ))}
    </div>
  )
}

function UtilizationDonut({ used, free }) {
  const total = used + free
  const pct = total > 0 ? Math.round((used / total) * 100) : 0

  return (
    <ChartCard title="IP Utilization" description="Across all scopes">
      <div className="flex flex-col items-center">
        <DonutChart total={total} pct={pct} segments={[{ value: used, className: 'stroke-chart-1' }]} />
        <Legend
          items={[
            { label: `Used (${used.toLocaleString()})`, className: 'bg-chart-1' },
            { label: `Free (${free.toLocaleString()})`, className: 'bg-muted-foreground/25' },
          ]}
        />
      </div>
    </ChartCard>
  )
}

function BarChart({ scopes }) {
  const top = scopes.slice(0, 6)
  const maxTotal = Math.max(...top.map(s => (s.statistics?.AddressesInUse ?? 0) + (s.statistics?.AddressesFree ?? 0)), 1)

  return (
    <ChartCard title="Scope Utilization" description="IP address usage per scope">
      <div className="flex h-48 items-end gap-3">
        {top.map((scope) => {
          const used = scope.statistics?.AddressesInUse ?? 0
          const free = scope.statistics?.AddressesFree ?? 0
          const total = used + free
          const pct = total > 0 ? Math.round((used / total) * 100) : 0
          // Bars use 85% of the column so the tallest still has room
          // for its percent label
          const usedH = total > 0 ? (used / maxTotal) * 85 : 0
          const freeH = total > 0 ? (free / maxTotal) * 85 : 0

          return (
            <div key={scope.ScopeId} className="flex min-w-0 flex-1 flex-col items-center gap-1">
              <div className="flex h-40 w-full flex-col justify-end">
                <span className="mb-0.5 text-center text-[10px] font-semibold">{pct}%</span>
                <div className="w-full rounded-t bg-muted-foreground/25" style={{ height: `${freeH}%` }} />
                <div className="w-full rounded-b bg-chart-1" style={{ height: `${usedH}%` }} />
              </div>
              <span className="w-full truncate text-center text-[10px] text-muted-foreground" title={scope.Name || scope.ScopeId}>
                {scope.Name || scope.ScopeId}
              </span>
            </div>
          )
        })}
      </div>
      <Legend
        items={[
          { label: 'Used', className: 'bg-chart-1' },
          { label: 'Available', className: 'bg-muted-foreground/25' },
        ]}
      />
    </ChartCard>
  )
}

function HistoryChart({ history }) {
  // Aggregate snapshots into total utilization per timestamp
  const aggregated = useMemo(() => {
    if (!history || history.length === 0) return []
    const byTime = {}
    for (const snap of history) {
      if (!byTime[snap.timestamp]) {
        byTime[snap.timestamp] = { timestamp: snap.timestamp, used: 0, free: 0 }
      }
      byTime[snap.timestamp].used += snap.AddressesInUse
      byTime[snap.timestamp].free += snap.AddressesFree
    }
    return Object.values(byTime).sort((a, b) => a.timestamp.localeCompare(b.timestamp))
  }, [history])

  if (aggregated.length < 2) {
    return (
      <ChartCard title="Utilization History" description="Overall IP usage over time">
        <div className="flex h-40 items-center justify-center text-sm text-muted-foreground">
          Not enough data yet. History builds with each sync cycle.
        </div>
      </ChartCard>
    )
  }

  const points = aggregated.map((d, i) => {
    const total = d.used + d.free
    return { x: (i / (aggregated.length - 1)) * 100, pct: total > 0 ? (d.used / total) * 100 : 0, used: d.used, total }
  })
  const current = points[points.length - 1]

  // Scale from 0 to a round number just above the peak: large, mostly
  // empty scopes keep overall usage in single digits, which is a flat
  // line at the bottom of a 0-100% axis
  const peak = Math.max(...points.map(p => p.pct))
  const axisMax = [1, 2, 5, 10, 20, 50].find(max => peak <= max) ?? 100

  const pathD = points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x} ${100 - (p.pct / axisMax) * 100}`).join(' ')
  const areaD = pathD + ' L 100 100 L 0 100 Z'

  const formatTime = (iso) => {
    const d = new Date(iso)
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) +
      ' ' + d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
  }

  return (
    <ChartCard title="Utilization History" description="Share of all DHCP addresses in use, last 7 days">
      <p className="mb-4 text-sm text-muted-foreground">
        <span className="mr-2 text-2xl font-bold text-foreground">{current.pct.toFixed(current.pct < 10 ? 2 : 1)}%</span>
        {current.used.toLocaleString()} of {current.total.toLocaleString()} addresses
      </p>
      <div className="flex gap-2">
        <div className="-my-2 flex h-44 w-9 shrink-0 flex-col justify-between text-right text-[10px] leading-4 text-muted-foreground">
          <span>{axisMax}%</span>
          <span>{axisMax / 2}%</span>
          <span>0%</span>
        </div>
        <div className="min-w-0 flex-1">
          <svg viewBox="0 0 100 100" className="h-40 w-full overflow-visible" preserveAspectRatio="none" aria-hidden="true">
            {[0, 25, 50, 75, 100].map(y => (
              <line key={y} x1="0" y1={y} x2="100" y2={y} className="stroke-border" strokeWidth="1" vectorEffect="non-scaling-stroke" />
            ))}
            <path d={areaD} fill="url(#histGradient)" />
            <path d={pathD} fill="none" className="stroke-chart-1" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
            <defs>
              <linearGradient id="histGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--chart-1)" stopOpacity="0.2" />
                <stop offset="100%" stopColor="var(--chart-1)" stopOpacity="0.02" />
              </linearGradient>
            </defs>
          </svg>
          <div className="mt-2 flex justify-between text-[10px] text-muted-foreground">
            <span>{formatTime(aggregated[0].timestamp)}</span>
            <span>{formatTime(aggregated[aggregated.length - 1].timestamp)}</span>
          </div>
        </div>
      </div>
    </ChartCard>
  )
}

const healthLevels = {
  normal: { label: 'Healthy', status: 'success', text: 'text-primary' },
  warning: { label: 'Warning', status: 'warning', text: 'text-warning' },
  critical: { label: 'Critical', status: 'destructive', text: 'text-destructive' },
  inactive: { label: 'Inactive', status: 'neutral', text: 'text-muted-foreground' },
}

function ScopeHealthRow({ scope, thresholds }) {
  const stats = scope.statistics
  const used = stats?.AddressesInUse ?? 0
  const free = stats?.AddressesFree ?? 0
  const pct = stats?.PercentageInUse ?? 0

  let level = 'normal'
  if (scope.State !== 'Active') level = 'inactive'
  else if (pct >= (thresholds?.critical ?? 90)) level = 'critical'
  else if (pct >= (thresholds?.warning ?? 75)) level = 'warning'
  const { label, status, text } = healthLevels[level]

  return (
    <Link
      to={`/scopes/${scope.ScopeId}`}
      className="flex items-center gap-4 border-b px-4 py-3.5 transition-colors last:border-0 hover:bg-muted/50"
    >
      <div className="min-w-0 flex-1 sm:w-44 sm:flex-none">
        <p className="truncate text-sm font-medium">{scope.Name || scope.ScopeId}</p>
        <p className="font-mono text-xs text-muted-foreground">{scope.ScopeId}{scope.SubnetMask ? `/${subnetToCidr(scope.SubnetMask)}` : ''}</p>
      </div>
      <div className="hidden min-w-0 flex-1 sm:block">
        <p className="mb-1 text-xs text-muted-foreground">{used} / {used + free} IPs</p>
        <UtilizationBar pct={pct} level={level} />
      </div>
      <span className={`w-12 text-right text-sm font-semibold ${text}`}>{Math.round(pct)}%</span>
      <span className="hidden w-16 text-right text-xs text-muted-foreground sm:block">{free} free</span>
      <span className="flex w-20 justify-end"><StatusBadge status={status}>{label}</StatusBadge></span>
    </Link>
  )
}

export default function Dashboard() {
  const [scopeSearch, setScopeSearch] = useState('')

  const { data: scopes, isLoading, isError } = useQuery({
    queryKey: ['scopes'],
    queryFn: getScopes,
  })

  const { data: history } = useQuery({
    queryKey: ['history'],
    queryFn: () => getUtilizationHistory(168),
  })

  const { data: thresholds } = useQuery({
    queryKey: ['thresholds'],
    queryFn: getAlertThresholds,
  })

  const stats = useMemo(() => {
    if (!scopes) return null
    const warnThresh = thresholds?.warning ?? 75
    const critThresh = thresholds?.critical ?? 90
    const active = scopes.filter(s => s.State === 'Active')
    const totalUsed = active.reduce((sum, s) => sum + (s.statistics?.AddressesInUse ?? 0), 0)
    const totalFree = active.reduce((sum, s) => sum + (s.statistics?.AddressesFree ?? 0), 0)
    const totalLeases = totalUsed
    const critical = active.filter(s => (s.statistics?.PercentageInUse ?? 0) >= critThresh).length
    const healthy = active.filter(s => (s.statistics?.PercentageInUse ?? 0) < warnThresh).length

    return { activeCount: active.length, totalCount: scopes.length, totalLeases, totalUsed, totalFree, critical, healthy }
  }, [scopes, thresholds])

  // Sort scopes by utilization descending for display
  const sortedScopes = useMemo(() => {
    if (!scopes) return []
    return [...scopes].sort((a, b) => (b.statistics?.PercentageInUse ?? 0) - (a.statistics?.PercentageInUse ?? 0))
  }, [scopes])

  const filteredScopes = useMemo(() => {
    if (!scopeSearch.trim()) return sortedScopes
    const q = scopeSearch.toLowerCase()
    return sortedScopes.filter(s =>
      (s.Name || '').toLowerCase().includes(q) ||
      (s.ScopeId || '').includes(q) ||
      (s.Description || '').toLowerCase().includes(q)
    )
  }, [sortedScopes, scopeSearch])

  if (isLoading) {
    return <Page><p className="text-muted-foreground">Loading dashboard...</p></Page>
  }

  if (isError) {
    return (
      <Page>
        <div role="alert" className="rounded-xl border border-destructive/30 bg-destructive/10 p-6">
          <p className="font-semibold text-destructive">Cannot reach Doris Agent</p>
          <p className="mt-1 text-sm">Make sure the agent is running and the proxy target is correct.</p>
        </div>
      </Page>
    )
  }

  return (
    <Page>
      <PageHeader title="Dashboard" description="Overview of your DHCP server" />

      {/* Critical scopes alert banner */}
      {stats.critical > 0 && (
        <div className="mb-6 flex items-center gap-3 rounded-xl border border-destructive/30 bg-destructive/10 p-4">
          <TriangleAlertIcon className="size-5 shrink-0 text-destructive" />
          <div>
            <p className="text-sm font-semibold text-destructive">
              {stats.critical} scope{stats.critical > 1 ? 's' : ''} at critical utilization ({thresholds?.critical ?? 90}%+)
            </p>
            <p className="mt-0.5 text-xs">
              {sortedScopes.filter(s => s.State === 'Active' && (s.statistics?.PercentageInUse ?? 0) >= (thresholds?.critical ?? 90))
                .map(s => s.Name || s.ScopeId).join(', ')}
            </p>
          </div>
        </div>
      )}

      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard icon={NetworkIcon} label="Active Scopes" value={stats.activeCount} subtitle={`${stats.totalCount} total`} />
        <StatCard
          icon={ListIcon}
          label="Active Leases"
          value={stats.totalLeases.toLocaleString()}
          subtitle={`${(stats.totalUsed + stats.totalFree).toLocaleString()} total`}
        />
        <StatCard
          icon={TriangleAlertIcon}
          label="Critical Scopes"
          value={stats.critical}
          subtitle={<>&ge; {thresholds?.critical ?? 90}% utilized</>}
        />
        <StatCard
          icon={CircleCheckIcon}
          label="Healthy Scopes"
          value={stats.healthy}
          subtitle={`< ${thresholds?.warning ?? 75}% utilized`}
        />
      </div>

      <div className="mb-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <UtilizationDonut used={stats.totalUsed} free={stats.totalFree} />
        <BarChart scopes={sortedScopes} />
      </div>

      <div className="mb-6">
        <HistoryChart history={history} />
      </div>

      <SectionCard
        title="Scope Health"
        description="Quick utilization overview"
        actions={
          <div className="flex items-center gap-3">
            <SearchInput value={scopeSearch} onChange={setScopeSearch} placeholder="Search scopes..." className="w-56" />
            <Link to="/scopes" className="flex shrink-0 items-center gap-1 text-sm font-medium text-primary hover:text-primary/80">
              View all
              <ArrowRightIcon className="size-4" />
            </Link>
          </div>
        }
      >
        {filteredScopes.length === 0 && (
          <p className="py-4 text-center text-sm text-muted-foreground">No scopes match your search</p>
        )}
        {filteredScopes.map((scope) => (
          <ScopeHealthRow key={scope.ScopeId} scope={scope} thresholds={thresholds} />
        ))}
      </SectionCard>
    </Page>
  )
}
