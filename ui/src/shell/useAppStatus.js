import { useEffect, useRef } from 'react'
import { useQuery, useQueryClient, useMutation } from '@tanstack/react-query'
import { toast } from 'sonner'
import { getHealth, getSyncStatus, triggerSync, getMe } from '../api/client'
import { useAuth, isTokenExpired } from '../contexts/AuthContext'

// Everything the shell needs to know about the agent: health, the current
// user, sync state, and the watcher that refreshes pages when data changes.
export function useAppStatus() {
  const queryClient = useQueryClient()
  const { token, logout } = useAuth()

  const { data: health } = useQuery({
    queryKey: ['health'],
    queryFn: getHealth,
    refetchInterval: 60000,
  })

  const { data: me } = useQuery({
    queryKey: ['me'],
    queryFn: getMe,
  })

  const { data: syncStatus, error: syncError } = useQuery({
    queryKey: ['syncStatus'],
    queryFn: getSyncStatus,
    // This poll is the freshness ceiling now that the agent applies
    // audit-log events incrementally between full syncs
    refetchInterval: 10000,
  })

  // /health is unauthenticated, so use the sync-status poll to detect
  // rejected credentials (missing API key, expired or unauthorized token)
  const authError = Boolean(syncError?.message?.startsWith('401'))

  // An expired Google or session token can't recover — sign out so the user
  // re-authenticates instead of staring at 401s
  useEffect(() => {
    if (authError && token && isTokenExpired(token)) logout()
  }, [authError, token, logout])

  // Refresh every query whenever the agent's cache changes.
  // data_version bumps on any write — full syncs, incremental audit-log
  // events, stats refreshes; agents predating it only move last_sync.
  // Only full syncs get the toast; incremental updates land silently.
  const versionRef = useRef(null)
  const lastSyncRef = useRef(null)
  useEffect(() => {
    if (!syncStatus) return
    const version = syncStatus.data_version ?? syncStatus.last_sync
    if (version == null) return
    if (versionRef.current !== null && version !== versionRef.current) {
      queryClient.invalidateQueries()
      if (lastSyncRef.current && syncStatus.last_sync !== lastSyncRef.current) {
        toast.success('Data refreshed', { duration: 3000 })
      }
    }
    versionRef.current = version
    lastSyncRef.current = syncStatus.last_sync
  }, [syncStatus, queryClient])

  const syncMutation = useMutation({
    mutationFn: triggerSync,
    onMutate: () => {
      toast.info('Full sync started', {
        description: 'It runs in the background and can take several minutes. You can keep working.',
      })
    },
    onError: (err) => {
      // The agent answers only when the sync is done, so a proxy may give
      // up waiting first. The sync is still running; polling tracks it.
      if (/^(504|524)/.test(err.message)) return
      toast.error('Sync failed', { description: err.message })
    },
    // refetch sync status; the last_sync watcher above invalidates the rest
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['syncStatus'] }),
  })

  return {
    health,
    me,
    syncStatus,
    authError,
    isOnline: health?.dhcp_server === 'reachable',
    isSyncing: Boolean(syncMutation.isPending || syncStatus?.syncing),
    syncNow: () => syncMutation.mutate(),
    refreshAll: () => queryClient.invalidateQueries(),
  }
}
