import { useState } from 'react'
import { LayoutDashboardIcon, ListIcon, LockIcon, NetworkIcon, RefreshCwIcon, UsersIcon, WifiIcon } from 'lucide-react'
import { Button } from '@/components/ui/button'
import AppShell from '@/layout/AppShell'
import { SearchButton } from '@/layout/CommandMenu'
import ThemeToggle from '@/layout/ThemeToggle'
import UserMenu from '@/layout/UserMenu'
import { useAuth } from '../contexts/AuthContext'
import ApiKeyBanner from './ApiKeyBanner'
import GlobalSearchCommand from './GlobalSearchCommand'
import ServerStatus, { OnlineStatus } from './ServerStatus'
import { formatSyncAge } from './formatSyncAge'
import { useAppStatus } from './useAppStatus'

const brand = { name: 'Doris', tagline: 'Network Manager', icon: WifiIcon }

const navItems = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboardIcon, end: true },
  { to: '/scopes', label: 'Scopes', icon: NetworkIcon },
  { to: '/leases', label: 'Leases', icon: ListIcon },
  { to: '/reservations', label: 'Reservations', icon: LockIcon },
]
const adminItems = [{ to: '/users', label: 'Users', icon: UsersIcon }]

function SyncButton({ syncStatus, isSyncing, onSync }) {
  const age = syncStatus ? formatSyncAge(syncStatus.last_sync) : '...'
  return (
    <Button variant="ghost" size="sm" onClick={onSync} disabled={isSyncing} title={isSyncing ? `Full sync running in the background; it can take several minutes. Last sync: ${age}` : `Last sync: ${age}`} aria-label="Sync now">
      <RefreshCwIcon className={isSyncing ? 'animate-spin' : ''} />
      <span className="hidden sm:inline">{isSyncing ? 'Syncing...' : 'Sync Now'}</span>
      <span className="hidden text-xs font-normal text-muted-foreground sm:inline">{age}</span>
    </Button>
  )
}

export default function DorisShell({ children }) {
  const { user, logout } = useAuth()
  const [searchOpen, setSearchOpen] = useState(false)
  const { health, me, syncStatus, authError, isOnline, isSyncing, syncNow, refreshAll } = useAppStatus()

  return (
    <AppShell
      brand={brand}
      navGroups={[{ label: 'Navigation', items: me?.is_admin ? [...navItems, ...adminItems] : navItems }]}
      sidebarTop={<ServerStatus health={health} syncStatus={syncStatus} isOnline={isOnline} />}
      sidebarFooter={user && <UserMenu name={user.name} email={user.email} picture={user.picture} onSignOut={logout} />}
      search={<SearchButton label="Search IPs, MACs, hostnames..." onClick={() => setSearchOpen(true)} />}
      headerActions={
        <>
          <OnlineStatus isOnline={isOnline} className="mx-1 md:hidden" />
          <SyncButton syncStatus={syncStatus} isSyncing={isSyncing} onSync={syncNow} />
          <ThemeToggle />
        </>
      }
      banner={authError && <ApiKeyBanner onSaved={refreshAll} />}
    >
      {children}
      <GlobalSearchCommand open={searchOpen} onOpenChange={setSearchOpen} />
    </AppShell>
  )
}
