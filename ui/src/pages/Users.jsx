import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Trash2Icon } from 'lucide-react'
import { Badge } from 'wise-ui/components/ui/badge'
import { Button } from 'wise-ui/components/ui/button'
import { Card } from 'wise-ui/components/ui/card'
import { Input } from 'wise-ui/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from 'wise-ui/components/ui/table'
import PageHeader, { Page } from 'wise-ui/layout/PageHeader'
import SectionCard from 'wise-ui/layout/SectionCard'
import { getUsers, addUser, deleteUser, getMe } from '../api/client'
import InlineConfirm from '../components/InlineConfirm'

function formatAdded(iso) {
  if (!iso) return ''
  try {
    return new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
  } catch {
    return iso
  }
}

export default function Users() {
  const queryClient = useQueryClient()
  const [email, setEmail] = useState('')
  const [isAdmin, setIsAdmin] = useState(false)
  const [error, setError] = useState('')
  const [deletingEmail, setDeletingEmail] = useState(null)

  const { data: me } = useQuery({ queryKey: ['me'], queryFn: getMe })

  const { data: users, isLoading } = useQuery({
    queryKey: ['users'],
    queryFn: getUsers,
  })

  const addMutation = useMutation({
    mutationFn: addUser,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['users'] })
      setEmail('')
      setIsAdmin(false)
      setError('')
    },
    onError: (err) => setError(err.message),
  })

  const deleteMutation = useMutation({
    mutationFn: deleteUser,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['users'] })
      setDeletingEmail(null)
    },
    onError: (err) => {
      setError(err.message)
      setDeletingEmail(null)
    },
  })

  function handleAdd(e) {
    e.preventDefault()
    if (email.trim()) addMutation.mutate({ email: email.trim(), is_admin: isAdmin })
  }

  return (
    <Page className="max-w-[900px]">
      <PageHeader title="Users" description="Who can sign in to Doris with Google" />

      <Card className="mb-6 gap-0 p-5">
        <form onSubmit={handleAdd} className="flex flex-wrap items-center gap-3">
          <Input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="user@gmail.com"
            aria-label="Email"
            className="min-w-52 flex-1"
          />
          <label className="flex items-center gap-2 text-sm select-none">
            <input
              type="checkbox"
              checked={isAdmin}
              onChange={(e) => setIsAdmin(e.target.checked)}
              className="size-4 accent-primary"
            />
            Admin
          </label>
          <Button type="submit" disabled={addMutation.isPending || !email.trim()}>
            {addMutation.isPending ? 'Adding...' : 'Add User'}
          </Button>
        </form>
        {error && <p role="alert" className="mt-2 text-xs text-destructive">{error}</p>}
        <p className="mt-3 text-xs text-muted-foreground">
          Admins can manage this list; users can view and manage DHCP data. Re-adding an email updates its role.
        </p>
      </Card>

      <SectionCard>
        {isLoading ? (
          <p className="p-6 text-muted-foreground">Loading users...</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Email</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Added</TableHead>
                <TableHead className="w-24"><span className="sr-only">Actions</span></TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(users || []).map((u) => (
                <TableRow key={u.email}>
                  <TableCell>
                    {u.email}
                    {me?.email === u.email && <span className="ml-2 text-xs text-muted-foreground">(you)</span>}
                  </TableCell>
                  <TableCell>
                    <Badge variant={u.is_admin ? 'secondary' : 'outline'}>{u.is_admin ? 'Admin' : 'User'}</Badge>
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">
                    {u.source === 'env' ? (
                      <span title="Set via DORIS_ALLOWED_EMAILS on the agent">Agent config</span>
                    ) : (
                      formatAdded(u.added_at)
                    )}
                  </TableCell>
                  <TableCell className="text-right">
                    {u.source === 'env' || me?.email === u.email ? null : deletingEmail === u.email ? (
                      <InlineConfirm
                        destructive
                        pending={deleteMutation.isPending}
                        onConfirm={() => deleteMutation.mutate(u.email)}
                        onCancel={() => setDeletingEmail(null)}
                      />
                    ) : (
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        className="text-muted-foreground hover:text-destructive"
                        title="Remove user"
                        aria-label={`Remove ${u.email}`}
                        onClick={() => setDeletingEmail(u.email)}
                      >
                        <Trash2Icon />
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
              {users && users.length === 0 && (
                <TableRow>
                  <TableCell colSpan={4} className="py-8! text-center whitespace-normal text-muted-foreground">
                    No users yet — any verified Google account can sign in until one is added.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        )}
      </SectionCard>
    </Page>
  )
}
