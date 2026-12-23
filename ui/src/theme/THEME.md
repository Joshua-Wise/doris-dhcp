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
app's own `themeStorageKey`.

**Icons.** Lucide only: 16px inline, 20px in navigation, default stroke width.

## App config

One object describes the app. Doris keeps it in `src/app.config.js` and passes
it to `ThemeProvider`; the shell, sign-in page and page title read it from
there (`useAppConfig()` in your own components).

| Setting | |
|---|---|
| `name` | App name in the sidebar, sign-in page and page title |
| `tagline` | Optional line under the name |
| `icon` | A Lucide component, shown on an accent tile, or an image URL (such as an imported SVG), shown as is |
| `accent` | A CSS color, or `{ light, dark, foreground }`. Without it the app is blue |
| `version` | Optional; shown at the bottom of the sign-in page |
| `orgName` | Optional; shown next to the version. Take it from a build variable (Doris uses `VITE_ORG_NAME`), never hard-code it |
| `defaultTheme` | `light`, `dark` or `system` (default) |
| `themeStorageKey` | localStorage key for the user's theme choice; unique per app |

The favicon is the exception: it stays in `index.html`.

**Accent.** It drives `--primary`, `--sidebar-primary`, `--ring`,
`--sidebar-ring`, `--chart-1` and the sign-in glow. Links use it as a text
color, so it has to be readable on both backgrounds: give a deeper `light` and
a brighter `dark` shade. Avoid red, amber and green, which look like status
colors. If the accent is close to another `--chart-*` color, change that one.

Text on the accent is picked automatically: near-white, or near-black when the
accent's OKLCH lightness is above 0.65. That gives at least 3:1 contrast, not
always the 4.5:1 small text should have. Set `foreground` to choose it
yourself; it applies in both themes. The automatic pick needs Chrome 119,
Safari 18, Firefox 128 or newer.

Apps without React set `--brand`, `--brand-dark` and optionally
`--brand-foreground` on `:root`, after `theme.css`.

## Sign-in page

`AuthLayout.jsx` (with `auth-layout.css`) is the full-page sign-in screen: dot
grid, accent glow, card, footer. Children are the sign-in controls: Google
button, API key form, errors. Two optional props replace what the app config
gives: `tagline`, and `footer` (text or a node).

`GoogleSignInButton.jsx` (`onSuccess`, `onError`) is Google's button sized to
its container and matched to light or dark. Use it instead of `GoogleLogin`,
which shows a white box on dark pages. It needs `@react-oauth/google` (MIT)
and a `GoogleOAuthProvider`.

```jsx
<AuthLayout tagline="Sign in to continue">
  <GoogleSignInButton onSuccess={login} onError={showError} />
</AuthLayout>
```

## Adopting it

*React (Vite, Tailwind 4):* copy `src/theme`, `src/layout`,
`src/components/ui`, `src/hooks` and `components.json`; add the `@` alias
(`vite.config.js`, `jsconfig.json`); import `tailwindcss`, `tw-animate-css`,
then `theme.css`. Write an app config, wrap the app in
`<ThemeProvider config={appConfig}>` and give `AppShell` your navigation and
slots. `src/layout` must not import app code.

*Jinja or other server-rendered apps:* build Tailwind 4 with `theme.css` and
Basecoat (shadcn styles for plain HTML), which reads the same variables. Set
the `dark` class in a small inline script in `<head>` to avoid a flash.
This path hasn't been tried yet.

## Licenses

Added packages are MIT except `class-variance-authority` (Apache-2.0),
`lucide-react` (ISC) and `tslib` (0BSD). All can be used in an MIT project.
