import { useState } from 'react'
import { KeyRoundIcon } from 'lucide-react'
import { Button } from 'wise-ui/components/ui/button'
import { Input } from 'wise-ui/components/ui/input'
import { getApiKey, setApiKey } from '../api/client'

export default function ApiKeyBanner({ onSaved }) {
  const [key, setKey] = useState(getApiKey())

  function handleSubmit(e) {
    e.preventDefault()
    if (!key.trim()) return
    setApiKey(key.trim())
    onSaved()
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-wrap items-center gap-3 border-b border-warning/30 bg-warning/10 px-4 py-3">
      <KeyRoundIcon className="size-5 shrink-0 text-warning" />
      <span className="text-sm font-medium">The agent rejected this session&apos;s credentials. Enter an API key, or sign in with an authorized Google account.</span>
      <Input
        type="password"
        value={key}
        onChange={(e) => setKey(e.target.value)}
        placeholder="Enter API key..."
        aria-label="API key"
        className="h-8 max-w-xs min-w-40 flex-1 bg-background"
      />
      <Button type="submit" size="sm" disabled={!key.trim()}>Save</Button>
    </form>
  )
}
