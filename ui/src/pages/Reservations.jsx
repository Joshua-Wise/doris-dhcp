import { useId, useState, useMemo } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { PlusIcon, Trash2Icon } from 'lucide-react'
import { Button } from 'wise-ui/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from 'wise-ui/components/ui/dialog'
import { Input } from 'wise-ui/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from 'wise-ui/components/ui/select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from 'wise-ui/components/ui/table'
import PageHeader, { Page } from 'wise-ui/layout/PageHeader'
import SearchInput from 'wise-ui/layout/SearchInput'
import SectionCard from 'wise-ui/layout/SectionCard'
import StatusBadge from 'wise-ui/layout/StatusBadge'
import { getAllReservations, getScopes, createReservation, deleteReservation } from '../api/client'
import DeleteReservationDialog from '../components/DeleteReservationDialog'
import IpLink from '../components/IpLink'
import MacLink from '../components/MacLink'
import OuiLookup from '../components/OuiLookup'
import ScopeFilter from '../components/ScopeFilter'
import ScopeLink from '../components/ScopeLink'

const textFields = [
  { key: 'ip_address', label: 'IP Address', placeholder: 'e.g. 10.0.1.100', required: true },
  { key: 'client_id', label: 'MAC Address', placeholder: 'e.g. AA-BB-CC-DD-EE-FF', required: true },
  { key: 'name', label: 'Name', placeholder: 'Optional' },
  { key: 'description', label: 'Description', placeholder: 'Optional' },
]

