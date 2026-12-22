import { Link } from 'react-router-dom'

export default function ScopeLink({ scopeId, name }) {
  return (
    <Link to={`/scopes/${scopeId}`} className="text-primary hover:text-primary/80 hover:underline">
      {name || scopeId}
    </Link>
  )
}
