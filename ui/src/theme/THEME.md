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
