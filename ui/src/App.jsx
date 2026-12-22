import { Outlet } from 'react-router-dom'
import DorisShell from './shell/DorisShell'

export default function App() {
  return (
    <DorisShell>
      <Outlet />
    </DorisShell>
  )
}
