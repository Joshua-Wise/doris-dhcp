import { WifiIcon } from 'lucide-react'
import { defineAppConfig } from 'wise-ui/config'

// Everything wise-ui needs to know about this app. Its README describes each
// setting.
export default defineAppConfig({
  name: 'Doris',
  tagline: 'DHCP Management',
  icon: WifiIcon,
  accent: {
    light: 'oklch(0.546 0.245 262.881)',
    dark: 'oklch(0.623 0.214 259.815)',
  },
  version: __APP_VERSION__,
  orgName: import.meta.env.VITE_ORG_NAME,
  defaultTheme: 'system',
  themeStorageKey: 'doris-theme',
})
