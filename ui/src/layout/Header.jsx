import { SidebarTrigger } from '@/components/ui/sidebar'
import { Separator } from '@/components/ui/separator'

export default function Header({ title, search, actions }) {
  return (
    <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-2 border-b bg-background/95 px-3 backdrop-blur md:px-4">
      <SidebarTrigger />
      <Separator orientation="vertical" className="mr-1 h-4!" />
      {/* The brand lives in the sidebar, which is hidden on phones */}
      <span className="font-semibold md:hidden">{title}</span>
      <div className="ml-auto md:ml-0">{search}</div>
      <div className="flex items-center gap-1 md:ml-auto">{actions}</div>
    </header>
  )
}
