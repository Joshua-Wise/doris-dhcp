import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowLeftIcon, ClockIcon, FileTextIcon, GlobeIcon, NetworkIcon, PlusIcon, Trash2Icon } from 'lucide-react'
import { Button } from 'wise-ui/components/ui/button'
import { Card } from 'wise-ui/components/ui/card'
import { Input } from 'wise-ui/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from 'wise-ui/components/ui/table'
import DataTable from 'wise-ui/layout/DataTable'
import { Page } from 'wise-ui/layout/PageHeader'
import SectionCard from 'wise-ui/layout/SectionCard'
import { getMe, getScopes, getLeases, getReservations, getScopeOptions, createReservation, deleteReservation, setScopeState } from '../api/client'
import DeleteReservationDialog from '../components/DeleteReservationDialog'
import DonutChart from '../components/DonutChart'
import InlineConfirm from '../components/InlineConfirm'
import IpLink from '../components/IpLink'
import LeaseStatus from '../components/LeaseStatus'
import MacLink from '../components/MacLink'
import OuiLookup from '../components/OuiLookup'
import ScopeBadge from '../components/ScopeBadge'
import { formatDateTime, stripHwPrefix, subnetToCidr } from '../lib/format'

function UsageCard({ used, reserved, free }) {
  const total = used + free
  const pct = total > 0 ? Math.round((used / total) * 100) : 0
  const dynamic = used - reserved
  const rows = [
    { label: 'Dynamic', value: dynamic, className: 'bg-chart-1' },
    { label: 'Reserved', value: reserved, className: 'bg-chart-4' },
    { label: 'Available', value: free, className: 'bg-muted-foreground/25' },
  ]

  return (
    <Card className="gap-0 p-6">
      <h2 className="font-semibold">IP Usage</h2>
      <p className="mb-4 text-sm text-muted-foreground">{used} of {total} addresses</p>
      <div className="flex flex-col items-center">
        <DonutChart
          total={total}
          pct={pct}
          segments={[
            { value: dynamic, className: 'stroke-chart-1' },
            { value: reserved, className: 'stroke-chart-4' },
          ]}
        />
        <div className="mt-4 flex w-full flex-col gap-2 text-sm">
          {rows.map(({ label, value, className }) => (
            <div key={label} className="flex items-center justify-between">
              <span className="flex items-center gap-2 text-muted-foreground">
                <span className={`size-2.5 rounded-full ${className}`} />
                {label}
              </span>
              <span className="font-semibold">{value}</span>
            </div>
          ))}
        </div>
      </div>
    </Card>
  )
}

function ConfigItem({ icon: Icon, label, value }) {
  return (
    <div className="flex items-start gap-2">
      <Icon className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
      <div className="min-w-0">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="font-mono text-sm font-semibold break-words">{value}</p>
      </div>
    </div>
  )
}

function ConfigCard({ scope }) {
  return (
    <Card className="gap-0 p-6">
      <h2 className="mb-4 font-semibold">Scope Configuration</h2>
      <div className="grid grid-cols-2 gap-x-8 gap-y-4">
        <ConfigItem icon={FileTextIcon} label="Start IP" value={scope.StartRange} />
        <ConfigItem icon={FileTextIcon} label="End IP" value={scope.EndRange} />
        <ConfigItem icon={GlobeIcon} label="Subnet Mask" value={scope.SubnetMask} />
        <ConfigItem icon={ClockIcon} label="Lease Duration" value={scope.LeaseDuration || '—'} />
      </div>
      {scope.Description && (
        <div className="mt-4 border-t pt-4">
          <p className="mb-1 text-xs text-muted-foreground">Description</p>
          <p className="text-sm">{scope.Description}</p>
        </div>
      )}
    </Card>
  )
}

const macCell = (info) => <span><MacLink mac={info.getValue()} /><OuiLookup mac={info.getValue()} /></span>
const textCell = (info) => info.getValue() || '—'

const baseLeaseColumns = [
  { accessorKey: 'IPAddress', header: 'IP Address', cell: (info) => <IpLink ip={info.getValue()} /> },
  { accessorKey: 'ClientId', header: 'MAC Address', cell: macCell },
  { accessorKey: 'HostName', header: 'Hostname', cell: textCell },
  { accessorKey: 'AddressState', header: 'Status', cell: (info) => <LeaseStatus state={info.getValue()} /> },
  {
    accessorKey: 'LeaseExpiryTime',
    header: 'Lease Expiry',
    cell: (info) => <span className="text-xs text-muted-foreground">{formatDateTime(info.getValue())}</span>,
  },
]

const baseReservationColumns = [
  { accessorKey: 'IPAddress', header: 'IP Address', cell: (info) => <IpLink ip={info.getValue()} /> },
  { accessorKey: 'ClientId', header: 'MAC Address', cell: macCell },
  { accessorKey: 'Name', header: 'Name', cell: textCell },
  { accessorKey: 'Description', header: 'Description', cell: textCell },
  { accessorKey: 'Type', header: 'Type', cell: textCell },
]

