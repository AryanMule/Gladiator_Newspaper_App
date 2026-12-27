# Innovative Newspaper by Role — Shared Data Layer

React and FastAPI newspaper application backed by a shared, read-only SQLite data layer (`cleaned_data/newspaper.db`). It supports **5 roles**: **CXO**, **Product Manager**, **DevOps**, **Scrum Master**, and **Agile Team**.

## Repository Structure
- `cleaned_data/` — Cleaned source files (`Project_data_cleaned.xlsx` with all 15 sheets populated + 4 JSON files), `build_cleaned_db.py`, `readiness_check.py`, and generated `newspaper.db`
- `sql/` — `schema.sql` (33 tables) and `views.sql` (31 analytical & role-specific views)
- `config/` — `settings.yaml` (`as_of_date`, `week_start`, `agile_team_default`) and `roles.yaml` (5 role definitions)
- `docs/` — [DATABASE_NOTES.md](docs/DATABASE_NOTES.md)

## Data Summary
- **33 tables** (30 populated; `adherence_violation`, `flow_state_interval`, and `persona_metric` are unused optional placeholders)
- **31 views** (0 empty, 0 errors)
- `capacity` (**408** rows) and `day_off` (**80** rows) are populated for Sprints 22–24
- **QuickLedger**: 61 PRs (`mobile-app`) and 51 mapped commits
- **MosaicHub**: 38 PRs (`admin-console`) and 0 mapped commits
- For all known data limitations, conflicts, and cost-breakdown rules, see [docs/DATABASE_NOTES.md](docs/DATABASE_NOTES.md).

## Build & Verify Instructions

The commands below rebuild the shared newspaper database. They are for data-layer maintenance. To run the application, use the instructions under **Local reader and demo accounts**.

### Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python cleaned_data/build_cleaned_db.py
python cleaned_data/readiness_check.py
```

### Windows (PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\.venv\Scripts\python.exe cleaned_data/build_cleaned_db.py
.\.venv\Scripts\python.exe cleaned_data/readiness_check.py
```

## Data access rules

- The full seed contains **50 accounts**. Four fixed users have all-team access and 46 Agile Team users each have one assignment. Only the seed tooling handles password entry and writes bcrypt verifiers. Keep passwords, hashes and cookies out of diagnostics. The seed file remains tracked. The local auth database, environment files and Python caches are ignored.
- The case-sensitive default in `auth.db` is `mosaichub`. The display name is MosaicHub. For an existing Phase 1 database with the old display name, run `python scripts/migrate_default_team.py` once. It only updates that legacy value in `app_config`. Ordinary seeding rejects an unknown or incorrectly cased default and rolls back the import.
- Open `cleaned_data/newspaper.db` with SQLite `mode=ro`. Never update settings or change `sql/views.sql` for application requests. Use views for reporting. Cost queries may use only `v_cost_daily`, `v_cost_sprint` or `v_cost_team_sprint`, with one breakdown per total.
- The team directory and offline seed scripts can read the `team` catalogue. Match trimmed, case-insensitive display names to exactly one key. Missing or ambiguous names fail explicitly. API team parameters use the exact key.
- The only reporting exceptions are the ten named copies in `backend/app/sql/team_scoped/`. They bind `:team_key` and use request-specific Monday–Sunday windows. Run `python -m pytest tests/test_scoped.py` to compare all columns and row multiplicities against MosaicHub in the original views at 2026-12-23. Stop if parity fails.
- The login cookie contains a signed JWT with subject, role and expiry. Every request checks the active user and current assignment in auth.db. A role change requires fresh login. The API chooses the role. Scrum Master can select an existing team. Agile Team is locked to its assignment. Other fixed roles use organization-wide reporting.
- Source requests use the role's allowlist and the same scoped queries. Each source ID is the original `source_row` within the named view. Use the same `as_of` and team selection when following links. Another team's record returns 404. HTML exports use the filtered paper. Freshness exposes dataset dates only, with no issue text.
- Team-level Copilot usage requires a repository mapping. Commit coverage uses the mapped team in `v_devops_commits_by_sprint`. Never substitute organization totals for missing data. Missing metrics have a null value and “No data for this period”. Unmapped team data shows “No team-level data”. Partial or stale actuals show “Data not updated since <date>”. Sprint totals are contextual and can appear in multiple weeks.
- Coverage is cached by database version, team and as-of date. Overall coverage is full when all six sources have records, partial when some do and none otherwise. Daily burndown and Copilot coverage is partial below seven distinct days. Event sources use a work item completion or open target, or a PR opening or merge within the week. Capacity and mapped commits use sprint overlap. The existing DevOps PR and commit views limit historical results to the rows visible in the shared extract's configured windows. Open-work snapshots cannot reconstruct historical states.

## Local reader and demo accounts

Install the Python dependencies with `python3 -m venv .venv`, `source .venv/bin/activate`, then `pip install -r requirements.txt`. From the project root start the API with `.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`. In a second terminal, use a recent Node.js installation (Node 26 was used for this build), then run `cd frontend`, `npm ci` and `npm run dev`. Open [the local reader](http://localhost:5173/login). Vite proxies /api to the loopback API. Keep the Vite root inside frontend.

The demo credential file is `cleaned_data/credentials.txt`. It has 50 accounts and uses CSV format with a `username,password` header. Each demo password follows the pattern `<username>@123`. The file is tracked in Git at the owner's request and retains owner-only local permissions (0600). Anyone who can read the repository can use these demo logins, so do not use this credential set for a public deployment or any real account.

To seed or update `cleaned_data/auth.db`, run `.venv/bin/python scripts/demo_credentials.py` from the project root. The script validates the CSV and requires exactly the 50 usernames in `backend/seed/users_seed.txt`. It checks each password against the existing bcrypt hash and retains a matching hash. For a new or changed password it creates a bcrypt hash with 12 rounds, then uses `scripts/seed_users.py` to synchronize the database. Only hashes go into `auth.db`. Running the command again does not add duplicate users or change roles and team assignments.

To change an existing demo password, edit that user's row in `credentials.txt` and rerun the command. To add a demo account, first add its role and team assignment to the seed roster, then add a matching CSV row. The current demo is intentionally restricted to four fixed users and one account for each of the 46 teams, so changing the account count requires updating the script's expected roster. The script never writes plaintext passwords to the database or terminal.

### GitHub readiness

The demo credentials file is tracked in Git at the owner's request. The local auth database, `backend/.private/` and `backend/.env` remain ignored. The tracked seed contains bcrypt hashes for these demo accounts. A fresh clone needs its own `backend/.env` and can run `.venv/bin/python scripts/demo_credentials.py` to populate `auth.db`. The obsolete encrypted credential file was removed from the current Git index. Earlier commits may still contain its historical copy.
