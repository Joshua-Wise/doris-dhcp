# Changelog

## Unreleased

- Only admins can activate or deactivate a scope. The agent refuses anyone
  else, and the UI hides the button from them. Before, anyone on the Users list
  could do it. Leases and reservations are unchanged: every user can still
  manage them.

## 0.9.1

- Fixed: Google sign-in failed on and off when the agent server's clock ran
  slightly slow. Up to 10 seconds of difference is now allowed.
- When Google sign-in fails because the ID token is rejected, the agent log
  says why.

## 0.9.0

- Google sign-in now runs on the agent as a normal redirect, replacing Google's
  in-page button. **Upgrade the agent before the UI**, and set
  `DORIS_GOOGLE_CLIENT_SECRET` and `DORIS_PORTAL_URL` on it. The Google client
  needs `<DORIS_PORTAL_URL>/auth/google/callback` as a redirect URI. Who may
  sign in, and how long a sign-in lasts, are unchanged.
- New optional `DORIS_ALLOWED_DOMAIN` limits sign-in to one Google Workspace
  domain.
- The UI no longer uses `VITE_GOOGLE_CLIENT_ID`.

## 0.8.0 (2026-12-22)

- First public version of Doris (DHCP Options, Reservations, IPs & Scopes): a
  web UI for Windows DHCP, with a Python agent for the DHCP server.
