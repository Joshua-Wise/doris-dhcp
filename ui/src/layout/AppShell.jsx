import { SidebarInset, SidebarProvider } from '@/components/ui/sidebar'
import { Toaster } from '@/components/ui/sonner'
import AppSidebar from './AppSidebar'
import Header from './Header'
import { useTheme } from './ThemeProvider'

// shadcn's SidebarProvider writes this cookie but leaves reading it to us
const startsOpen = () => !document.cookie.includes('sidebar_state=false')

// The whole admin frame. Everything app-specific comes in as props:
//   brand          { name, tagline, icon, to }
//   navGroups      [{ label, items: [{ to, label, icon, end }] }]
//   sidebarTop     slot between the brand and the navigation
//   sidebarFooter  slot at the bottom of the sidebar (usually UserMenu)
//   search         slot at the left of the header (usually SearchButton)
//   headerActions  slot at the right of the header
//   banner         slot between the header and the page
export default function AppShell({
  brand,
  navGroups,
  sidebarTop,
  sidebarFooter,
  search,
  headerActions,
  banner,
  children,
}) {
  const { resolvedTheme } = useTheme()
  return (
    <SidebarProvider defaultOpen={startsOpen()}>
      <AppSidebar brand={brand} navGroups={navGroups} top={sidebarTop} footer={sidebarFooter} />
      <SidebarInset className="min-w-0">
        <Header title={brand.name} search={search} actions={headerActions} />
        {banner}
        <div className="flex-1">{children}</div>
      </SidebarInset>
      <Toaster theme={resolvedTheme} position="bottom-right" />
    </SidebarProvider>
  )
}
