# Plutora MCP Server

An MCP (Model Context Protocol) server that lets Claude Code interact with the Plutora release management API. It runs on demand as a subprocess — no permanently running process required.

## How it works

Claude Code launches `server.py` as a subprocess when a session starts and communicates over stdin/stdout (stdio transport). The process authenticates once, caches the OAuth2 token in memory, and shuts down when the session ends.

```
~/.claude/settings.json
        │  forks on session start
        ▼
server.py  (FastMCP, stdio)
        │
        ├── plutora_client.py   OAuth2 auth + API helpers
        └── tools/              66 MCP tools across 12 entity types
```

## Requirements

- Python 3.12+
- Plutora credentials (OAuth2 client ID/secret + username/password)

## Quick start — no clone, via `uvx` (recommended)

If you have [`uv`](https://docs.astral.sh/uv/) installed (`brew install uv` or
`curl -LsSf https://astral.sh/uv/install.sh | sh`), you don't need to clone the
repo at all. Add this to `~/.claude/settings.json`:

```json
{
  "mcpServers": {
    "plutora": {
      "command": "uvx",
      "args": ["--from", "git+<repo-url>", "plutora-mcp"],
      "env": {
        "PLUTORA_AUTH_URL": "https://ukoauth.plutora.com/",
        "PLUTORA_BASE_URL": "https://ukapi.plutora.com/",
        "PLUTORA_CLIENT_ID": "...",
        "PLUTORA_CLIENT_SECRET": "...",
        "PLUTORA_USERNAME": "...",
        "PLUTORA_PASSWORD": "..."
      }
    }
  }
}
```

Restart Claude Code. On first launch `uvx` clones, builds, and caches the server
(~10–30s); subsequent launches start in under a second from cache.

**Pin to a specific version:** append `@<tag-or-sha>` to the git URL, e.g.
`git+<repo-url>@v0.1.0`. Without a pin, `uvx` reuses the cached revision — refresh
with `uv cache clean plutora-mcp`.

**Private repos:** authenticate first (`gh auth login` or add an SSH key); then
use `git+ssh://git@<host>/<org>/plutora-mcp.git` as the `--from` value.

## Quick start — local clone

```bash
git clone <repo-url> plutora-mcp
cd plutora-mcp
./install.sh
```

`install.sh` creates a venv, installs the package, copies `credentials.cfg.example`
to `credentials.cfg`, and prints the Claude Code registration snippet. Edit
`credentials.cfg` with your Plutora credentials, then paste the snippet into
`~/.claude/settings.json` and restart Claude Code.

## Setup (manual)

```bash
git clone <repo-url> plutora-mcp
cd plutora-mcp
python3 -m venv .venv
.venv/bin/pip install .
cp credentials.cfg.example credentials.cfg    # then edit
```

## Credentials

The server searches for `credentials.cfg` in this order:

1. `<repo>/credentials.cfg` (local to this project)
2. `~/.plutora/credentials.cfg` (user-level)

`credentials.cfg.example` is a checked-in template. Copy it to `credentials.cfg` (which is gitignored) and fill in your values. The format is:

```json
{
  "urls": {
    "authUrl": "https://ukoauth.plutora.com/",
    "baseUrl": "https://ukapi.plutora.com/"
  },
  "credentials": {
    "client_id": "YOUR_CLIENT_ID",
    "client_secret": "YOUR_CLIENT_SECRET",
    "username": "your.email@example.com",
    "password": "YOUR_PASSWORD"
  },
  "defaults": {
    "organization": "Your Organization Name",
    "TecrType": "Software Deployment - Test",
    "DeploymentPlanType": "Deployment",
    "User": "your.email@example.com"
  },
  "stale_tecr_cleanup": {
    "type_filter": "",
    "target_type": "",
    "target_status": "Completed"
  }
}
```

Individual values can be overridden by environment variables (`PLUTORA_AUTH_URL`, `PLUTORA_BASE_URL`, `PLUTORA_CLIENT_ID`, `PLUTORA_CLIENT_SECRET`, `PLUTORA_USERNAME`, `PLUTORA_PASSWORD`). Environment variables take precedence over the config file. This is the recommended approach when registering the server via `~/.claude/settings.json`:

