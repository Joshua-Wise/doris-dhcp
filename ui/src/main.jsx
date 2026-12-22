import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { GoogleOAuthProvider } from '@react-oauth/google'
import './index.css'
import { AuthProvider, useAuth } from './contexts/AuthContext'
import { ThemeProvider } from './layout/ThemeProvider'
import { THEME_STORAGE_KEY } from './shell/theme'
import App from './App.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Scopes from './pages/Scopes.jsx'
import ScopeDetail from './pages/ScopeDetail.jsx'
import Leases from './pages/Leases.jsx'
import Reservations from './pages/Reservations.jsx'
import Users from './pages/Users.jsx'
import Device from './pages/Device.jsx'
import IpDetail from './pages/IpDetail.jsx'
import LoginPage from './pages/LoginPage.jsx'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
    },
  },
})

function ProtectedRoute({ children }) {
  const { token } = useAuth()
  if (!token) return <Navigate to="/login" replace />
  return children
}

function PublicRoute({ children }) {
  const { token } = useAuth()
  if (token) return <Navigate to="/" replace />
  return children
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <ThemeProvider storageKey={THEME_STORAGE_KEY}>
      <GoogleOAuthProvider clientId={import.meta.env.VITE_GOOGLE_CLIENT_ID}>
        <QueryClientProvider client={queryClient}>
          <BrowserRouter>
            <AuthProvider>
              <Routes>
                <Route path="/login" element={<PublicRoute><LoginPage /></PublicRoute>} />
                <Route element={<ProtectedRoute><App /></ProtectedRoute>}>
                  <Route index element={<Dashboard />} />
                  <Route path="scopes" element={<Scopes />} />
                  <Route path="scopes/:scopeId" element={<ScopeDetail />} />
                  <Route path="leases" element={<Leases />} />
                  <Route path="reservations" element={<Reservations />} />
                  <Route path="users" element={<Users />} />
                  <Route path="devices/:mac" element={<Device />} />
                  <Route path="ips/:ip" element={<IpDetail />} />
                </Route>
              </Routes>
            </AuthProvider>
          </BrowserRouter>
        </QueryClientProvider>
      </GoogleOAuthProvider>
    </ThemeProvider>
  </StrictMode>,
)
