# Shared admin theme

`theme.css` is the only place colors, radius and fonts are defined. It has no
app-specific names, so other dashboards can copy it as is.

**Contract.** shadcn/ui's standard variables, plus `--success`, `--warning` and
`--info` (each with `-foreground`). Style with the matching classes:
`bg-card`, `text-muted-foreground`, `border-border`, `text-success`,
`bg-warning/10`. Never use raw palette classes (`slate-500`, `blue-600`) or hex.
Pick a status color by meaning, and use `StatusBadge` for status pills.

**Light and dark.** `:root` is light; a `dark` class on `<html>` switches to
dark. `ThemeProvider` sets it from a light/dark/system choice saved under the
app's own `storageKey`.

**Icons.** Lucide only: 16px inline, 20px in navigation, default stroke width.

## Sign-in page

`AuthLayout.jsx` (with `auth-layout.css`) is the full-page sign-in screen: dot
grid, accent glow, card, footer. It needs only `theme.css`.

| Prop | |
|---|---|
| `appName` | Heading |
| `icon` | Lucide component for the tile |
| `tagline` | Optional line under the heading |
| `accent` | Any CSS color; default `var(--primary)`. The icon on it is near-white, so avoid pale colors |
| `footer` | Optional text or node at the bottom of the page |
| children | Sign-in controls: Google button, API key form, errors |

`GoogleSignInButton.jsx` (`onSuccess`, `onError`) is Google's button sized to
its container and matched to light or dark. Use it instead of `GoogleLogin`,
which shows a white box on dark pages. It needs `@react-oauth/google` (MIT),
a `GoogleOAuthProvider`, and our `ThemeProvider`.

```jsx
<AuthLayout appName="My App" icon={ServerIcon} tagline="Sign in to continue"
  accent="oklch(0.55 0.2 300)" footer={footer}>
  <GoogleSignInButton onSuccess={login} onError={showError} />
</AuthLayout>
```

Never hard-code an organization name. Doris builds its footer from the version
in `package.json` (`__APP_VERSION__`, defined in `vite.config.js`) and the
optional `VITE_ORG_NAME` build variable; see `pages/LoginPage.jsx`.

## Adopting it

*React (Vite, Tailwind 4):* copy `src/theme`, `src/layout`,
`src/components/ui`, `src/hooks` and `components.json`; add the `@` alias
(`vite.config.js`, `jsconfig.json`); import `tailwindcss`, `tw-animate-css`,
then `theme.css`. Wrap the app in `ThemeProvider` and give `AppShell` your
brand, navigation and slots. `src/layout` must not import app code.

*Jinja or other server-rendered apps:* build Tailwind 4 with `theme.css` and
Basecoat (shadcn styles for plain HTML), which reads the same variables. Set
the `dark` class in a small inline script in `<head>` to avoid a flash.
This path hasn't been tried yet.

## Licenses

Added packages are MIT except `class-variance-authority` (Apache-2.0),
`lucide-react` (ISC) and `tslib` (0BSD). All can be used in an MIT project.
