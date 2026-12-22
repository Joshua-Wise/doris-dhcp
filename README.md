# Doris

**Doris: a web UI for Windows DHCP**

Doris stands for DHCP Options, Reservations, IPs & Scopes. It is a web-based dashboard for monitoring and managing Windows DHCP Server data. It consists of a Python agent that runs on the DHCP server and a React UI that can run anywhere.

## Architecture

```
┌──────────────┐     HTTP/REST     ┌──────────────┐    PowerShell    ┌──────────────┐
│   React UI   │ ──────────────▶   │  Python Agent │ ─────────────▶  │  Windows DHCP │
│  (Vite/SPA)  │   /api proxy      │  (FastAPI)    │   cmdlets       │    Server     │
└──────────────┘                   └──────┬───────┘                  └──────────────┘
                                          │
                                     SQLite cache
                                   (doris_cache.db)
```

- **Agent** — FastAPI app that caches DHCP data in SQLite and serves it via REST. Syncs with the DHCP server every 30 minutes (configurable). Health checks and write operations (create/delete reservations) go direct to PowerShell.
- **UI** — React SPA with Tailwind CSS. Dark sidebar navigation with Dashboard, Scopes, Leases, and Reservations pages. Vite dev server proxies `/api` to the agent.

## Features

- **Dashboard** — Summary stat cards, IP utilization donut chart, per-scope bar chart, scope health list, critical alert banner, utilization history chart (SVG line chart), scope search filter
- **Scopes** — Card grid with search and Active/Inactive filters, CSV export. Click a scope for detail view with IP usage donut, configuration info, DHCP options table, leases and reservations tables, and an Activate/Deactivate toggle
- **Leases** — All leases across all scopes with status pills (Active/Reserved/Expired/Expiring Soon), search, scope filter, expiry warnings (< 1h red, < 1d amber), CSV export, "Reserve" button to convert a lease to a reservation, "Release" button to delete a lease
- **Reservations** — Dedicated page with search and scope filter. Create new reservations via modal form, delete existing ones with confirmation. "Reserve" buttons on lease tables for one-click conversion
- **Global Search** — Full-screen overlay search across scopes, leases, and reservations with grouped results
- **Dark Mode** — Toggle in sidebar footer, persisted to localStorage, implemented via CSS custom property remapping
- **MAC Vendor Lookup** — OUI lookup button on MAC addresses using `mac-vendor-lookup` library
- **DHCP Options** — View scope-level DHCP option values (DNS, gateway, etc.) on scope detail page
- **Mobile Responsive** — Off-canvas sidebar with hamburger menu on small screens
- **Authentication** — Google Sign-In gates the UI, and the agent verifies credentials server-side: set `DORIS_API_KEY` (UI sends `X-API-Key`, prompts on 401) and/or `DORIS_GOOGLE_CLIENT_ID` (agent validates the Google ID token's signature, audience, and expiry, optionally restricted to `DORIS_ALLOWED_EMAILS`). With either set, every endpoint except `/health` requires valid credentials
- **User Management** — Admin-only Users page for granting portal access (stored in the agent's SQLite, so no env edits or restarts): add/remove users, grant admin. Emails in `DORIS_ALLOWED_EMAILS` are permanent bootstrap admins
- **Sync** — Manual and background syncs auto-refresh all open pages and show a toast; Sync Now button with last-sync age in the sidebar footer

## Agent

### Setup

Two ways to run the agent on the DHCP server — both stay supported:

#### Option A — Run with Python

```bash
pip install -r agent/requirements.txt
python run.py          # from the repo root
```

Runs on `0.0.0.0:8080` by default. Reads `.env` from the directory you launch from.

#### Option B — Install as a Windows service (recommended)

No Python required on the server. Requires Windows Server 2016 or later.

1. Download `doris-agent-win64-<version>.zip` from [Releases](https://github.com/Joshua-Wise/doris-dhcp/releases) and extract it
2. Open an elevated PowerShell in the extracted folder and run `.\install.ps1`

The installer registers the **Doris Agent** service (auto-start, waits for the
DHCP Server role, restarts on failure), opens a firewall rule for the agent port,
and sets up a system-tray helper that starts at logon — green/red health icon with
Sync Now, Open Portal, Edit Config (opens the `.env` in Notepad; restart the
service after saving), and Start/Stop/Restart service actions.

Layout: binaries in `C:\Program Files\Doris`; config, database, and logs in
`C:\ProgramData\Doris`. On first install a random `DORIS_API_KEY` is
generated into `C:\ProgramData\Doris\.env` and printed (likewise
`DORIS_READONLY_API_KEY`, which upgrades also add if it is missing) — edit that file to
change any setting, then restart the service from the tray.

- **Upgrade**: extract the new zip and run `install.ps1` again — config and database are preserved
- **Uninstall**: `.\uninstall.ps1` (add `-PurgeData` to also delete config + database)
- Useful flags: `-Port 9090` (first-install port), `-NoTray`, `-NoFirewall`

The package is built by the `release-agent` GitHub Actions workflow on every
`v*` tag (or manually via *Run workflow*), which also smoke-tests the frozen exe.

### DHCP failover partners

For a pair of Windows DHCP servers in a failover relationship, install the
agent on both. The UI talks to one at a time.

1. **Install the agent on the partner** the usual way, then copy
   `DORIS_SESSION_SECRET`, `DORIS_GOOGLE_CLIENT_ID` and
   `DORIS_ALLOWED_EMAILS` from the primary's `.env` so a sign-in works on
   either server. Set its own `DORIS_SERVER_NAME`.
2. **Let each server's computer account manage DHCP on the other.** The agent
   runs as LocalSystem, so it reaches the partner as `DOMAIN\<SERVER>$`. Add
   each server's computer account to the other server's local
   **DHCP Administrators** group, then restart the agent.
3. **Point the UI's backup at the partner** with `DORIS_AGENT_BACKUP_URL`.
   nginx sends requests there only while the primary can't be reached
   (3-second connect timeout, retried after 30 seconds), and never resends a
   request the primary already received.

Failover keeps leases in sync by itself, but not configuration. After the
agent creates or deletes a reservation, or changes a scope's state, it runs
`Invoke-DhcpServerv4FailoverReplication` for that scope if it's in a failover
relationship. If that step fails, the change is still saved on the server that
made it, and the API returns a 502 that says so; run *Replicate Scope* in the
DHCP console to catch the partner up.

Users added on the Users page are stored per agent and are not shared between
partners. `DORIS_ALLOWED_EMAILS` admins work on both.

### Configuration

Environment variables (or `.env` file), prefixed with `DORIS_`. With Python the
`.env` is read from the launch directory; as a Windows service it lives in
`C:\ProgramData\Doris` (override with `DORIS_CONFIG_DIR`). Relative paths
like the SQLite file resolve against that same directory.

| Variable | Default | Description |
|----------|---------|-------------|
| `DORIS_HOST` | `0.0.0.0` | Bind address |
| `DORIS_PORT` | `8080` | Bind port |
| `DORIS_SERVER_NAME` | *(auto-detected IP)* | Display name in UI sidebar |
| `DORIS_API_KEY` | *(empty)* | If set, accepts requests with a matching `X-API-Key` header |
| `DORIS_READONLY_API_KEY` | *(empty)* | If set, a second `X-API-Key` limited to `GET`/`HEAD`/`OPTIONS` and denied `/users`; anything else gets 403. For read-only integrations |
| `DORIS_GOOGLE_CLIENT_ID` | *(empty)* | If set, accepts requests bearing a valid Google ID token issued for this client ID (same value as the UI's `VITE_GOOGLE_CLIENT_ID`) |
| `DORIS_SESSION_HOURS` | `12` | How long a UI sign-in lasts. After Google sign-in the UI trades its 1-hour Google token for an agent session token; the user is still re-checked against the Users list on every request |
| `DORIS_SESSION_SECRET` | *(empty)* | Signs session tokens (the installer generates one). If empty, a random secret is used per process and everyone is signed out when the agent restarts |
| `DORIS_ALLOWED_EMAILS` | *(empty)* | Bootstrap admin emails, comma-separated (`a@x.com,b@x.com`) or a JSON list. Other users are managed from the portal's Users page; if this is empty and no users have been added, any verified Google account is accepted |
| `DORIS_HEALTH_CACHE_SECONDS` | `30` | How long to cache the DHCP health check (limits PowerShell spawns) |
| `DORIS_CORS_ORIGINS` | `["*"]` | Allowed CORS origins, comma-separated or a JSON list |
| `DORIS_POWERSHELL_PATH` | `powershell.exe` | Path to PowerShell |
| `DORIS_POWERSHELL_TIMEOUT` | `60` | PS command timeout (seconds) |
| `DORIS_CACHE_DB_PATH` | `doris_cache.db` | SQLite database file path |
| `DORIS_SYNC_INTERVAL_MINUTES` | `360` | Full (reconciliation) sync interval while the audit-log tailer is running. **Changed from 30** — lease changes now stream in live between full syncs |
| `DORIS_SYNC_FALLBACK_INTERVAL_MINUTES` | `30` | Full-sync interval used whenever the tailer is disabled, unsupported, or erroring |
| `DORIS_SYNC_ON_STARTUP` | `True` | Run sync when agent starts |
| `DORIS_SYNC_CONCURRENCY` | `2` | Concurrent PowerShell queries during a background sync (raise for faster syncs, lower to 1 for minimal CPU footprint) |
| `DORIS_AUDIT_TAIL_ENABLED` | `True` | Tail the Windows DHCP audit log and apply lease changes to the cache in near-real-time |
| `DORIS_AUDIT_LOG_PATH` | *(empty)* | Audit log directory (or a single `.log` file) override; empty = discover via `Get-DhcpServerAuditLog` |
| `DORIS_AUDIT_LOG_POLL_SECONDS` | `3.0` | How often the tailer checks the log for new lines |
| `DORIS_AUDIT_LOG_AUTOENABLE` | `False` | If audit logging is off on the server, turn it on (`Set-DhcpServerAuditLog -Enable $true`) instead of falling back to frequent full syncs |
| `DORIS_EVENT_BATCH_SECONDS` | `2.0` | Debounce window for coalescing a burst of audit events into one lease fetch |
| `DORIS_EVENT_BATCH_MAX_IPS` | `50` | Max IPs per targeted `Get-DhcpServerv4Lease` call (renew storms split into chunks) |
| `DORIS_STATS_REFRESH_MINUTES` | `5` | Cheap scope-statistics refresh between full syncs (also detects scope add/remove); `0` disables |
| `DORIS_ALERT_WARNING_THRESHOLD` | `75` | Utilization warning % |
| `DORIS_ALERT_CRITICAL_THRESHOLD` | `90` | Utilization critical % |
| `DORIS_SNAPSHOT_INTERVAL_MINUTES` | `30` | Minimum spacing between utilization history snapshots |
| `DORIS_SNAPSHOT_RETENTION_DAYS` | `30` | Days to keep utilization history |
| `DORIS_DEVICE_HISTORY_RETENTION_DAYS` | `180` | Days to keep device IP-history records |
| `DORIS_PORTAL_URL` | *(empty)* | Web portal URL, used by the tray helper's "Open Portal" (falls back to the agent's `/docs`) |
| `DORIS_CONFIG_DIR` | *(see above)* | Env var only — overrides where `.env` and relative data paths live |

### API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Agent + DHCP server health, agent memory usage (direct PowerShell, cached) |
| `GET` | `/scopes` | All scopes with utilization stats |
| `GET` | `/scopes/{id}/leases` | Leases for a scope |
| `GET` | `/scopes/{id}/reservations` | Reservations for a scope |
| `GET` | `/scopes/{id}/options` | DHCP option values for a scope |
| `GET` | `/scopes/export/csv` | Export all scopes as CSV |
| `POST` | `/scopes/{id}/state` | Activate/deactivate a scope (direct PowerShell) |
| `GET` | `/leases` | All leases across all scopes |
| `GET` | `/leases/search?q=` | Search leases by IP, MAC, or hostname |
| `GET` | `/leases/export/csv` | Export all leases as CSV |
| `DELETE` | `/leases/{scope_id}/{ip}` | Release (delete) a lease (direct PowerShell) |
| `GET` | `/reservations` | All reservations across all scopes |
| `POST` | `/reservations` | Create a new reservation (direct PowerShell) |
| `DELETE` | `/reservations/{scope_id}/{ip}` | Delete a reservation (direct PowerShell) |
| `GET` | `/search?q=` | Global search across scopes, leases, reservations |
| `GET` | `/oui?mac=` | MAC address vendor lookup |
| `GET` | `/devices/{mac}` | Device detail: current leases, reservations, hostnames, vendor |
| `GET` | `/devices/{mac}/history` | IP tenancy intervals recorded for a MAC (built up at each sync) |
| `GET` | `/ips/{ip}` | IP detail: current holder plus every device that has held the address |
| `GET` | `/history?hours=168` | Utilization history snapshots |
| `GET` | `/history/thresholds` | Alert threshold configuration |
| `GET` | `/sync/status` | Last full sync, last incremental event, `data_version` change counter, tailer state |
| `POST` | `/sync` | Trigger an on-demand sync |
| `GET` | `/users/me` | Current caller's identity and admin status |
| `GET` | `/users` | List portal users (admin) |
| `POST` | `/users` | Add a portal user or update their role (admin) |
| `DELETE` | `/users/{email}` | Remove a portal user (admin) |

### How Sync Works

Freshness comes from three cooperating loops:

**Audit-log tailer (near-real-time lease changes).** The Windows DHCP service writes one line per lease event (assign, renew, release, expire, delete, conflict) to `DhcpSrvLog-<Day>.log`. The agent tails today's file every `audit_log_poll_seconds`, parses new lines, and — using each line only as a trigger — batches the affected IPs and re-fetches them authoritatively with one `Get-DhcpServerv4Lease -IPAddress ip1,ip2,...` call. Fetched leases are upserted; requested IPs the server no longer returns are deleted from the cache. Assign/renew events also feed device history using the log line's own timestamp, so IP-tenancy intervals are event-accurate instead of limited to sync cadence. The tailer handles the midnight day-file rotation, weekly file reuse/truncation, and agent restarts (it persists its file offset and resumes; anything missed is covered by the startup sync). Log lines lack scope/option/reservation data, so config changes made outside Doris are covered by the loops below.

**Stats refresh (every `stats_refresh_minutes`).** One cheap PowerShell call updates all scope statistics, records utilization snapshots (at most every `snapshot_interval_minutes`), and doubles as a config-drift tripwire: a scope appearing or vanishing triggers a full sync.

**Full reconciliation sync (every `sync_interval_minutes`, default 6 h).** On startup (if `sync_on_startup` is true) and on the interval, the agent fetches all scopes, statistics, leases, reservations, and scope options, then upserts them and prunes rows that disappeared — scoped so a scope whose fetch failed keeps its existing cached rows rather than being wiped. If the tailer is disabled (e.g. audit logging turned off on the server), unsupported, or failing, the sync loop automatically tightens to `sync_fallback_interval_minutes` (the pre-incremental behavior) within a minute.

Every cache write bumps a `data_version` counter exposed at `/sync/status`; the UI polls it and refetches when it changes, so pages update within seconds of a lease event. All read endpoints serve from SQLite — no PowerShell calls for normal reads. Write operations (create/delete reservation, release lease, change scope state) go direct to PowerShell then refresh the affected scope's cache. An `asyncio.Lock` prevents concurrent syncs.

### Memory monitoring

Long-running agents previously showed unbounded memory growth. The suspected causes — a fresh `powershell.exe` spawned for every `/health` poll and unreaped processes on the timeout path — are addressed by the health-check cache and proper kill/reap handling. To verify on a live server, watch `memory_mb` in `/health` responses or the `agent RSS` figure logged after each sync; it should plateau after the first few syncs rather than climb steadily.

## UI

### Setup

```bash
cd ui
cp .env.example .env
# Edit .env and set VITE_GOOGLE_CLIENT_ID (see below)
npm install
npm run dev
```

The dev server proxies `/api` to `http://localhost:8080`. To use another agent, set
`DORIS_DEV_AGENT_URL` in your shell, e.g. `DORIS_DEV_AGENT_URL=http://your-dhcp-server:8080 npm run dev`.

### Docker deployment

The UI ships as a prebuilt image on GHCR: nginx serving the Vite bundle, proxying `/api/*` to the agent (same prefix-stripping as the Vite dev proxy) and handling SPA routing.

**Deploys are driven by Arcane**, which syncs this repo. Every push to `main` runs [`.github/workflows/build.yml`](.github/workflows/build.yml), which builds the image, pushes it to `ghcr.io/joshua-wise/doris-dhcp` as both the short commit SHA and `latest`, then rewrites the `image:` tag in `docker-compose.yml` and commits it back as `github-actions[bot]`. Arcane picks up that commit and rolls the container forward. Nothing is built on the host, and the tag in `docker-compose.yml` should never be edited by hand.

To run it yourself — pull the published image rather than building it:

```bash
docker compose pull
docker compose up -d
```

Configuration comes from a `.env` file next to `docker-compose.yml` (optional; the compose file declares it `required: false`). Copy [`.env.example`](.env.example) and fill it in:

```
DORIS_AGENT_URL=http://your-dhcp-server:8080
UI_PORT=3100
```

`DORIS_AGENT_BACKUP_URL` optionally names a DHCP failover partner's agent
for nginx to use while the primary is unreachable (see
[DHCP failover partners](#dhcp-failover-partners)).

`DORIS_AGENT_URL` is read at container start, so the same image can point at different agents. The Google client ID is different — it is baked into the bundle at build time from the `VITE_GOOGLE_CLIENT_ID` build arg, which the workflow reads from the repository variable (or secret) of the same name. Changing it requires a rebuild, not a restart. The optional `VITE_ORG_NAME` works the same way: set it as a repository variable to show your organization's name at the bottom of the sign-in page.

### Google SSO Authentication

The UI requires Google Sign-In. To configure it:

1. Go to the [Google Cloud Console](https://console.cloud.google.com/apis/credentials)
2. Create a new project (or select an existing one)
3. Navigate to **APIs & Services > Credentials**
4. Click **Create Credentials > OAuth 2.0 Client ID**
5. Set **Application type** to **Web application**
6. Under **Authorized JavaScript origins**, add your UI's origin (e.g. `http://localhost:5173`)
7. Click **Create** and copy the **Client ID**
8. Set it in `ui/.env`:
   ```
   VITE_GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
   ```

Google Sign-In alone only gates the UI — anyone who can reach the agent directly could still call the API. To close that gap, set the same client ID on the agent (`DORIS_GOOGLE_CLIENT_ID`) so it verifies the ID token on every request, and list who's allowed in `DORIS_ALLOWED_EMAILS` (otherwise any Google account signed into your client is accepted).

### Tech Stack

- React 19, React Router, TanStack Query, TanStack Table
- Tailwind CSS v4
- Vite 7

## Project Structure

```
agent/
├── config.py              # Settings (pydantic-settings)
├── main.py                # FastAPI app, lifespan, CORS
├── models/
│   ├── health.py          # HealthResponse
│   ├── history.py         # UtilizationSnapshot, AlertThresholds
│   ├── lease.py           # Lease
│   ├── reservation.py     # Reservation, ReservationCreate
│   ├── scope.py           # Scope, ScopeStatistics, ScopeWithStats
│   └── sync.py            # SyncStatus, SyncResult
├── routers/
│   ├── health.py          # GET /health
│   ├── history.py         # GET /history, GET /history/thresholds
│   ├── leases.py          # GET /leases, search, CSV export
│   ├── oui.py             # GET /oui (MAC vendor lookup)
│   ├── reservations.py    # GET/POST/DELETE /reservations
│   ├── scopes.py          # GET /scopes, options, CSV export
│   ├── search.py          # GET /search (global search)
│   └── sync.py            # GET /sync/status, POST /sync
├── services/
│   ├── cache.py           # CacheService (SQLite)
│   └── dhcp.py            # DHCPService (PowerShell)
└── requirements.txt

ui/
├── src/
│   ├── api/client.js      # API functions
│   ├── components/
│   │   ├── DataTable.jsx  # Sortable/filterable/paginated table
│   │   ├── GlobalSearch.jsx # Full-screen search overlay
│   │   └── OuiLookup.jsx  # MAC vendor lookup tooltip
│   ├── pages/
│   │   ├── Dashboard.jsx
│   │   ├── Leases.jsx
│   │   ├── Reservations.jsx
│   │   ├── ScopeDetail.jsx
│   │   └── Scopes.jsx
│   ├── App.jsx            # Layout shell with sidebar
│   ├── main.jsx           # Router + QueryClient setup
│   └── index.css          # Tailwind + dark mode CSS vars
├── vite.config.js
└── package.json
```
