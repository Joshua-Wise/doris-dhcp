import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ListIcon, LockIcon, NetworkIcon } from 'lucide-react'
import { CommandGroup, CommandItem } from 'wise-ui/components/ui/command'
import CommandMenu from 'wise-ui/layout/CommandMenu'
import { globalSearch } from '../api/client'

const MIN_LENGTH = 2
const devicePath = (row) => (row.ClientId ? `/devices/${encodeURIComponent(row.ClientId)}` : `/scopes/${row.ScopeId}`)

function ResultItem({ value, icon: Icon, title, note, subtitle, aside, onSelect }) {
  return (
    <CommandItem value={value} onSelect={onSelect} className="gap-3 py-2">
      <Icon />
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium">
          {title}
          {note && <span className="font-normal text-muted-foreground"> &mdash; {note}</span>}
        </p>
        <p className="truncate font-mono text-xs text-muted-foreground">{subtitle}</p>
      </div>
      {aside && <span className="shrink-0 text-xs text-muted-foreground">{aside}</span>}
    </CommandItem>
  )
}

export default function GlobalSearchCommand({ open, onOpenChange }) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState(null)
  const [loading, setLoading] = useState(false)
  const debounceRef = useRef(null)
  // Bumped on every keystroke so a slow, older response is ignored
  const requestRef = useRef(0)
  const navigate = useNavigate()

  useEffect(() => () => clearTimeout(debounceRef.current), [])

  function handleQueryChange(value) {
    setQuery(value)
    clearTimeout(debounceRef.current)
    const request = ++requestRef.current
    if (value.trim().length < MIN_LENGTH) {
      setResults(null)
      setLoading(false)
      return
    }
    debounceRef.current = setTimeout(async () => {
      setLoading(true)
      let data = null
      try {
        data = await globalSearch(value.trim())
      } catch {
        // Shown as no results, same as before
      }
      if (request !== requestRef.current) return
      setResults(data)
      setLoading(false)
    }, 300)
  }

  function handleOpenChange(next) {
    handleQueryChange('')
    onOpenChange(next)
  }

  function go(path) {
    handleOpenChange(false)
    navigate(path)
  }

  const total = results ? results.scopes.length + results.leases.length + results.reservations.length : 0
  let message = null
  if (query.trim().length < MIN_LENGTH) message = 'Type at least 2 characters to search'
  else if (results && total === 0) message = <>No results for &ldquo;{query}&rdquo;</>

  return (
    <CommandMenu
      open={open}
      onOpenChange={handleOpenChange}
      title="Global search"
      placeholder="Search scopes, leases, reservations..."
      query={query}
      onQueryChange={handleQueryChange}
      loading={loading}
    >
      {message && <p className="px-5 py-8 text-center text-sm text-muted-foreground">{message}</p>}

      {results?.scopes.length > 0 && (
        <CommandGroup heading="Scopes">
          {results.scopes.map((s) => (
            <ResultItem
              key={s.ScopeId}
              value={`scope-${s.ScopeId}`}
              icon={NetworkIcon}
              title={s.Name || s.ScopeId}
              subtitle={s.ScopeId}
              onSelect={() => go(`/scopes/${s.ScopeId}`)}
            />
          ))}
        </CommandGroup>
      )}

      {results?.leases.length > 0 && (
        <CommandGroup heading="Leases">
          {results.leases.map((l, i) => (
            <ResultItem
              key={`${l.IPAddress}-${l.ScopeId}-${i}`}
              value={`lease-${l.IPAddress}-${i}`}
              icon={ListIcon}
              title={l.IPAddress}
              note={l.HostName}
              subtitle={l.ClientId}
              aside={l.ScopeId}
              onSelect={() => go(devicePath(l))}
            />
          ))}
        </CommandGroup>
      )}

      {results?.reservations.length > 0 && (
        <CommandGroup heading="Reservations">
          {results.reservations.map((r, i) => (
            <ResultItem
              key={`${r.IPAddress}-${r.ScopeId}-${i}`}
              value={`reservation-${r.IPAddress}-${i}`}
              icon={LockIcon}
              title={r.IPAddress}
              note={r.Name}
              subtitle={r.ClientId}
              aside={r.ScopeId}
              onSelect={() => go(devicePath(r))}
            />
          ))}
        </CommandGroup>
      )}
    </CommandMenu>
  )
}