```json
{
  "mcpServers": {
    "plutora": {
      "command": "plutora-mcp",
      "env": {
        "PLUTORA_AUTH_URL": "https://ukoauth.plutora.com/",
        "PLUTORA_BASE_URL": "https://ukapi.plutora.com/",
        "PLUTORA_CLIENT_ID": "...",
        "PLUTORA_CLIENT_SECRET": "...",
        "PLUTORA_USERNAME": "...",
        "PLUTORA_PASSWORD": "..."
      }
    }
  }
}
```

## Claude Code Registration

After `pip install .` (the venv provides a `plutora-mcp` console script), add this to `~/.claude/settings.json`:

```json
{
  "mcpServers": {
    "plutora": {
      "command": "<repo>/.venv/bin/plutora-mcp"
    }
  }
}
```

If the venv's `bin` directory is already on your `PATH`, `"command": "plutora-mcp"` is enough.
Alternatively, invoke `server.py` directly:

```json
{
  "mcpServers": {
    "plutora": {
      "command": "<repo>/.venv/bin/python",
      "args": ["<repo>/server.py"]
    }
  }
}
```

Restart Claude Code after any changes to `settings.json`. Run `/mcp` to verify the server and tools are loaded.

## Tools (66 total)

### Lookups — resolve names to UUIDs before creating records

| Tool | Description |
|------|-------------|
| `get_lookup_values(lookup_type)` | Status, type, priority lists — e.g. `ChangeStatus`, `EnvironmentStatus` |
| `get_custom_fields(entity_type)` | Custom field definitions — e.g. `SystemCustomField`, `ChangeCustomField` |
| `get_users()` | All users with IDs |
| `get_organizations()` | All organizations with IDs |
| `get_release_templates()` | Available release templates |
| `get_work_item_names()` | Phase/work-item names |

### Systems

| Tool | Description |
|------|-------------|
| `search_systems(filter?)` | Search by OData filter, e.g. `` `name` = `CRM` `` |
| `get_system(system_id)` | Fetch full system including custom fields |
| `create_system(name, ...)` | Create system or subsystem (`parent_ids` for subsystems) |
| `update_system(system_id, ...)` | Partial update via GET + merge + PUT |
| `set_system_custom_fields(system_id, fields)` | Set custom field values |

### Environments

| Tool | Description |
|------|-------------|
| `search_environments(filter?)` | Search, e.g. `` `name` = `CRM_SIT` `` |
| `get_environment(environment_id)` | Fetch full environment |
| `create_environment(name, linked_system_id, ...)` | Create — 4 fields mandatory (see notes) |
| `update_environment(environment_id, ...)` | Partial update |
| `set_environment_custom_fields(environment_id, fields)` | Set custom fields |
| `get_hosts(environment_id)` | List hosts on an environment |
| `create_host(environment_id, name)` | Add a host |
| `set_environment_health_check(environment_id, health, test_name?)` | Set health status: `1` = healthy, `2` = unhealthy |

### Environment Groups

| Tool | Description |
|------|-------------|
| `search_env_groups(filter?)` | Search groups |
| `get_env_group(group_id)` | Fetch a group |
| `create_env_group(name, ...)` | Create a group |
| `update_env_group(group_id, ...)` | Partial update |

### Releases

| Tool | Description |
|------|-------------|
| `search_releases(filter?)` | Filter by `identifier`, e.g. `` `identifier` = `CRM_2026_R01` `` |
| `get_release(release_id)` | Fetch full release |
| `create_release(identifier, name, ...)` | Create via template — uses `/releasetemplates/createrelease` |
| `update_release(release_id, ...)` | Partial update |
| `set_release_custom_fields(release_id, fields)` | Set custom fields |
| `link_system_to_release(release_id, system_id)` | Associate a system (required before builds) |
| `get_release_phases(release_id)` | Fetch phases (used for TEBR booking) |

### Criteria

| Tool | Description |
|------|-------------|
| `search_release_criteria(release_id, full?)` | List all criteria on a release; slim projection by default |
| `get_release_criterion(release_id, criterion_id)` | Fetch a single criterion |
| `create_release_criterion(release_id, title, ...)` | Create — `status` and `type` are string enums (not UUID lookups) |
| `update_release_criterion(release_id, criterion_id, ...)` | Partial update via GET + merge + PUT |
| `delete_release_criterion(release_id, criterion_id)` | Delete a criterion |
| `set_criterion_custom_fields(release_id, criterion_id, fields)` | Set custom field values |

