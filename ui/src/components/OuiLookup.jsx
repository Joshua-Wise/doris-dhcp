import { useState } from 'react'
import { Loader2Icon } from 'lucide-react'
import { lookupOui } from '../api/client'

export default function OuiLookup({ mac }) {
  const [vendor, setVendor] = useState(null)
  const [loading, setLoading] = useState(false)
  const [open, setOpen] = useState(false)

  if (!mac || mac === '—') return null

  async function handleClick(e) {
    e.stopPropagation()
    if (vendor !== null) {
      setOpen(!open)
      return
    }
    setLoading(true)
    try {
      const result = await lookupOui(mac)
      setVendor(result.vendor || 'Unknown vendor')
    } catch {
      setVendor('Lookup failed')
    } finally {
      setLoading(false)
      setOpen(true)
    }
  }

  return (
    <span className="relative inline-flex items-center">
      <button
        onClick={handleClick}
        className="ml-1.5 size-4 rounded-full bg-muted text-muted-foreground hover:bg-primary/15 hover:text-primary inline-flex items-center justify-center transition-colors shrink-0"
        title="Look up manufacturer"
      >
        {loading ? (
          <Loader2Icon className="size-2.5 animate-spin" />
        ) : (
          <span className="text-[9px] font-bold leading-none">?</span>
        )}
      </button>
      {open && vendor !== null && (
        <span className="absolute left-6 top-1/2 -translate-y-1/2 z-10 bg-foreground text-background text-xs rounded-lg px-2.5 py-1.5 whitespace-nowrap shadow-lg">
          {vendor}
          <span className="absolute -left-1 top-1/2 -translate-y-1/2 w-2 h-2 bg-foreground rotate-45" />
        </span>
      )}
    </span>
  )
}
