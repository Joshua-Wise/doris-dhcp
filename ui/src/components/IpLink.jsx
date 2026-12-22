import { Link } from 'react-router-dom'

// An IP address that links to its IP-history page.
export default function IpLink({ ip, className = 'text-sm' }) {
  if (!ip) return <span className={`font-mono text-muted-foreground ${className}`}>&mdash;</span>
  return (
    <Link
      to={`/ips/${ip}`}
      title="View IP history"
      className={`font-mono text-foreground hover:text-primary hover:underline ${className}`}
    >
      {ip}
    </Link>
  )
}
