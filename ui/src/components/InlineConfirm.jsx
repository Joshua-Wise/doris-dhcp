import { Button } from 'wise-ui/components/ui/button'

// Second click for a row action: Confirm / Cancel in place of the button
export default function InlineConfirm({ label = 'Confirm', pending, destructive = false, onConfirm, onCancel }) {
  return (
    <div className="flex items-center justify-end gap-1">
      <Button size="xs" variant={destructive ? 'destructive' : 'default'} onClick={onConfirm} disabled={pending}>
        {pending ? '...' : label}
      </Button>
      <Button size="xs" variant="ghost" onClick={onCancel}>Cancel</Button>
    </div>
  )
}