**Status values**: `NotStarted` · `InProgress` · `Completed` · `NA`

**Type values**: `Activity` · `Milestone` · `StageGate` · `DecisionPoint` · `EntryCriteria` · `ExitCriteria`

### Activities

| Tool | Description |
|------|-------------|
| `search_release_activities(release_id, full?)` | List all activities on a release; slim projection by default |
| `get_release_activity(release_id, activity_id)` | Fetch a single activity |
| `create_release_activity(release_id, title, ...)` | Create — `status` and `type` are string enums (not UUID lookups) |
| `update_release_activity(release_id, activity_id, ...)` | Partial update via GET + merge + PUT |
| `delete_release_activity(release_id, activity_id)` | Delete an activity |
| `set_activity_custom_fields(release_id, activity_id, fields)` | Set custom field values |

**Status values**: `NotStarted` · `InProgress` · `Completed` · `NA`

**Type values**: `Activity` · `Milestone` · `StageGate` · `DecisionPoint` · `EntryCriteria` · `ExitCriteria`

### Changes

| Tool | Description |
|------|-------------|
| `search_changes(filter?)` | Filter by Jira key, e.g. `` `Jira Key` = `CRM-0001` `` |
| `get_change(change_id)` | Fetch full change |
| `create_change(name, ...)` | Create with type/status/priority UUIDs |
| `update_change(change_id, ...)` | Partial update; merges `additionalInformation` by field ID |
| `link_change_to_release(change_id, release_id)` | Link delivery release — separate call from create |
| `link_change_to_system(change_id, system_id)` | Associate a system |

### Builds

| Tool | Description |
|------|-------------|
| `search_builds(filter?, system_id?)` | Search builds |
| `get_build(build_id)` | Fetch a build |
| `create_build(system_id, build_number, build_status, ...)` | Status must be `SUCCESSFUL` or `FAILED` (uppercase) |
| `add_build_job_execution(build_id, job_name, status, ...)` | Add CI job step results |

### TECRs (Technical Environment Change Requests)

| Tool | Description |
|------|-------------|
| `search_tecrs(filter?)` | Filter by title, type, status, date, etc. |
| `get_tecr(tecr_id)` | Fetch a TECR |
| `create_tecr(title, ...)` | Create — uses `projectID`, `crTypeID`, `crStatusID`, `userID` |
| `update_tecr(tecr_id, ...)` | Partial update |
| `set_tecr_custom_fields(tecr_id, fields)` | Set custom fields |
| `link_tecr_environment(tecr_id, environment_id, ...)` | POST + PUT sequence; optional build stamping |

### TEBRs (Technical Environment Booking Requests)

| Tool | Description |
|------|-------------|
| `search_tebrs(filter?)` | Filter by title |
| `get_tebr(tebr_id)` | Fetch a TEBR |
| `create_tebr(title, ...)` | Create — all ID fields use uppercase suffix (`statusID`, `typeID`, etc.) |
| `update_tebr(tebr_id, ...)` | Partial update |
| `set_tebr_custom_fields(tebr_id, fields)` | Set custom fields |
| `book_tebr_environment(tebr_id, environment_id, ...)` | Book via `POST /Bookings` |

### Bookings

| Tool | Description |
|------|-------------|
| `search_bookings(filter?)` | Search environment bookings; filter by date range or status |
| `get_booking(booking_id)` | Fetch a single booking by UUID |

## API Notes

### Filter syntax

All `search_*` tools accept an optional `filter` string passed as a query parameter.
Wrap **both field names and values** in backticks:

```
`fieldName` operator `value`
```

#### Operators

| Operator | Symbol | Notes |
|----------|--------|-------|
| Equals | `=` | |
| NotEquals | `!=` | |
| Contains | `~` | substring match |
| NotContains | `!~` | |
| GreaterThan | `>` | |
| GreaterOrEqual | `>=` | |
| LessThan | `<` | |
| LessOrEquals | `<=` | |
| HasValue | `!∅` | field is non-null |
| HasNoValue | `∅` | field is null |
| IsWithin | | comma-separated list — **no spaces after commas** |

Filters are **case-insensitive**.

#### Logical operators

`AND` and `OR` are both supported; `AND` takes precedence.
When combining multiple expressions, **every** expression must be wrapped in its own parentheses — wrapping only one causes an error:

```
# Wrong
`name` ~ `ABC` or ( `displayColor` ~ `#` )

