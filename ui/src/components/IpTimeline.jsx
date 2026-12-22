import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

const MAX_ROWS = 12

function formatTick(t) {
  return new Date(t).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

function formatFull(iso) {
  const d = new Date(iso)
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) +
    ' ' + d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
}

function buildModel(history) {
  if (!history || history.length === 0) return null
  const now = Date.now()
  let min = Infinity
  for (const h of history) {
    const t = new Date(h.first_seen).getTime()
    if (!Number.isNaN(t)) min = Math.min(min, t)
  }
  if (!Number.isFinite(min)) return null
  const span = Math.max(now - min, 60 * 60000)

  const byIp = new Map()
  for (const h of history) {
    if (!byIp.has(h.IPAddress)) byIp.set(h.IPAddress, [])
    byIp.get(h.IPAddress).push(h)
  }
  const rows = [...byIp.entries()]
    .map(([ip, entries]) => ({
      ip,
      entries,
      latest: Math.max(...entries.map(e => new Date(e.last_seen).getTime())),
    }))
    .sort((a, b) => b.latest - a.latest)

  return { min, now, span, rows: rows.slice(0, MAX_ROWS), hidden: Math.max(rows.length - MAX_ROWS, 0) }
}

// Gantt-style tenancy bars: one row per IP, one bar per continuous interval.
// Identity lives in the row labels, so all bars share the accent hue; the
// table rendered alongside remains the canonical/accessible view.
export default function IpTimeline({ history }) {
  const [tip, setTip] = useState(null)
  const model = useMemo(() => buildModel(history), [history])

  if (!model) return null
  const pct = (t) => Math.min(Math.max(((t - model.min) / model.span) * 100, 0), 100)

  return (
    <div className="relative">
      {/* Time axis */}
      <div className="flex items-center gap-3 mb-1">
        <span className="w-32 shrink-0" />
        <div className="flex-1 flex justify-between text-[10px] text-muted-foreground">
          <span>{formatTick(model.min)}</span>
          <span>{formatTick(model.min + model.span / 2)}</span>
          <span>Now</span>
        </div>
      </div>

      {model.rows.map((row) => (
        <div key={row.ip} className="flex items-center gap-3 py-1">
          <Link
            to={`/ips/${row.ip}`}
            className="w-32 shrink-0 font-mono text-xs text-muted-foreground hover:text-primary hover:underline truncate text-right"
          >
            {row.ip}
          </Link>
          <div className="relative flex-1 h-4 rounded bg-muted">
            {/* mid gridline */}
            <span className="absolute inset-y-0 left-1/2 w-px bg-border" />
            {row.entries.map((e, i) => {
              const left = pct(new Date(e.first_seen).getTime())
              const width = Math.max(pct(new Date(e.last_seen).getTime()) - left, 0.8)
              return (
                <span
                  key={i}
                  className="absolute top-0.5 h-3 rounded bg-chart-1 hover:bg-chart-1/80 cursor-default"
                  style={{ left: `${left}%`, width: `${Math.min(width, 100 - left)}%` }}
                  onMouseEnter={(ev) => setTip({ x: ev.clientX, y: ev.clientY, entry: e })}
                  onMouseMove={(ev) => setTip({ x: ev.clientX, y: ev.clientY, entry: e })}
                  onMouseLeave={() => setTip(null)}
                />
              )
            })}
          </div>
        </div>
      ))}

      {model.hidden > 0 && (
        <p className="text-xs text-muted-foreground mt-1 ml-35">+ {model.hidden} more addresses in the table below</p>
      )}

      {/* Tooltip */}
      {tip && (
        <div
          className="fixed z-50 pointer-events-none rounded-lg border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-lg"
          style={{ left: tip.x + 12, top: tip.y + 12 }}
        >
          <p className="font-mono font-medium">{tip.entry.IPAddress}</p>
          <p className="mt-0.5">{formatFull(tip.entry.first_seen)} &rarr; {formatFull(tip.entry.last_seen)}</p>
          <p className="text-muted-foreground">{tip.entry.ScopeId}{tip.entry.HostName ? ` · ${tip.entry.HostName}` : ''}</p>
        </div>
      )}
    </div>
  )
}
