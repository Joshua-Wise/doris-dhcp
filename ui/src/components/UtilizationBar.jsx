import { cn } from 'cn'

const fills = {
  normal: 'bg-chart-1',
  warning: 'bg-warning',
  critical: 'bg-destructive',
  inactive: 'bg-muted-foreground/40',
}

export default function UtilizationBar({ pct, level = 'normal' }) {
  return (
    <div className="h-2 w-full rounded-full bg-muted">
      <div className={cn('h-2 rounded-full transition-all', fills[level])} style={{ width: `${Math.min(pct, 100)}%` }} />
    </div>
  )
}
