# Innovative Newspaper by Role — Shared Data Layer

Shared, reproducible SQLite data layer (`cleaned_data/newspaper.db`) for the **Innovative Newspaper by Role** application, supporting **5 roles**: **CXO**, **Product Manager**, **DevOps**, **Scrum Master**, and **Agile Team**.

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
