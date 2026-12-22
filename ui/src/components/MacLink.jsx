import { Link } from 'react-router-dom'

// A MAC address that links to the device page. Renders an em-dash when
// there is no MAC (some leases have non-MAC ClientIds).
export default function MacLink({ mac }) {
  if (!mac) return <span className="font-mono text-xs text-muted-foreground">&mdash;</span>
  return (
    <Link
      to={`/devices/${encodeURIComponent(mac)}`}
      title="View device"
      className="font-mono text-xs text-muted-foreground hover:text-primary hover:underline"
    >
      {mac}
    </Link>
  )
}
