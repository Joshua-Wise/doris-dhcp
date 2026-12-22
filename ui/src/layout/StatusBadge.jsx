import { cn } from 'cn'
import { Badge } from '@/components/ui/badge'

const styles = {
  success: 'border-success/30 bg-success/10 text-success',
  warning: 'border-warning/30 bg-warning/10 text-warning',
  destructive: 'border-destructive/30 bg-destructive/10 text-destructive',
  info: 'border-info/30 bg-info/10 text-info',
  neutral: 'border-border bg-muted text-muted-foreground',
}

// The one status pill. `status` is what it means, never a color name.
export default function StatusBadge({ status = 'neutral', className, children }) {
  return (
    <Badge variant="outline" className={cn('gap-1.5', styles[status], className)}>
      <span className="size-1.5 rounded-full bg-current" />
      {children}
    </Badge>
  )
}
