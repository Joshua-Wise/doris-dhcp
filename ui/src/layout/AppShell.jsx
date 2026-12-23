import { SidebarInset, SidebarProvider } from '@/components/ui/sidebar'
import { Toaster } from '@/components/ui/sonner'
import AppSidebar from './AppSidebar'
import Header from './Header'
import { useAppConfig, useTheme } from './ThemeProvider'

// shadcn's SidebarProvider writes this cookie but leaves reading it to us
const startsOpen = () => !document.cookie.includes('sidebar_state=false')

// The whole admin frame. The brand comes from the app config, the rest of
// what's app-specific as props:
//   navGroups      [{ label, items: [{ to, label, icon, end }] }]
//   sidebarTop     slot between the brand and the navigation
//   sidebarFooter  slot at the bottom of the sidebar (usually UserMenu)
//   search         slot at the left of the header (usually SearchButton)
//   headerActions  slot at the right of the header
//   banner         slot between the header and the page
export default function AppShell({
  navGroups,
  sidebarTop,
  sidebarFooter,
  search,
  headerActions,
  banner,
  children,
}) {
  const { name } = useAppConfig()
  const { resolvedTheme } = useTheme()
  return (
    <SidebarProvider defaultOpen={startsOpen()}>
      <AppSidebar navGroups={navGroups} top={sidebarTop} footer={sidebarFooter} />
      <SidebarInset className="min-w-0">
        <Header title={name} search={search} actions={headerActions} />
        {banner}
        <div className="flex-1">{children}</div>
      </SidebarInset>
      <Toaster theme={resolvedTheme} position="bottom-right" />
    </SidebarProvider>
  )
}