# Correct
( `name` ~ `ABC` ) or ( `displayColor` ~ `#` )
```

#### Date formats

`YYYY-MM-DD` · `YYYY/MM/DD` · `MM/DD/YYYY` · `DD-MM-YYYY`

#### Examples

```
# Equals
`identifier` = `CRM_2026_R01`

# Contains
`name` ~ `CRM`

# Date range (two expressions — parentheses required)
( `implementationDate` >= `2026-01-01` ) and ( `implementationDate` <= `2026-03-31` )

# Not equal
`releaseStatusType` != `Completed`

# Multi-word value — backtick the value
`name` ~ `API UAT Connect`

# IsWithin — no spaces after commas
`name` IsWithin `CRM_2026_R01,CRM_2026_R02,CRM_2026_R03`

# Has a value set
`implementationDate` HasValue

# Custom field filter (use exact field name)
`Jira Key` = `CRM-0001`

# TECR filter combining type, status exclusion, and overdue date
`crType` = `Helix CRQ` and `CRStatus` NotEquals `Closed` and `dueDate` <= `2026-05-04`
```

### POST /filter endpoints

Releases, Changes, TECRs, and TEBRs also support `POST /{entity}/filter` with a JSON body
for complex nested filters and server-side sorting:

```json
{
  "pageNum": 0,
  "recordsPerPage": 25,
  "ExpandoObject": {
    "Left": { "Left": "name", "Operator": "contains", "Right": "abc" },
    "Operator": "And",
    "Right": { "Left": "type", "Operator": "not equal", "Right": "Defect" }
  }
}
```

Sorting is added via `searchFilters`:

```json
{
  "searchFilters": [{ "property": "name", "direction": "asc", "value": "abc", "operator": "contains" }],
  "pageNum": 0,
  "recordsPerPage": 25
}
```

### Pagination

All `search_*` tools support pagination via `pageNum` and `recordsPerPage` (or `limit`):

- `pageNum` is **0-based** (first page = 0)
- `recordsPerPage` max is **100**; defaults to 100 if omitted
- Page 2 with 25 records: `pageNum=1&recordsPerPage=25`

### Other notes

**Lookup IDs** — type/status fields require UUIDs, not display names. Always call `get_lookup_values()` first:
```
get_lookup_values("ChangeStatus")  →  [{id: "...", value: "Done"}, ...]
```

**Full-object PUT** — Plutora replaces the entire record on update. The `update_*` tools handle this automatically with a GET + merge + PUT pattern.

**Create environment mandatory fields**: `linked_system_id`, `environment_status_id`, `usage_work_item_id`, `is_shared_environment`

**Create release** uses `POST /releasetemplates/createrelease`, not `POST /releases`.

**Build status** must be uppercase: `SUCCESSFUL` or `FAILED`.

**TECR field names**: `projectID` (release), `crTypeID`, `crStatusID`, `userID`.

**TEBR field names**: `statusID`, `typeID`, `assignedToID`, `requestorID`, `releaseID`.

**Criteria / activity `Completed` status** requires `actualCompletedDate` to be set — the API returns a 400 if it is null. Pass an ISO 8601 string (e.g. the release implementation date) when marking `status="Completed"`.

## Command-line interface (`cli.py`)

`cli.py` lets you invoke any of the 66 MCP tools directly from the terminal without starting Claude Code. Useful for scripting, debugging, and verifying connectivity.

```bash
# List all available tools
.venv/bin/python cli.py list

# Call a tool with no arguments
.venv/bin/python cli.py search_systems

# Call a tool with JSON arguments
.venv/bin/python cli.py search_systems '{"filter": "`name` = `CRM`"}'
.venv/bin/python cli.py get_system '{"system_id": "abc123-..."}'
.venv/bin/python cli.py search_releases '{"filter": "`implementationDate` >= `2026-01-01`"}'
.venv/bin/python cli.py get_lookup_values '{"lookup_type": "ChangeRequestStatus"}'
.venv/bin/python cli.py get_lookup_values '{"lookup_type": "ChangeRequestType"}'
```

Output is pretty-printed JSON. Exit code is non-zero on error.

## Standalone scripts

### stale_tecr_cleanup.py — close overdue TECRs

Finds TECRs whose `dueDate` is more than 2 weeks in the past and transitions them to a configured type and/or status. Uses a server-side filter so only matching records are fetched.

**Configuration** (in `credentials.cfg` under `"stale_tecr_cleanup"`):

| Key | Required | Description |
|-----|----------|-------------|
| `target_status` | Yes | Status name to move stale TECRs to (e.g. `"Completed"`) |
| `type_filter` | No | Only process TECRs of this type name; leave empty to process all types |
| `target_type` | No | Also change the TECR type to this name; leave empty to leave type unchanged |

Names are resolved to UUIDs at startup via the Plutora lookups API. The script exits immediately with the list of available values if a configured name is not found.

```bash
# Preview — no API writes
.venv/bin/python stale_tecr_cleanup.py --dry-run

