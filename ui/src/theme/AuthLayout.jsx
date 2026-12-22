import './auth-layout.css'

// Full-page sign-in screen. The app passes its name, Lucide icon and accent;
// children are the sign-in controls. See THEME.md.
export default function AuthLayout({ appName, icon: Icon, tagline, accent = 'var(--primary)', footer, children }) {
  return (
    <div
      className="auth-layout grid min-h-svh grid-rows-[1fr_auto_1fr] justify-items-center gap-6 p-4"
      style={{ '--auth-accent': accent }}
    >
      <main className="auth-layout-card row-start-2 w-full max-w-sm rounded-xl border bg-card px-8 py-10 text-center text-card-foreground shadow-lg sm:px-10 sm:py-12">
        {Icon && (
          <div className="auth-layout-icon mx-auto mb-6 flex size-14 items-center justify-center rounded-xl text-primary-foreground">
            <Icon className="size-8" aria-hidden="true" />
          </div>
        )}
        <h1 className="text-2xl font-semibold tracking-tight">{appName}</h1>
        {tagline && <p className="mt-1.5 text-sm text-muted-foreground">{tagline}</p>}
        <div className="mt-8 flex flex-col gap-4">{children}</div>
      </main>
      {footer && <footer className="row-start-3 self-end text-center text-xs text-muted-foreground">{footer}</footer>}
    </div>
  )
}
