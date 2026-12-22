import { useState } from 'react'
import { WifiIcon } from 'lucide-react'
import AuthLayout from '@/theme/AuthLayout'
import GoogleSignInButton from '@/theme/GoogleSignInButton'
import { useAuth } from '../contexts/AuthContext'

const footer = [`v${__APP_VERSION__}`, import.meta.env.VITE_ORG_NAME].filter(Boolean).join(' · ')

export default function LoginPage() {
  const { login } = useAuth()
  const [failed, setFailed] = useState(false)

  return (
    <AuthLayout appName="Doris" icon={WifiIcon} tagline="Sign in to manage your DHCP server" footer={footer}>
      <GoogleSignInButton onSuccess={login} onError={() => setFailed(true)} />
      {failed && (
        <p role="alert" className="text-sm text-destructive">
          Google sign-in failed. Please try again.
        </p>
      )}
    </AuthLayout>
  )
}