const formFields = [
  { key: 'ip_address', placeholder: 'IP Address' },
  { key: 'client_id', placeholder: 'MAC (AA-BB-CC-DD-EE-FF)' },
  { key: 'name', placeholder: 'Name (optional)' },
  { key: 'description', placeholder: 'Description (optional)' },
]

function InlineCreateReservation({ scopeId, onCreated }) {
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({ ip_address: '', client_id: '', name: '', description: '' })
  const [error, setError] = useState('')

  const mutation = useMutation({
    mutationFn: (data) => createReservation({ ...data, scope_id: scopeId }),
    onSuccess: () => {
      onCreated()
      setOpen(false)
      setForm({ ip_address: '', client_id: '', name: '', description: '' })
      setError('')
    },
    onError: (err) => setError(err.message),
  })

  if (!open) {
    return (
      <Button variant="ghost" size="sm" className="text-primary hover:text-primary" onClick={() => setOpen(true)}>
        <PlusIcon />
        Add Reservation
      </Button>
    )
  }

  function handleSubmit(e) {
    e.preventDefault()
    if (form.ip_address && form.client_id) mutation.mutate(form)
    else setError('IP and MAC are required.')
  }

  return (
    <form onSubmit={handleSubmit} className="rounded-lg border bg-muted/50 p-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {formFields.map(({ key, placeholder }) => (
          <Input
            key={key}
            value={form[key]}
            onChange={(e) => setForm({ ...form, [key]: e.target.value })}
            placeholder={placeholder}
            aria-label={placeholder}
            className="bg-background"
          />
        ))}
      </div>
      {error && <p role="alert" className="mt-2 text-xs text-destructive">{error}</p>}
      <div className="mt-3 flex gap-2">
        <Button type="submit" size="sm" disabled={mutation.isPending}>
          {mutation.isPending ? 'Creating...' : 'Create'}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={() => { setOpen(false); setError('') }}>Cancel</Button>
      </div>
    </form>
  )
}

