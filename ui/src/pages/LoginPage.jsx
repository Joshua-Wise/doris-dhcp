import { useState } from 'react'
import AuthLayout from 'wise-ui/auth/AuthLayout'
import GoogleSignInButton from 'wise-ui/auth/GoogleSignInButton'
import { useAuth } from '../contexts/AuthContext'

export default function LoginPage() {
  const { login } = useAuth()
  const [failed, setFailed] = useState(false)

  return (
    <AuthLayout tagline="Sign in to manage your DHCP server">
      <GoogleSignInButton onSuccess={login} onError={() => setFailed(true)} />
      {failed && (
        <p role="alert" className="text-sm text-destructive">
          Google sign-in failed. Please try again.
        </p>
      )}
    </AuthLayout>
  )
}
