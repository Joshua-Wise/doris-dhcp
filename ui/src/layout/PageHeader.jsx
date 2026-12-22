import { cn } from 'cn'

// Standard page padding and width. Pass a max-w-* class to narrow it.
export function Page({ className, children }) {
  return <div className={cn('mx-auto w-full max-w-[1400px] p-4 md:p-8', className)}>{children}</div>
}

export default function PageHeader({ title, description, actions, className }) {
  return (
    <div className={cn('mb-6 flex flex-wrap items-center justify-between gap-3', className)}>
      <div className="min-w-0">
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}
