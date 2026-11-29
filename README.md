# FlagGuard

A safety-first CLI for inspecting, changing, auditing, and rolling back feature flags in a self-hosted [Flagsmith](https://www.flagsmith.com/) instance.

---

## 1. Introduction

Feature flags control live application behavior in production. Toggling the wrong flag—or toggling a flag in **Production** instead of **Development**—can cause immediate user-facing outages.

**FlagGuard** wraps the Flagsmith Management API in a safety-first terminal workflow designed for developers, release engineers, and SREs who want guardrails around manual flag operations:

- **Explicit confirmation** before every state change.
- **Strong typed confirmation** for `Production` using the canonical environment name.
- **Pre-update stale-state checks** and **post-update remote verification**.
- **Local JSONL audit logging** with **conflict-checked rollback**.

---

## 2. Implemented Features

- **Connectivity & context check (`doctor`)**: Verifies Flagsmith server reachability via `/health/liveness/` and validates the active organisation/project when configured.
- **Organisation & project context switching (`organisations`, `organisation switch`, `projects`, `project switch`)**: Discover accessible organisations and projects, select an active context, and persist it to `~/.config/flagguard/config.toml` (with `0600` permissions and no credentials).
- **Environment & feature discovery (`environments`, `flags`)**: Lists project environments and feature flags for the active project with safe same-origin pagination.
- **Environment-level flag inspection (`get`)**: Reads the default environment-level feature state (ignoring identity-specific and segment-specific overrides).
- **Safe state changes (`enable`, `disable`)**:
  - Detects no-op changes before prompting.
  - Requires interactive confirmation (`y/N` for non-protected environments; exact canonical typed confirmation for `Production`).
  - Checks expected current remote state before `PATCH` and re-reads the feature state afterward to verify the change took effect.
- **Local JSONL audit logging (`audit`)**: Records verified changes and rollbacks with UUIDs, timestamps, actor, and states; supports `--environment` and `--feature` filters.
- **Conflict-checked rollback (`rollback`)**: Restores the `previous_state` of the latest verified audit event for a flag, rejecting older events and remote state mismatches, and enforces the same Production confirmation rules.
- **Safe API pagination**: Follows relative and same-origin `next` pagination links while rejecting cross-origin redirects and pagination loops.

---

## 3. Architecture

FlagGuard separates CLI interaction, safety policy, business logic, HTTP transport, configuration, and audit persistence into focused modules under `flagguard/`:

| Module | Responsibility |
| --- | --- |
| `flagguard/cli.py` | Typer commands, Rich tables/output (with markup escaping), interactive confirmation prompts, and CLI exit codes. |
| `flagguard/service.py` | `FlagGuardService`: resolves environments/features case-insensitively, isolates environment-level feature states, checks `expected_current_state`, and verifies updates. |
| `flagguard/client.py` | `FlagsmithClient`: `requests.Session` wrapper with `Api-Key` auth, 10s timeouts, HTTP error mapping, response-shape validation, and same-origin pagination. |
| `flagguard/safety.py` | Protected-environment detection (`production`, case-insensitive/trimmed) and exact canonical confirmation validation. |
| `flagguard/audit.py` | `AuditLogger`: appends and structurally validates JSONL audit records (`~/.local/state/flagguard/audit.jsonl`). |
| `flagguard/config.py` | `FlagGuardConfig`: loads and validates `.env` / environment variables (`repr=False` on `api_key`, URL scheme/host checks). |
| `flagguard/exceptions.py` | Domain exceptions (`FlagGuardError`, `AuthenticationError`, `PermissionDeniedError`, `ResourceNotFoundError`, `APIError`, `FlagGuardConnectionError`). |

### Normal Change Flow

```mermaid
flowchart LR
    U["User CLI"] --> CLI["cli.py"]
    CLI --> CFG["config.py (.env)"]
    CLI --> SVC["service.py"]
    SVC --> HTTP["client.py (Flagsmith API)"]
    SVC --> CLI
    CLI --> SAF["safety.py (Confirmation)"]
    SAF --> CLI
    CLI --> SVC2["service.py: set_flag_state (Pre-check + PATCH + Verify)"]
    SVC2 --> HTTP
    CLI --> AUD["audit.py (audit.jsonl)"]
```

---

## 4. Installation

### Fresh Environment

```bash
git clone <REPOSITORY_URL>
cd flagsmith
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### Development & Test Dependencies

To run the unit test suite (`tests/`), install `pytest` and `pytest-mock`:

```bash
pip install pytest pytest-mock
pytest -q
```

---

## 5. Configuration

FlagGuard reads configuration from environment variables or a local `.env` file via `python-dotenv`:

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `FLAGSMITH_API_URL` | Yes | — | Base URL of your Flagsmith server (HTTP or HTTPS, e.g. `http://localhost:8000`). |
| `FLAGSMITH_API_KEY` | Yes | — | Flagsmith Management API key (`Api-Key` header). Never commit this value. |
| `FLAGSMITH_PROJECT_ID` | No | `None` | Optional explicit project ID override. When unset, FlagGuard uses the project selected via `flagguard project switch`. |

### Persistent Organisation & Project Context

Active organisation and project selections are stored separately from credentials in:

```text
~/.config/flagguard/config.toml
```

Example:

```toml
organisation_id = 1
project_id = 1
```

- Only `organisation_id` and `project_id` are stored here — **never** API keys or environment API keys.
- FlagGuard creates `~/.config/flagguard/` (`0700`) and `config.toml` (`0600`) where supported.
- If no project is configured (neither `config.toml` nor `FLAGSMITH_PROJECT_ID`), FlagGuard does **not** fall back to ID `1`; project-scoped commands exit safely and instruct you to run `flagguard organisation switch` and `flagguard project switch`.
- If a configured organisation or project is deleted or inaccessible, FlagGuard reports the error and instructs you to switch to a valid selection.

Copy `.env.example` to `.env` and fill in your local values:

```env
FLAGSMITH_API_URL=http://localhost:8000
FLAGSMITH_API_KEY=your_management_api_key
FLAGSMITH_PROJECT_ID=1
```

### Obtaining a Flagsmith Management API Key

1. Open your Flagsmith dashboard (e.g., `http://localhost:8000`).
2. Go to **Organisation Settings → Keys** (or **Account → API Keys** depending on your Flagsmith version) and create a **Management API Key**.
3. Copy the project ID from your Flagsmith project URL or settings and place both values in `.env` (which is ignored by Git).

---

## 6. CLI Reference

Run `flagguard --help` to see all available commands:

```bash
flagguard doctor
flagguard organisations
flagguard organisation switch
flagguard projects
flagguard project switch
flagguard environments
flagguard flags
flagguard get ENVIRONMENT FEATURE
flagguard enable ENVIRONMENT FEATURE
flagguard disable ENVIRONMENT FEATURE
flagguard audit [--environment ENV | -e ENV] [--feature FEAT | -f FEAT]
flagguard rollback EVENT_ID
```

### Command Details

- **`flagguard doctor`**  
  Checks Flagsmith server reachability (`/health/liveness/`) and validates the active organisation/project when configured. Exits `0` if reachable and valid, `1` otherwise.
- **`flagguard organisations`**  
  Lists all organisations accessible to the authenticated API key with their IDs.
- **`flagguard organisation switch`**  
  Interactively selects and saves the active organisation to `~/.config/flagguard/config.toml`. If the previously selected project does not belong to the new organisation, it is cleared and you are prompted to run `flagguard project switch`.
- **`flagguard projects`**  
  Lists projects belonging to the active organisation.
- **`flagguard project switch`**  
  Interactively selects and saves the active project (validated against the active organisation) to `~/.config/flagguard/config.toml`. Subsequent commands (`environments`, `flags`, `get`, `enable`, `disable`, `rollback`) automatically use this project.
- **`flagguard environments`**  
  Lists project environments (`ID`, `Environment`). Environment API keys are never displayed.
- **`flagguard flags`**  
  Lists project feature flags (`ID`, `Feature`).
- **`flagguard get ENVIRONMENT FEATURE`**  
  Displays the current environment-level `Enabled` state (`True` / `False`) for a feature.
- **`flagguard enable ENVIRONMENT FEATURE`** / **`flagguard disable ENVIRONMENT FEATURE`**  
  Checks current state (exits early if already in the requested state), prompts for confirmation, applies the change with stale-state checking, verifies the updated state, and writes an audit record.
  - Non-production prompt: `Apply this change? [y/N]:`
  - Production prompt: `WARNING: You are changing a Production flag.` followed by `Production is protected. Type 'Production' to confirm:`
- **`flagguard audit [-e/--environment ENV] [-f/--feature FEAT]`**  
  Displays audit history newest-first, optionally filtered case-insensitively by environment and/or feature.
- **`flagguard rollback EVENT_ID`**  
  Restores `previous_state` from a verified audit event, after verifying it is the latest event for that `(environment, feature)` and that the current remote state matches `new_state`. Enforces the same Production warning and typed confirmation.

---

## 7. Safety Model

1. **Canonical Environment Names**: Even if you pass `production` on the CLI, FlagGuard resolves the canonical environment name returned by Flagsmith (`Production`) and uses it for Production detection, prompts, validation, API updates, and audit logs.
2. **Production Typed Confirmation**: `safety.py` treats `production` (case-insensitive, whitespace-trimmed) as protected and requires an exact, case-sensitive match to the canonical name (e.g. `Production`). Aliases like `Production-EU` or `prod` are not automatically treated as `Production`.
3. **Stale-State Protection**: `change_flag()` and `rollback()` pass `expected_current_state` to `set_flag_state()`, which re-reads the remote state immediately before `PATCH` and aborts if another user changed it while you were at the prompt.
4. **Post-Update Verification**: After `PATCH`, `set_flag_state()` calls `GET /api/v1/environments/{key}/featurestates/{id}/` to confirm the remote `enabled` value matches the requested state.
5. **No-Op Suppression**: If the remote flag already matches the requested state, FlagGuard reports a no-op and does **not** write a phantom audit event.
6. **Rollback Conflict Detection**: `rollback` rejects unverified events, rejects older events when a newer event exists for the same `(environment, feature)`, and rejects rollbacks when the live remote state differs from the event's recorded `new_state`.

> **Concurrency Limitation:** The `expected_current_state` check narrows the race window between the confirmation prompt and the `PATCH` request, but it is **not** an atomic compare-and-swap. A concurrent update occurring between FlagGuard's pre-PATCH `GET` and `PATCH` can still overwrite a remote change because the Flagsmith Management API endpoint used does not enforce an ETag/version precondition.

---

## 8. Audit Log

- **Default path**: `~/.local/state/flagguard/audit.jsonl` (newline-delimited JSON).
- **Event fields**:
  - `id` (UUIDv4 string)
  - `schema_version` (`1`)
  - `timestamp` (UTC ISO-8601 string)
  - `actor` (`getpass.getuser()`)
  - `action` (`"change"` or `"rollback"`)
  - `environment` (canonical environment name)
  - `feature` (canonical feature name)
  - `previous_state` (`bool`)
  - `new_state` (`bool`)
  - `verified` (`bool`)
  - `rollback_of` (`null` for `"change"`, target event UUID string for `"rollback"`)
- **Structural validation**: `AuditLogger.read_events()` validates JSON syntax, required fields, UUIDs, `schema_version == 1`, strict boolean types, ISO timestamps, and `action`/`rollback_of` consistency. Any malformed record raises `ValueError`.
- **Audit persistence failure**: If the remote `enable`, `disable`, or `rollback` succeeds and is verified, but writing `audit.jsonl` raises `OSError`, FlagGuard prints a clear warning that the remote change was verified while the audit record could not be saved.

> **Integrity Limitation:** Structural JSONL validation catches accidental corruption and malformed schemas, **not** intentional local tampering. A local file is not cryptographically tamper-proof (no HMAC, digital signature, or hash chain).

---

## 9. Local Demo Using Flagsmith

See [examples/README.md](examples/README.md) for a complete, annotated end-to-end command walkthrough.

1. **Start local Flagsmith**:
   ```bash
   docker compose up -d
   ```
   Wait for Flagsmith to become ready at `http://localhost:8000`, create an organisation, a project (e.g. `ecommerce`), a `Development` environment, and a test feature (e.g. `beta_dashboard`).

2. **Configure `.env`**:
   ```bash
   cp .env.example .env
   # Edit .env with http://localhost:8000, your Management API key, and your project ID
   ```

3. **Select your organisation and project (first-time workflow)**:
   ```bash
   flagguard organisations
   flagguard organisation switch
   flagguard projects
   flagguard project switch
   ```

4. **Verify connectivity and active context**:
   ```bash
   flagguard doctor
   ```

5. **Discover environments and flags**:
   ```bash
   flagguard environments
   flagguard flags
   flagguard get Development beta_dashboard
   ```

5. **Change a Development feature**:
   ```bash
   flagguard enable Development beta_dashboard
   flagguard get Development beta_dashboard
   ```

6. **View audit history and roll back**:
   ```bash
   flagguard audit --environment Development --feature beta_dashboard
   flagguard rollback <AUDIT_EVENT_ID>
   flagguard get Development beta_dashboard
   ```

---

## 10. License

FlagGuard is released under the MIT License. See [LICENSE](LICENSE) for details.