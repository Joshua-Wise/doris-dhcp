const RADIUS = 45
const CIRCUMFERENCE = 2 * Math.PI * RADIUS

// segments: [{ value, className }] drawn in order over a track of `total`
export default function DonutChart({ segments, total, pct }) {
  const arcs = segments.map((segment, i) => ({
    className: segment.className,
    length: total > 0 ? (segment.value / total) * CIRCUMFERENCE : 0,
    offset: total > 0 ? (segments.slice(0, i).reduce((sum, s) => sum + s.value, 0) / total) * CIRCUMFERENCE : 0,
  }))

  return (
    <div className="relative size-44">
      <svg viewBox="0 0 100 100" className="size-full -rotate-90" aria-hidden="true">
        <circle cx="50" cy="50" r={RADIUS} fill="none" strokeWidth="10" className="stroke-muted-foreground/25" />
        {arcs.map(({ className, length, offset }) => (
          <circle
            key={className}
            cx="50" cy="50" r={RADIUS} fill="none" strokeWidth="10"
            className={className}
            strokeDasharray={`${length} ${CIRCUMFERENCE - length}`}
            strokeDashoffset={-offset}
          />
        ))}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-3xl font-bold">{pct}%</span>
        <span className="text-xs text-muted-foreground">used</span>
      </div>
    </div>
  )
}
