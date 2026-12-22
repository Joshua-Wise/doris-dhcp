import { Link, matchPath, useLocation } from 'react-router-dom'
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  useSidebar,
} from '@/components/ui/sidebar'

function Brand({ name, tagline, icon: Icon, to = '/' }) {
  const { setOpenMobile } = useSidebar()
  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <SidebarMenuButton asChild size="lg" tooltip={name}>
          <Link to={to} onClick={() => setOpenMobile(false)}>
            <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-sidebar-primary text-sidebar-primary-foreground">
              <Icon className="size-5" />
            </span>
            <span className="grid flex-1 text-left leading-tight">
              <span className="truncate font-semibold">{name}</span>
              {tagline && <span className="truncate text-xs text-muted-foreground">{tagline}</span>}
            </span>
          </Link>
        </SidebarMenuButton>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}

function NavItem({ to, label, icon: Icon, end = false }) {
  const { pathname } = useLocation()
  const { setOpenMobile } = useSidebar()
  const isActive = matchPath({ path: to, end }, pathname) !== null
  return (
    <SidebarMenuItem>
      <SidebarMenuButton
        asChild
        isActive={isActive}
        tooltip={label}
        className="h-9 gap-3 group-data-[collapsible=icon]:p-1.5! data-[active=true]:bg-sidebar-primary data-[active=true]:text-sidebar-primary-foreground [&>svg]:size-5"
      >
        <Link to={to} aria-current={isActive ? 'page' : undefined} onClick={() => setOpenMobile(false)}>
          <Icon />
          <span>{label}</span>
        </Link>
      </SidebarMenuButton>
    </SidebarMenuItem>
  )
}

export default function AppSidebar({ brand, navGroups, top, footer }) {
  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <Brand {...brand} />
      </SidebarHeader>
      <SidebarContent>
        {top}
        {navGroups.map(({ label, items }) => (
          <SidebarGroup key={label}>
            <SidebarGroupLabel>{label}</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>
                {items.map((item) => <NavItem key={item.to} {...item} />)}
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        ))}
      </SidebarContent>
      {footer && <SidebarFooter>{footer}</SidebarFooter>}
      <SidebarRail />
    </Sidebar>
  )
}
