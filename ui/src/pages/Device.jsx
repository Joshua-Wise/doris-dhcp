import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { Badge } from 'wise-ui/components/ui/badge'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from 'wise-ui/components/ui/table'
import PageHeader, { Page } from 'wise-ui/layout/PageHeader'
import SectionCard from 'wise-ui/layout/SectionCard'
import { getDevice, getDeviceHistory } from '../api/client'
import IpLink from '../components/IpLink'
import IpTimeline from '../components/IpTimeline'
import LeaseStatus from '../components/LeaseStatus'
import ScopeLink from '../components/ScopeLink'
import { formatDateTime } from '../lib/format'

export default function Device() {
  const { mac } = useParams()

  const { data: device, isLoading, error } = useQuery({
    queryKey: ['device', mac],
    queryFn: () => getDevice(mac),
  })

  const { data: history } = useQuery({
    queryKey: ['deviceHistory', mac],
    queryFn: () => getDeviceHistory(mac),
    enabled: !!device,
  })

  if (isLoading) {
    return <Page><p className="text-muted-foreground">Loading device...</p></Page>
  }

  if (error) {
    return (
      <Page className="max-w-[1100px]">
        <p className="text-muted-foreground">Could not load device <span className="font-mono">{mac}</span>: {error.message}</p>
        <Link to="/leases" className="text-primary hover:text-primary/80 text-sm mt-2 inline-block">Back to leases</Link>
      </Page>
    )
  }

  const hasCurrent = device.leases.length > 0 || device.reservations.length > 0

  return (
    <Page className="max-w-[1100px]">
      <PageHeader
        title={
          <span className="flex flex-wrap items-center gap-3">
            <span className="font-mono">{device.mac}</span>
            {device.vendor && <Badge variant="secondary">{device.vendor}</Badge>}
          </span>
        }
        description={device.hostnames.length > 0 ? device.hostnames.join(', ') : 'No hostname recorded'}
      />

      {/* Current leases */}
      <SectionCard className="mb-6" title="Current Addresses" description="Leases held as of the last sync">
        {device.leases.length === 0 ? (
          <p className="px-4 py-6 text-sm text-muted-foreground">No active leases</p>
        ) : (
          <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>IP Address</TableHead>
                  <TableHead>Scope</TableHead>
                  <TableHead>Hostname</TableHead>
                  <TableHead>Expiry</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {device.leases.map((l, i) => (
                  <TableRow key={`${l.IPAddress}-${l.ScopeId}-${i}`}>
                    <TableCell><IpLink ip={l.IPAddress} /></TableCell>
                    <TableCell>
                      <ScopeLink scopeId={l.ScopeId} />
                    </TableCell>
                    <TableCell>{l.HostName || '—'}</TableCell>
                    <TableCell className="text-xs text-muted-foreground">{formatDateTime(l.LeaseExpiryTime)}</TableCell>
                    <TableCell><LeaseStatus state={l.AddressState} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
        )}
      </SectionCard>

      {/* Reservations */}
      {device.reservations.length > 0 && (
        <SectionCard className="mb-6" title="Reservations">
          <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>IP Address</TableHead>
                  <TableHead>Scope</TableHead>
                  <TableHead>Name</TableHead>
                  <TableHead>Type</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {device.reservations.map((r, i) => (
                  <TableRow key={`${r.IPAddress}-${r.ScopeId}-${i}`}>
                    <TableCell><IpLink ip={r.IPAddress} /></TableCell>
                    <TableCell>
                      <ScopeLink scopeId={r.ScopeId} />
                    </TableCell>
                    <TableCell>{r.Name || '—'}</TableCell>
                    <TableCell className="text-muted-foreground">{r.Type || '—'}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
        </SectionCard>
      )}

      {/* History */}
      <SectionCard className="mb-6"
        title="IP History"
        description="Recorded at each sync; an interval covers continuous tenancy of an address"
      >
        {!history || history.length === 0 ? (
          <p className="px-4 py-6 text-sm text-muted-foreground">
            {hasCurrent
              ? 'No history recorded yet — intervals appear after the next sync.'
              : 'No history recorded for this device.'}
          </p>
        ) : (
          <>
          <div className="border-b px-4 py-4">
            <IpTimeline history={history} />
          </div>
          <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>IP Address</TableHead>
                  <TableHead>Scope</TableHead>
                  <TableHead>Hostname</TableHead>
                  <TableHead>First Seen</TableHead>
                  <TableHead>Last Seen</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {history.map((h, i) => (
                  <TableRow key={`${h.IPAddress}-${h.first_seen}-${i}`}>
                    <TableCell><IpLink ip={h.IPAddress} /></TableCell>
                    <TableCell>
                      <ScopeLink scopeId={h.ScopeId} />
                    </TableCell>
                    <TableCell>{h.HostName || '—'}</TableCell>
                    <TableCell className="text-xs text-muted-foreground">{formatDateTime(h.first_seen)}</TableCell>
                    <TableCell className="text-xs text-muted-foreground">{formatDateTime(h.last_seen)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </>
        )}
      </SectionCard>
    </Page>
  )
}