function CreateReservationForm({ scopes, onClose, onCreated }) {
  const id = useId()
  const [form, setForm] = useState({ scope_id: '', ip_address: '', client_id: '', name: '', description: '' })
  const [error, setError] = useState('')

  const mutation = useMutation({
    mutationFn: createReservation,
    onSuccess: () => onCreated(),
    onError: (err) => setError(err.message),
  })

  function handleSubmit(e) {
    e.preventDefault()
    setError('')
    if (!form.scope_id || !form.ip_address || !form.client_id) {
      setError('Scope, IP address, and MAC address are required.')
      return
    }
    mutation.mutate(form)
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="space-y-1.5">
        <label htmlFor={`${id}-scope`} className="text-sm font-medium">Scope</label>
        <Select value={form.scope_id} onValueChange={(scope_id) => setForm({ ...form, scope_id })}>
          <SelectTrigger id={`${id}-scope`} className="w-full">
            <SelectValue placeholder="Select a scope..." />
          </SelectTrigger>
          <SelectContent position="popper">
            {(scopes || []).map(s => (
              <SelectItem key={s.ScopeId} value={s.ScopeId}>{s.Name || s.ScopeId} ({s.ScopeId})</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      {textFields.map(({ key, label, placeholder, required }) => (
        <div key={key} className="space-y-1.5">
          <label htmlFor={`${id}-${key}`} className="text-sm font-medium">{label}</label>
          <Input
            id={`${id}-${key}`}
            value={form[key]}
            onChange={(e) => setForm({ ...form, [key]: e.target.value })}
            placeholder={placeholder}
            required={required}
          />
        </div>
      ))}

      {error && (
        <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>
      )}

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
        <Button type="submit" disabled={mutation.isPending}>
          {mutation.isPending ? 'Creating...' : 'Create Reservation'}
        </Button>
      </DialogFooter>
    </form>
  )
}

export default function Reservations() {
  const queryClient = useQueryClient()
  const [search, setSearch] = useState('')
  const [scopeFilter, setScopeFilter] = useState('all')
  const [showCreate, setShowCreate] = useState(false)
  const [deleting, setDeleting] = useState(null)

  const { data: reservations, isLoading } = useQuery({
    queryKey: ['allReservations'],
    queryFn: getAllReservations,
  })

  const { data: scopes } = useQuery({
    queryKey: ['scopes'],
    queryFn: getScopes,
  })

  const deleteMutation = useMutation({
    mutationFn: ({ scopeId, ipAddress }) => deleteReservation(scopeId, ipAddress),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['allReservations'] })
      queryClient.invalidateQueries({ queryKey: ['reservations'] })
      setDeleting(null)
    },
  })

  const scopeNames = useMemo(() => {
    if (!scopes) return {}
    return Object.fromEntries(scopes.map(s => [s.ScopeId, s.Name || s.ScopeId]))
  }, [scopes])

  const uniqueScopes = useMemo(() => {
    if (!reservations) return []
    return [...new Set(reservations.map(r => r.ScopeId))].sort()
  }, [reservations])

  const filtered = useMemo(() => {
    if (!reservations) return []
    let result = reservations

    if (scopeFilter !== 'all') {
      result = result.filter(r => r.ScopeId === scopeFilter)
    }

    if (search.trim()) {
      const q = search.toLowerCase()
      const qNorm = q.replace(/[-:.]/g, '')
      result = result.filter(r =>
        (r.IPAddress || '').toLowerCase().includes(q) ||
        (r.Name || '').toLowerCase().includes(q) ||
        (r.Description || '').toLowerCase().includes(q) ||
        (r.ClientId || '').toLowerCase().replace(/[-:.]/g, '').includes(qNorm)
      )
    }

    return result
  }, [reservations, scopeFilter, search])

  function handleCreated() {
    setShowCreate(false)
    queryClient.invalidateQueries({ queryKey: ['allReservations'] })
    queryClient.invalidateQueries({ queryKey: ['reservations'] })
  }

  return (
    <Page>
      <PageHeader
        title="Reservations"
        description={reservations ? `${reservations.length} reservations across all scopes` : 'Loading...'}
        actions={
          <Button onClick={() => setShowCreate(true)}>
            <PlusIcon />
            New Reservation
          </Button>
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SearchInput value={search} onChange={setSearch} placeholder="IP, name, MAC..." className="w-full sm:w-80" />
        <ScopeFilter value={scopeFilter} onChange={setScopeFilter} scopeIds={uniqueScopes} scopeNames={scopeNames} />
        <span className="text-sm text-muted-foreground sm:ml-auto">{filtered.length} results</span>
      </div>

      {isLoading && <p className="text-muted-foreground">Loading reservations...</p>}

      {filtered.length > 0 && (
        <SectionCard>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>IP Address</TableHead>
                <TableHead>MAC Address</TableHead>
                <TableHead>Name</TableHead>
                <TableHead>Description</TableHead>
                <TableHead>Scope</TableHead>
                <TableHead>Type</TableHead>
                <TableHead className="w-16"><span className="sr-only">Actions</span></TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {filtered.map((res, i) => (
                <TableRow key={`${res.IPAddress}-${res.ScopeId}-${i}`}>
                  <TableCell><IpLink ip={res.IPAddress} /></TableCell>
                  <TableCell>
                    <MacLink mac={res.ClientId} />
                    <OuiLookup mac={res.ClientId} />
                  </TableCell>
                  <TableCell className="max-w-48 truncate" title={res.Name || undefined}>{res.Name || '—'}</TableCell>
                  <TableCell className="max-w-60 truncate text-xs text-muted-foreground" title={res.Description || undefined}>
                    {res.Description || '—'}
                  </TableCell>
                  <TableCell><ScopeLink scopeId={res.ScopeId} name={scopeNames[res.ScopeId]} /></TableCell>
                  <TableCell><StatusBadge status="info">{res.Type || '—'}</StatusBadge></TableCell>
                  <TableCell>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      className="text-muted-foreground hover:text-destructive"
                      title="Delete reservation"
                      aria-label={`Delete reservation ${res.IPAddress}`}
                      onClick={() => setDeleting(res)}
                    >
                      <Trash2Icon />
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </SectionCard>
      )}

      {!isLoading && filtered.length === 0 && reservations && (
        <SectionCard>
          <p className="py-16 text-center text-muted-foreground">No reservations match your filters</p>
        </SectionCard>
      )}

      <Dialog open={showCreate} onOpenChange={setShowCreate}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>New Reservation</DialogTitle>
            <DialogDescription>Always give a device the same IP address.</DialogDescription>
          </DialogHeader>
          <CreateReservationForm scopes={scopes} onClose={() => setShowCreate(false)} onCreated={handleCreated} />
        </DialogContent>
      </Dialog>

      <DeleteReservationDialog reservation={deleting} mutation={deleteMutation} onClose={() => setDeleting(null)} />
    </Page>
  )
}
