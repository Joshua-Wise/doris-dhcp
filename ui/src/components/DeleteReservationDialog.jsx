import ConfirmDialog from 'wise-ui/layout/ConfirmDialog'

// Open while `reservation` is set. `mutation` takes { scopeId, ipAddress }.
export default function DeleteReservationDialog({ reservation, mutation, onClose }) {
  function handleOpenChange(open) {
    if (open) return
    mutation.reset()
    onClose()
  }

  return (
    <ConfirmDialog
      open={reservation !== null}
      onOpenChange={handleOpenChange}
      title="Delete reservation?"
      description={reservation && `${reservation.IPAddress}${reservation.Name ? ` (${reservation.Name})` : ''} will no longer be held for this device.`}
      confirmLabel={mutation.isPending ? 'Deleting...' : 'Delete'}
      pending={mutation.isPending}
      error={mutation.error?.message}
      onConfirm={() => mutation.mutate({ scopeId: reservation.ScopeId, ipAddress: reservation.IPAddress })}
    />
  )
}
