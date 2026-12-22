import { useEffect } from 'react'
import { Loader2Icon, SearchIcon } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Command, CommandInput, CommandList } from '@/components/ui/command'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'

const shortcut = /Mac|iPhone|iPad/.test(navigator.userAgent) ? '⌘K' : 'Ctrl K'

// Header button that opens the menu: a search field look-alike on wide
// screens, an icon on phones.
export function SearchButton({ label = 'Search...', onClick }) {
  return (
    <Button
      variant="outline"
      onClick={onClick}
      aria-label={label}
      className="size-8 px-0 font-normal text-muted-foreground md:w-72 md:justify-start md:px-3"
    >
      <SearchIcon />
      <span className="hidden flex-1 truncate text-left md:inline">{label}</span>
      <kbd className="hidden rounded border bg-muted px-1.5 font-mono text-[10px] md:inline">{shortcut}</kbd>
    </Button>
  )
}

// Cmd/Ctrl+K dialog. The app owns the query and renders its own
// CommandGroup/CommandItem results as children; cmdk's built-in filter is
// off because results come from the app already filtered.
export default function CommandMenu({
  open,
  onOpenChange,
  title,
  placeholder,
  query,
  onQueryChange,
  loading = false,
  children,
}) {
  useEffect(() => {
    function handleKey(e) {
      if (e.key.toLowerCase() === 'k' && (e.metaKey || e.ctrlKey)) {
        e.preventDefault()
        onOpenChange(!open)
      }
    }
    document.addEventListener('keydown', handleKey)
    return () => document.removeEventListener('keydown', handleKey)
  }, [open, onOpenChange])

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        showCloseButton={false}
        className="top-[15vh] translate-y-0 gap-0 overflow-hidden p-0 sm:max-w-xl"
      >
        <DialogTitle className="sr-only">{title}</DialogTitle>
        <DialogDescription className="sr-only">{placeholder}</DialogDescription>
        <Command shouldFilter={false} className="**:data-[slot=command-input-wrapper]:h-12">
          <div className="relative">
            <CommandInput value={query} onValueChange={onQueryChange} placeholder={placeholder} className="pr-8" />
            {loading && (
              <Loader2Icon className="absolute top-1/2 right-3 size-4 -translate-y-1/2 animate-spin text-muted-foreground" />
            )}
          </div>
          <CommandList className="max-h-[50vh]">{children}</CommandList>
        </Command>
      </DialogContent>
    </Dialog>
  )
}
