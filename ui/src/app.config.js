import { WifiIcon } from 'lucide-react'

// Everything the shared theme needs to know about this app. THEME.md
// describes each setting.
export default {
  name: 'Doris',
  tagline: 'Network Manager',
  icon: WifiIcon,
  accent: {
    light: 'oklch(0.546 0.245 262.881)',
    dark: 'oklch(0.623 0.214 259.815)',
  },
  version: __APP_VERSION__,
  orgName: import.meta.env.VITE_ORG_NAME,
  defaultTheme: 'system',
  themeStorageKey: 'doris-theme',
}
