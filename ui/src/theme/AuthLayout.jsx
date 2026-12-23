import BrandMark from '@/layout/BrandMark'
import { useAppConfig } from '@/layout/ThemeProvider'
import './auth-layout.css'

// Full-page sign-in screen. Name, icon, accent and footer come from the app
// config; children are the sign-in controls. See THEME.md.
export default function AuthLayout({ tagline, footer, children }) {
  const config = useAppConfig()
  const line = tagline ?? config.tagline
  const version = config.version && `v${config.version}`
  const bottom = footer ?? [version, config.orgName].filter(Boolean).join(' · ')

  return (
    <div className="auth-layout grid min-h-svh grid-rows-[1fr_auto_1fr] justify-items-center gap-6 p-4">
      <main className="auth-layout-card row-start-2 w-full max-w-sm rounded-xl border bg-card px-8 py-10 text-center text-card-foreground shadow-lg sm:px-10 sm:py-12">
        <BrandMark
          icon={config.icon}
          className={`mx-auto mb-6 size-14 ${typeof config.icon === 'string' ? '' : 'auth-layout-icon rounded-xl'}`}
          iconClassName="size-8"
        />
        <h1 className="text-2xl font-semibold tracking-tight">{config.name}</h1>
        {line && <p className="mt-1.5 text-sm text-muted-foreground">{line}</p>}
        <div className="mt-8 flex flex-col gap-4">{children}</div>
      </main>
      {bottom && <footer className="row-start-3 self-end text-center text-xs text-muted-foreground">{bottom}</footer>}
    </div>
  )
}
