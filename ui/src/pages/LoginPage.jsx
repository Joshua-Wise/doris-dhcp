import { GoogleLogin } from '@react-oauth/google'
import { WifiIcon } from 'lucide-react'
import { Card } from '@/components/ui/card'
import { useAuth } from '../contexts/AuthContext'

export default function LoginPage() {
  const { login } = useAuth()

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm items-center gap-0 p-8 text-center">
        <div className="mb-4 flex size-14 items-center justify-center rounded-xl bg-primary text-primary-foreground">
          <WifiIcon className="size-8" />
        </div>
        <h1 className="mb-1 text-xl font-bold">Doris</h1>
        <p className="mb-6 text-sm text-muted-foreground">Sign in to manage your DHCP server</p>
        <GoogleLogin
          onSuccess={login}
          onError={() => console.error('Google login failed')}
          theme="outline"
          size="large"
          width="300"
        />
      </Card>
    </main>
  )
}