# Live run
.venv/bin/python stale_tecr_cleanup.py
```

The server-side filter used is:

```
`dueDate` <= `<cutoff>` and `CRStatus` NotEquals `<target_status>` [and `crType` = `<type_filter>`]
```

To schedule as a nightly cron job:

```
0 2 * * * <repo>/.venv/bin/python \
          <repo>/stale_tecr_cleanup.py \
          >> <repo>/stale_tecr_cleanup.log 2>&1
```

## Cron jobs

Two scripts run automatically to keep the demo data realistic over time.

### demo_health_check.py — hourly environment health

Runs every hour and sets a health check status on the six demo environments (`CRM_SIT/UAT`, `ERP_SIT/UAT`, `Portal_SIT/UAT`):

- **08:00–18:00 local time**: each environment has a 95% chance of being online, 5% offline (randomised independently)
- **Outside business hours**: all environments set to offline

This simulates realistic uptime history visible on the Plutora environment dashboard.

```
0 * * * * <repo>/.venv/bin/python \
          <repo>/demo_health_check.py \
          >> <repo>/demo_health_check.log 2>&1
```

### demo_lifecycle_simulator.py — daily release lifecycle

Runs every day at 06:00 and advances the state of the 2026 demo releases (`CRM_2026_*`, `ERP_2026_*`, `Portal_2026_*`):

**Step 1 — Close past releases**
Any release whose `implementationDate` has passed and is not already `Completed` is moved to `Completed` status. All changes linked to that release are moved to `Done`. All remaining criteria on the release are set to `Completed` (using the implementation date as `actualCompletedDate`).

**Step 2 — Activate SIT and UAT bookings**
For every booking that has started (using local time — Plutora stores UTC, UK is BST):

- **SIT booking** (once per release):
  - Sets the release status to `Approved`
  - Marks criteria `Dependancies signed off`, `Scope Signed Off`, and `SIT Regression Test Signed off` as `Completed`
  - Creates a `SUCCESSFUL` build for each subsystem (`Client`, `Server`, `Database`) with simulated CI/CD job execution steps
  - Raises a SIT TECR linking the build, the SIT environment, and the release
- **UAT booking** (once per release):
  - Marks criterion `UAT Regression testing signed off` as `Completed`
  - Raises a UAT TECR reusing the build created during SIT

All operations are fully idempotent — TECRs are checked by title, builds by `buildTag`, and criteria by current status before creating or updating, so re-running produces no duplicates.

```
0 6 * * * <repo>/.venv/bin/python \
          <repo>/demo_lifecycle_simulator.py \
          >> <repo>/demo_lifecycle_simulator.log 2>&1
```

Run with `--dry-run` to log what would be done without making any API writes.

#### Subsystem job steps

| Subsystem | CI pipeline steps |
|-----------|-------------------|
| Client | Source Checkout → Dependency Install → Lint → Compile → Unit Tests → End-to-End Tests → Bundle → Publish Artifact |
| Server | Source Checkout → Dependency Install → Compile → Unit Tests → Integration Tests → Code Coverage → Package → Publish Artifact |
| Database | Source Checkout → Schema Validation → Migration Dry Run → Unit Tests → Integration Tests → Performance Tests → Package Scripts → Publish Artifact |

Each step runs for ~10 minutes; Client starts at 06:00, Server at 07:00, Database at 08:00.

## Testing with demo data

The demo dataset (`demo_2026.xlsx`) has been loaded into Plutora and provides known reference data:

```
# Verify connectivity
get_lookup_values("ChangeStatus")           → list including "Done"
get_users()                                  → list including configured user

