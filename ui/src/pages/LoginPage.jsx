import { useEffect } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import AuthLayout from 'wise-ui/auth/AuthLayout'
import GoogleSignInLink from 'wise-ui/auth/GoogleSignInLink'
import { useAuth } from '../contexts/AuthContext'

// The agent sends people back here with ?error=<code> (agent/routers/auth.py)
const ERRORS = {
  denied: 'Google sign-in was cancelled.',
  not_allowed: "This Google account doesn't have access. Ask an admin to add it, or use another account.",
  state: 'That sign-in expired or was started in another tab. Please try again.',
  not_configured: "Google sign-in isn't set up on the server yet.",
  failed: 'Google sign-in failed. Please try again.',
}

export default function LoginPage() {
  const { completeSignIn } = useAuth()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const completing = params.get('signin') === 'complete'
  const error = params.get('error')

  useEffect(() => {
    if (!completing) return
    completeSignIn().catch(() => navigate('/login?error=failed', { replace: true }))
  }, [completing, completeSignIn, navigate])

  return (
    <AuthLayout>
      {completing ? (
        <p role="status" className="text-sm text-muted-foreground">Signing in…</p>
      ) : (
        <GoogleSignInLink href="/auth/google" />
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {Object.hasOwn(ERRORS, error) ? ERRORS[error] : ERRORS.failed}
        </p>
      )}
    </AuthLayout>
  )
}
