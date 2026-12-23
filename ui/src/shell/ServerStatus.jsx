import { cn } from 'cn'
import { SidebarGroup, SidebarGroupLabel } from 'wise-ui/components/ui/sidebar'
import { Tooltip, TooltipContent, TooltipTrigger } from 'wise-ui/components/ui/tooltip'
import { formatSyncAge } from './formatSyncAge'

export function OnlineStatus({ isOnline, className }) {
  return (
    <span className={cn('flex items-center gap-1.5 text-xs', isOnline ? 'text-success' : 'text-destructive', className)}>
      <span className="size-1.5 rounded-full bg-current" />
      {isOnline ? 'Online' : 'Offline'}
    </span>
  )
}

export default function ServerStatus({ health, syncStatus, isOnline }) {
  const name = health?.server_name || (health?.version ? `v${health.version}` : '...')
  const isLive = syncStatus?.tailer_state === 'running'

  return (
    <SidebarGroup>
      <SidebarGroupLabel>Active Server</SidebarGroupLabel>

      <div className="rounded-lg border bg-sidebar-accent/50 px-3 py-2.5 group-data-[collapsible=icon]:hidden">
        <p className="truncate text-sm font-medium">{name}</p>
        <div className="mt-1 flex items-center justify-between">
          <OnlineStatus isOnline={isOnline} />
          {isLive && (
            <span
              className="flex items-center gap-1.5 text-xs text-info"
              title={`Lease changes stream in live from the DHCP audit log${syncStatus.last_event ? ` — last event ${formatSyncAge(syncStatus.last_event)}` : ''}`}
            >
              <span className="size-1.5 animate-pulse rounded-full bg-current" />
              Live
            </span>
          )}
        </div>
      </div>

      {/* Collapsed sidebar: one dot, details in its tooltip */}
      <Tooltip>
        <TooltipTrigger
          aria-label="Server status"
          className="hidden size-8 items-center justify-center rounded-md hover:bg-sidebar-accent group-data-[collapsible=icon]:flex"
        >
          <span className={cn('size-2.5 rounded-full', isOnline ? 'bg-success' : 'bg-destructive')} />
        </TooltipTrigger>
        <TooltipContent side="right">
          {[name, isOnline ? 'Online' : 'Offline', isLive && 'Live'].filter(Boolean).join(' · ')}
        </TooltipContent>
      </Tooltip>
    </SidebarGroup>
  )
}