# Verify read operations
search_systems(`name` = `CRM`)              → CRM system
search_environments(`name` = `CRM_SIT`)     → CRM_SIT environment
search_releases(`identifier` = `CRM_2026_R01`) → release, impl date 2026-01-30
search_changes(`Jira Key` = `CRM-0001`)     → change linked to CRM_2026_R01
search_tecrs(`Title` = `CRM_Client_CRM_2026_R01_SIT_2026-01-07`) → TECR record
search_tebrs(`Title` = `CRM_2026_R01_Bookings`) → TEBR, status Draft
```

Known demo entities:
- **Systems**: `CRM`, `ERP`, `Portal` + 8 subsystems (`CRM_Client`, `CRM_Server`, etc.)
- **Groups**: `demo_sit`, `demo_uat`, `demo_prod`
- **Environments**: `CRM_SIT/UAT/PROD`, `ERP_SIT/UAT/PROD`, `Portal_SIT/UAT/PROD`
- **Releases**: `{SYSTEM}_2026_R01` through `R04` for each system (12 total)
- **Criteria**: 8 per release — 2 entry criteria (`Operations Sign off`, `Test Manager Sign off`) + 6 exit criteria (`Business Signoff`, `Dependancies signed off`, `Scope Signed Off`, `SIT Regression Test Signed off`, `UAT Regression testing signed off`, `SIT Testing Signed off`)
- **Changes**: 461 records, keys follow `CRM-XXXX` pattern
- **Builds**: numbers 1–4 per subsystem, tags match release identifiers
- **TECRs**: 73 records, titles follow `{Subsystem}_{Release}_{Phase}_{Date}`
- **TEBRs**: 73 records, titles follow `{Release}_Bookings`

## Interactive testing (browser UI)

```bash
cd <repo>
.venv/bin/mcp dev server.py
```

Opens a browser inspector at `http://localhost:5173` to invoke tools manually before using them through Claude Code.

## Project structure

```
plutora-mcp/
├── pyproject.toml               Package metadata + `plutora-mcp` console script entry point
├── install.sh                   One-shot venv + install + credentials bootstrap
├── requirements.txt             mcp[cli]>=1.6.0, requests>=2.28.0
├── LICENSE
│
├── server.py                    MCP server entry point — FastMCP app, registers all tools
├── cli.py                       CLI wrapper — invoke any tool from the terminal
├── plutora_client.py            Config loading, OAuth2 auth, api_get/post/put/get_all,
│                                TTL cache, error formatting, cfg_section()
│
├── credentials.cfg.example      Checked-in config template — copy to credentials.cfg
├── credentials.cfg              Your credentials (gitignored — do not commit)
│
├── tools/
│   ├── _resolve.py              Name → UUID resolvers (backed by TTL cache); also
│   │                            builds custom field payloads from {name: value} dicts
│   ├── _trim.py                 Search result projections — strips large/nested fields
│   │                            so search responses fit in Claude's context window
│   ├── lookups.py               Lookup values, custom fields, users, orgs, templates
│   ├── systems.py               Systems CRUD + custom fields
│   ├── environments.py          Environments + hosts + health check CRUD
│   ├── env_groups.py            Environment groups CRUD
│   ├── releases.py              Releases CRUD + system linking + phase fetch
│   ├── criteria.py              Release criteria CRUD + custom fields
│   ├── activities.py            Release activities CRUD + custom fields
│   ├── changes.py               Changes CRUD + release/system linking
│   ├── builds.py                Builds + CI job execution steps
│   ├── tecrs.py                 TECRs + environment linking (two-step POST + PUT)
│   ├── tebrs.py                 TEBRs + environment booking
│   └── bookings.py              Bookings search (paginated)
│
├── stale_tecr_cleanup.py        Standalone: close TECRs >2 weeks past due date
├── demo_health_check.py         Cron (hourly): environment health simulation
├── demo_health_check.log        Runtime log for demo_health_check.py
├── demo_lifecycle_simulator.py  Cron (daily 06:00): release/build/TECR lifecycle
├── demo_lifecycle_simulator.log Runtime log for demo_lifecycle_simulator.py
│
├── examples/
│   └── swagger.json             Plutora REST API OpenAPI/Swagger spec — reference for
│                                available endpoints, request/response shapes, and field names
│
└── docs/
    ├── MCP_Introduction_Planview.pptx    Overview deck: what MCP is and how it works
    └── Plutora_MCP_Server_Overview.pptx  Deep-dive deck: this server's architecture and tools
```
