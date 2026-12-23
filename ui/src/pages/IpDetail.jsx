import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from 'wise-ui/components/ui/table'
import PageHeader, { Page } from 'wise-ui/layout/PageHeader'
import SectionCard from 'wise-ui/layout/SectionCard'
import { getIpInfo } from '../api/client'
import MacLink from '../components/MacLink'
import ScopeLink from '../components/ScopeLink'
import { formatDateTime } from '../lib/format'

export default function IpDetail() {
  const { ip } = useParams()

  const { data, isLoading, error } = useQuery({
    queryKey: ['ipInfo', ip],
    queryFn: () => getIpInfo(ip),
  })

  if (isLoading) {
    return <Page><p className="text-muted-foreground">Loading IP details...</p></Page>
  }

  if (error) {
    return (
      <Page className="max-w-[1100px]">
        <p className="text-muted-foreground">Could not load <span className="font-mono">{ip}</span>: {error.message}</p>
        <Link to="/leases" className="text-primary hover:text-primary/80 text-sm mt-2 inline-block">Back to leases</Link>
      </Page>
    )
  }

  const scope = data.leases[0]?.ScopeId || data.reservations[0]?.ScopeId || data.history[0]?.ScopeId

  return (
    <Page className="max-w-[1100px]">
      <PageHeader
        title={<span className="font-mono">{data.ip}</span>}
        description={scope ? <>In scope <ScopeLink scopeId={scope} /></> : 'Not seen in any scope'}
      />

      <SectionCard className="mb-6" title="Current Holder" description="As of the last sync">
        {data.leases.length === 0 && data.reservations.length === 0 ? (
          <p className="px-4 py-6 text-sm text-muted-foreground">No active lease or reservation on this address</p>
        ) : (
          <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>MAC Address</TableHead>
                  <TableHead>Hostname</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Expiry</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.leases.map((l, i) => (
                  <TableRow key={`l-${i}`}>
                    <TableCell><MacLink mac={l.ClientId} /></TableCell>
                    <TableCell>{l.HostName || '—'}</TableCell>
                    <TableCell className="text-muted-foreground">Lease ({l.AddressState})</TableCell>
                    <TableCell className="text-xs text-muted-foreground">{formatDateTime(l.LeaseExpiryTime)}</TableCell>
                  </TableRow>
                ))}
                {data.reservations.map((r, i) => (
                  <TableRow key={`r-${i}`}>
                    <TableCell><MacLink mac={r.ClientId} /></TableCell>
                    <TableCell>{r.Name || '—'}</TableCell>
                    <TableCell className="text-muted-foreground">Reservation{r.Type ? ` (${r.Type})` : ''}</TableCell>
                    <TableCell className="text-xs text-muted-foreground">—</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
        )}
      </SectionCard>

      <SectionCard className="mb-6"
        title="Device History"
        description="Devices that have held this address; recorded at each sync"
      >
        {data.history.length === 0 ? (
          <p className="px-4 py-6 text-sm text-muted-foreground">No history recorded yet for this address.</p>
        ) : (
          <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>MAC Address</TableHead>
                  <TableHead>Hostname</TableHead>
                  <TableHead>Scope</TableHead>
                  <TableHead>First Seen</TableHead>
                  <TableHead>Last Seen</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.history.map((h, i) => (
                  <TableRow key={`${h.mac}-${h.first_seen}-${i}`}>
                    <TableCell><MacLink mac={h.mac} /></TableCell>
                    <TableCell>{h.HostName || '—'}</TableCell>
                    <TableCell>
                      <ScopeLink scopeId={h.ScopeId} />
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">{formatDateTime(h.first_seen)}</TableCell>
                    <TableCell className="text-xs text-muted-foreground">{formatDateTime(h.last_seen)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
        )}
      </SectionCard>
    </Page>
  )
}