export default function ScopeDetail() {
  const { scopeId } = useParams()
  const queryClient = useQueryClient()
  const [deleting, setDeleting] = useState(null)
  const [reservingIp, setReservingIp] = useState(null)
  const [confirmingState, setConfirmingState] = useState(false)

  const stateMutation = useMutation({
    mutationFn: (state) => setScopeState(scopeId, state),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['scopes'] })
      setConfirmingState(false)
    },
  })

  const reserveMutation = useMutation({
    mutationFn: (data) => createReservation(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['reservations', scopeId] })
      queryClient.invalidateQueries({ queryKey: ['allReservations'] })
      queryClient.invalidateQueries({ queryKey: ['leases', scopeId] })
      setReservingIp(null)
    },
  })

  const deleteMutation = useMutation({
    mutationFn: ({ scopeId, ipAddress }) => deleteReservation(scopeId, ipAddress),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['reservations', scopeId] })
      queryClient.invalidateQueries({ queryKey: ['allReservations'] })
      setDeleting(null)
    },
  })

  // Only admins may turn a scope on or off; the agent enforces it too
  const { data: me } = useQuery({ queryKey: ['me'], queryFn: getMe })

  const { data: scopes } = useQuery({
    queryKey: ['scopes'],
    queryFn: getScopes,
  })

  const scope = scopes?.find(s => s.ScopeId === scopeId)

  const { data: leases, isLoading: leasesLoading } = useQuery({
    queryKey: ['leases', scopeId],
    queryFn: () => getLeases(scopeId),
  })

  const { data: reservations } = useQuery({
    queryKey: ['reservations', scopeId],
    queryFn: () => getReservations(scopeId),
  })

  const { data: options } = useQuery({
    queryKey: ['options', scopeId],
    queryFn: () => getScopeOptions(scopeId),
  })

  const stats = scope?.statistics
  const used = stats?.AddressesInUse ?? 0
  const free = stats?.AddressesFree ?? 0
  const reserved = stats?.ReservedAddress ?? 0

  const isActive = scope?.State === 'Active'

  // Lease stats summary
  const leaseCount = leases?.length ?? 0
  const activeLeases = leases?.filter(l => (l.AddressState || '').toLowerCase().includes('active')).length ?? 0
  const reservedLeases = leases?.filter(l => (l.AddressState || '').toLowerCase().includes('reservation')).length ?? 0
  const otherLeases = leaseCount - activeLeases - reservedLeases

  const leaseColumns = [...baseLeaseColumns, {
    id: 'reserve',
    header: '',
    cell: (info) => {
      const row = info.row.original
      if ((row.AddressState || '').toLowerCase().includes('reservation')) return null
      if (reservingIp === row.IPAddress) {
        return (
          <InlineConfirm
            pending={reserveMutation.isPending}
            onConfirm={() => reserveMutation.mutate({
              scope_id: scopeId,
              ip_address: row.IPAddress,
              client_id: stripHwPrefix(row.ClientId),
              name: row.HostName || '',
            })}
            onCancel={() => setReservingIp(null)}
          />
        )
      }
      return (
        <div className="flex justify-end">
          <Button
            variant="ghost"
            size="xs"
            className="text-muted-foreground hover:text-primary"
            title="Convert to reservation"
            onClick={() => setReservingIp(row.IPAddress)}
          >
            Reserve
          </Button>
        </div>
      )
    },
  }]

  const reservationColumns = [...baseReservationColumns, {
    id: 'actions',
    header: '',
    cell: (info) => (
      <Button
        variant="ghost"
        size="icon-sm"
        className="text-muted-foreground hover:text-destructive"
        title="Delete reservation"
        aria-label={`Delete reservation ${info.row.original.IPAddress}`}
        onClick={() => setDeleting(info.row.original)}
      >
        <Trash2Icon />
      </Button>
    ),
  }]

  return (
    <Page>
      <Link to="/scopes" className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted-foreground transition hover:text-primary">
        <ArrowLeftIcon className="size-4" />
        Back to Scopes
      </Link>

      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 items-center gap-4">
          <div className="flex size-12 shrink-0 items-center justify-center rounded-xl bg-muted text-muted-foreground">
            <NetworkIcon className="size-6" />
          </div>
          <div className="min-w-0">
            <h1 className="text-2xl font-bold tracking-tight">{scope?.Name || scopeId}</h1>
            <p className="font-mono text-sm text-muted-foreground">
              {scopeId}/{scope ? subnetToCidr(scope.SubnetMask) : ''} — {scope?.SubnetMask}
            </p>
          </div>
        </div>
        {scope && (
          <div className="flex items-center gap-3">
            <ScopeBadge scope={scope} />
            {me?.is_admin && (confirmingState ? (
              <InlineConfirm
                destructive={isActive}
                label={`Confirm ${isActive ? 'deactivate' : 'activate'}`}
                pending={stateMutation.isPending}
                onConfirm={() => stateMutation.mutate(isActive ? 'Inactive' : 'Active')}
                onCancel={() => setConfirmingState(false)}
              />
            ) : (
              <Button variant="outline" size="sm" onClick={() => setConfirmingState(true)}>
                {isActive ? 'Deactivate' : 'Activate'}
              </Button>
            ))}
          </div>
        )}
      </div>
      {stateMutation.isError && (
        <p role="alert" className="mb-4 text-sm text-destructive">Failed to change scope state: {stateMutation.error.message}</p>
      )}

      {scope && (
        <div className="mb-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
          <UsageCard used={used} reserved={reserved} free={free} />
          <ConfigCard scope={scope} />
        </div>
      )}

      {options && options.length > 0 && (
        <SectionCard title="DHCP Options" description="Scope-level option values (DNS, gateway, etc.)" className="mb-6">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-20">Option</TableHead>
                <TableHead>Name</TableHead>
                <TableHead>Value</TableHead>
                <TableHead className="w-24">Type</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {options.map((opt) => (
                <TableRow key={opt.OptionId}>
                  <TableCell className="font-mono text-xs text-muted-foreground">{opt.OptionId}</TableCell>
                  <TableCell className="font-medium">{opt.Name || '—'}</TableCell>
                  <TableCell className="font-mono whitespace-normal">{opt.Value || '—'}</TableCell>
                  <TableCell className="text-xs text-muted-foreground">{opt.Type || '—'}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </SectionCard>
      )}

      <SectionCard
        title="Leases"
        description={[
          `${activeLeases} active`,
          reservedLeases > 0 && `${reservedLeases} reserved`,
          otherLeases > 0 && `${otherLeases} other`,
        ].filter(Boolean).join(' · ')}
        className="mb-6"
      >
        {leasesLoading
          ? <p className="p-6 text-muted-foreground">Loading leases...</p>
          : <DataTable columns={leaseColumns} data={leases || []} filterPlaceholder="Filter leases..." />}
      </SectionCard>

      <SectionCard title="Reservations" description={`${reservations?.length ?? 0} configured`}>
        <div className="border-b px-4 py-3">
          <InlineCreateReservation
            scopeId={scopeId}
            onCreated={() => {
              queryClient.invalidateQueries({ queryKey: ['reservations', scopeId] })
              queryClient.invalidateQueries({ queryKey: ['allReservations'] })
            }}
          />
        </div>
        {reservations && reservations.length > 0 && (
          <DataTable columns={reservationColumns} data={reservations} filterPlaceholder="Filter reservations..." />
        )}
      </SectionCard>

      <DeleteReservationDialog reservation={deleting} mutation={deleteMutation} onClose={() => setDeleting(null)} />
    </Page>
  )
}
