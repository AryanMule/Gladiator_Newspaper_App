# Database Handbook — `cleaned_data/newspaper.db`

A practical handbook for anyone building the **Innovative Newspaper by Role** web app (React + Vite on top of SQLite). Every number in this document was verified read-only against `file:cleaned_data/newspaper.db?mode=ro`.

---

## 1. Overview

### Key Terms (Plain Language)
- **Sprint**: A fixed-length iteration (typically 2 weeks) in which a team plans and delivers work.
- **Story point (SP)**: A relative estimate of effort/complexity assigned to a work item. Not all item types receive SP.
- **Burndown**: A daily chart showing remaining story points (`sp_remaining`) or hours (`hours_remaining`) in a sprint.
- **Cycle time**: Elapsed time from when work starts (or a PR opens) until it completes (or merges).
- **Breakdown**: In `copilot_cost`, the grouping level at which the exact same total spend is reported (e.g., by `date`, `sprint`, or `team_sprint`).

### Source Files in `cleaned_data/`
| File | Description |
|---|---|
| `Project_data_cleaned.xlsx` | **15 sheets** (all 15 populated): `Project Data`, `Work Item Dependencies`, `Sprint Dates`, `Team-Org Map`, `Committed_Points`, `Sprint_Stability`, `Sprint_Stability_Events`, `Burndown_Data`, `Process Adherence`, `Backlog Data`, `Delivery_Performance`, `Tokens_Copilot`, `Capacity (Sprints 22-24)` (408 rows), `Days Off (Sprints 22-24)` (80 rows), `Flow (Sprints 22-24)`. |
| `github_pull_requests.json` | 99 pull requests with nested reviewers and linked work items. |
| `github_commits_by_sprint.json` | Team-to-repo mapping (`team_repos`), sprint-level commits by repo/author, and merged PR activity. |
| `copilot_usage.json` | Sprint code contribution, model usage by sprint, and model usage by day. |
| `copilot_cost.json` | GitHub Copilot billing totals across 6 breakdowns (`date`, `org_sprint`, `sprint`, `sprint_sku`, `team_date`, `team_sprint`). |

### How `cleaned_data/build_cleaned_db.py` Builds the Database
1. Loads `config/settings.yaml` and `config/roles.yaml`, drops any existing `cleaned_data/newspaper.db`, and creates the schema from `sql/schema.sql`.
2. Inserts `settings` (3 rows) and `role` (5 rows from `config/roles.yaml`).
3. Reads all sheets of `Project_data_cleaned.xlsx`, cleans whitespace/empty values, normalizes `team_key = lower(trim(team_name))`, and auto-adds any team missing from `Team-Org Map` with `organization = 'Unknown'`.
4. Finds the 4 JSON files by stem (`find_input_file`) and loads pull requests, reviewers, PR-to-work-item links, team repos, commits, merged PR activity, Copilot usage, and Copilot cost.
5. Backfills `start_date`/`end_date` on `commit_sprint_repo` and `commit_sprint_author` from `sprint`, and backfills `merged_pr_activity.author_matched_flag` from `commit_sprint_author`.
6. Computes `source_freshness` (9 datasets) and logs the 5 known conflict rules into `load_issue` (51 rows).
7. Applies all views from `sql/views.sql` and verifies every view runs with 0 errors.

**Totals**: **33 tables** and **31 views**.

**Rebuild command**:
```powershell
.\.venv\Scripts\python.exe cleaned_data/build_cleaned_db.py
```

**Lineage columns**: Every loaded table carries `source_file`, `source_sheet`, and `source_row` so any number displayed in the app can be traced back to its exact source row.

---

## 2. Data Dictionary

### Work Items and Flow
| Table | Purpose | Rows | Key Columns | Joins |
|---|---|---:|---|---|
| `work_item` | All Jira/Azure DevOps work items | 1,670 | `id` (PK), `team_key`, `current_sprint`, `original_sprint`, `status_group`, `sp`, `parent_id` | `team.team_key`, self `parent_id` |
| `work_item_dependency` | Predecessor/successor links | 40 | `work_item_id`, `related_work_item_id`, `relation_type` | `work_item.id` (both) |
| `flow` | Per-item time spent in each state per sprint | 1,070 | `id` (PK), `work_item_id`, `sprint_name`, `team_key`, `*_hrs`, `total_cycle_time_hrs` | `work_item.id`, `sprint.sprint_name` |
| `flow_state_interval` | State transition intervals | 0 | `flow_id`, `work_item_id`, `state`, `entered_at`, `exited_at` | `flow.id` |

### Sprints and Planning
| Table | Purpose | Rows | Key Columns | Joins |
|---|---|---:|---|---|
| `sprint` | Sprint calendar (Sprints 22–25) | 130 | `id` (PK), `team_key`, `sprint_name`, `start_date`, `end_date`, `is_current` | `team.team_key` |
| `committed_points` | Committed vs. completed SP per team/sprint | 101 | `team_key`, `sprint_name`, `committed_points`, `completed_points`, `capacity_points`, `has_data` | `team.team_key`, `sprint.sprint_name` |
| `sprint_stability` | Scope change stability per team/sprint | 101 | `team_key`, `sprint_name`, `day1_committed_sp`, `abs_delta_sp`, `stability_pct`, `has_data` | `team.team_key`, `sprint.sprint_name` |
| `stability_event` | Individual scope change events | 233 | `team_key`, `sprint_name`, `event_type`, `item_id`, `old_sp`, `new_sp`, `abs_delta_sp` | `team.team_key`, `work_item.id` |
| `burndown` | Daily remaining SP and hours | 572 | `team_key`, `sprint_name`, `day_date`, `sp_remaining`, `hours_remaining` | `team.team_key` |
| `backlog_snapshot` | Team-level backlog health snapshot | 38 | `team_key`, `total_sp`, `remain_sp`, `refined_sp`, `tech_debt_sp`, `avg_velocity` | `team.team_key` |
| `capacity` | Daily capacity by person/activity | 408 | `team_key`, `sprint_name`, `person_name`, `capacity_per_day` | `team.team_key` |
| `day_off` | Team and person holidays | 80 | `team_key`, `sprint_name`, `person_name`, `scope`, `start_date`, `end_date` | `team.team_key` |

### Quality and Process
| Table | Purpose | Rows | Key Columns | Joins |
|---|---|---:|---|---|
| `process_adherence` | Rule violations per team/sprint/parameter | 970 | `team_key`, `sprint_name`, `parameter`, `violation_count`, `total_applicable`, `violation_pct` | `team.team_key` |
| `adherence_violation` | Individual violating items | 0 | `adherence_id`, `work_item_id`, `parameter` | `process_adherence.id` |
| `delivery_performance` | Multi-sprint delivery health metrics | 156 | `dataset`, `team_key`, `metric_x`, `metric_y`, `label_x`, `label_y` | `team.team_key` |

### GitHub
| Table | Purpose | Rows | Key Columns | Joins |
|---|---|---:|---|---|
| `team_repo` | Mapping from team to GitHub repo | 7 | `team_key`, `team_name`, `repo` | `team.team_key`, `repo` |
| `pull_request` | Pull request metadata and cycle times | 99 | `id` (PK), `team_key`, `repo`, `pr_number`, `is_merged`, `cycle_time_hrs`, `flag_*` | `team.team_key` |
| `pr_reviewer` | Reviewers on each PR | 243 | `pull_request_id`, `reviewer_login`, `is_bot`, `matched_person_flag` | `pull_request.id` |
| `pr_work_item` | Links between PRs and work items | 7 | `pull_request_id`, `work_item_id`, `work_item_missing_flag` | `pull_request.id`, `work_item.id` |
| `commit_sprint_repo` | Commit totals per sprint and repo | 35 | `sprint_name`, `start_date`, `end_date`, `repo`, `commits`, `additions`, `deletions` | `team_repo.repo`, `sprint.sprint_name` |
| `commit_sprint_author` | Commit totals per sprint and author | 53 | `sprint_name`, `start_date`, `end_date`, `author`, `author_matched_flag`, `commits` | `sprint.sprint_name` |
| `merged_pr_activity` | Merged PR line activity by sprint/day | 185 | `sprint_name`, `day_date`, `repo`, `pr_number`, `author`, `author_matched_flag`, `additions` | `team_repo.repo`, `commit_sprint_author` |

### Copilot
| Table | Purpose | Rows | Key Columns | Joins |
|---|---|---:|---|---|
| `copilot_contribution_sprint` | % of lines added by Copilot per sprint | 3 | `sprint_name`, `copilot_contribution_pct`, `adjusted_copilot_contribution_pct` | `sprint.sprint_name` |
| `copilot_model_sprint` | Model generations/interactions per sprint | 48 | `sprint_name`, `model`, `code_generations`, `interactions` | `sprint.sprint_name` |
| `copilot_model_day` | Daily model generations/interactions | 267 | `day_date`, `sprint_name`, `model`, `code_generations`, `interactions` | `sprint.sprint_name` |
| `copilot_developer_day` | Daily token/line usage per developer | 1,239 | `day_date`, `developer`, `developer_matched_flag`, `tokens`, `repo` | `team_repo.repo` |
| `copilot_cost` | Billing data across 6 breakdowns | 177 | `breakdown`, `day_date`, `sprint_name`, `team_group`, `sku`, `gross_usd`, `net_usd` | **Always use `v_cost_*` views** |

### Config and Meta
| Table | Purpose | Rows | Key Columns | Joins |
|---|---|---:|---|---|
| `settings` | App anchor date, week start, default team | 3 | `key` (PK), `value`, `description` | Used by `v_week_window` & `v_agile_team_*` |
| `team` | Canonical team directory | 46 | `team_key` (PK), `team_name`, `project`, `organization`, `in_team_org_map` | Core hub |
| `role` | Role definitions from `config/roles.yaml` | 5 | `role_id` (PK), `display_name`, `description` | Reference |
| `persona_metric` | Role-to-metric matrix | 0 | `section`, `metric`, 8 role flags | Reference |
| `source_freshness` | Latest/earliest dates per dataset | 9 | `dataset` (PK), `grain`, `earliest_date`, `latest_date`, `row_count` | Used by `v_source_freshness` |
| `load_issue` | Logged data conflicts & unmapped entities | 51 | `severity`, `rule`, `entity_id`, `message` | Audit log |

### Simple ER Overview
- **`team.team_key`** connects to `work_item`, `sprint`, `team_repo`, `committed_points`, `sprint_stability`, `stability_event`, `burndown`, `process_adherence`, `backlog_snapshot`, `delivery_performance`, and `pull_request`.
- **`work_item.id`** connects to `work_item_dependency` (`work_item_id`, `related_work_item_id`), `flow`, `pr_work_item`, and `stability_event` (`item_id`).
- **`sprint.sprint_name`** links sprint-grain metrics (`committed_points`, `sprint_stability`, `commit_sprint_repo`, `copilot_cost`) to calendar dates (`start_date`, `end_date`).
- **`team_repo.repo`** links `commit_sprint_repo`, `copilot_developer_day`, and `merged_pr_activity` to teams.

---

## 3. Source File Issues and How We Handled Them

### A. Copilot Cost (6 Overlapping Breakdowns)
- **Problem**: All 6 breakdowns (`date`, `org_sprint`, `sprint`, `sprint_sku`, `team_date`, `team_sprint`) are stored in the same `copilot_cost` table, and each sums to **$79,105.14 gross / $59,104.60 net**. Summing without a filter gives **6x** the real cost.
- **Where**: `copilot_cost`.
- **Why it matters**: Executive cost charts will be drastically overstated if unfiltered.
- **How we handled it**: Created single-breakdown views `v_cost_daily` (`date`), `v_cost_sprint` (`sprint`), and `v_cost_team_sprint` (`team_sprint`). Existing views `v_devops_copilot_cost` and `v_cxo_copilot_cost` already filter by `breakdown`.
- **What the app must do**: **Never query `copilot_cost` directly.** Always use `v_cost_daily`, `v_cost_sprint`, or `v_cost_team_sprint`.
```sql
SELECT ROUND(SUM(gross_usd), 2) AS gross, ROUND(SUM(net_usd), 2) AS net FROM v_cost_daily;
-- Returns: 79105.14, 59104.6
```

### B. Cost Cannot Be Split by Individual Team
- **Problem**: `team_group` holds combined labels like `"InsightHub, QuickLedger"`, `"MosaicHub"`, and `"(unmapped)"` (39 rows), not individual team names.
- **Where**: `copilot_cost.team_group`.
- **Why it matters**: Joining `team_group` directly to `team.team_name` will drop or misattribute spend.
- **How we handled it**: Preserved raw `team_group` values without guessing team splits.
- **What the app must do**: Display `team_group` as reported and label `(unmapped)` explicitly.

### C. NULL Story Points on 725 Work Items
- **Problem**: 725 of 1,670 work items have `sp IS NULL` (Epics, Features, Tasks, and some Stories).
- **Where**: `work_item.sp`.
- **Why it matters**: Treating `NULL` as `0` skews averages and hides unestimated items.
- **How we handled it**: Stored `NULL` instead of `0`.
- **What the app must do**: Always report item counts and SP sums separately; never coalesce `NULL` to `0` for averages.

### D. Sprint Name Mismatch
- **Problem**: `work_item.current_sprint` contains `'Prodify'` (15 rows) and `'Sprint 21'` (1 row), which do not exist in `sprint` (`Sprint 22`–`Sprint 25`). `original_sprint` has 597 `NULL`s plus `Prodify` (171) and Sprints 15, 18, 19, 20, 21.
- **Where**: `work_item.current_sprint`, `work_item.original_sprint`.
- **Why it matters**: Joins to `sprint` will drop those 16 items if unfiltered.
- **How we handled it**: Added `v_work_item_sprint` with `valid_sprint` (`NULL` for those 16 rows). Updated `v_scrum_master_sprint_items`, `v_product_manager_due_next_week`, and `v_agile_team_work_items` to select from `v_work_item_sprint` and expose `valid_sprint` alongside `current_sprint`.
- **What the app must do**: Show a **"No sprint"** badge when `valid_sprint IS NULL`; never drop those items from lists.

### E. Missing Parent Work Items
- **Problem**: 207 work items have `parent_missing_flag = 1`.
- **Where**: `work_item.parent_id`, `work_item.parent_missing_flag`.
- **Why it matters**: Breadcrumb/hierarchy views would break or silently drop items.
- **How we handled it**: Kept all 207 items and flagged them.
- **What the app must do**: Display **"Parent not in extract"** and keep the item visible.

### F. Disagreeing Sources & Orphaned Event Items
- **Problem**: 6 `committed_points` rows have `disagrees_with_work_items_flag = 1`, 13 `sprint_stability` rows have `disagrees_with_events_flag = 1`, and 3 `stability_event.item_id` values are not in `work_item`.
- **Where**: `committed_points`, `sprint_stability`, `stability_event`.
- **Why it matters**: Stakeholders need transparency when two source systems disagree.
- **How we handled it**: Preserved primary values and logged all 22 rows as `warning` in `load_issue`.
- **What the app must do**: Show the primary value with a **"Source mismatch"** badge; never silently overwrite.

### G. Unmapped Teams and Repos
- **Problem**: 11 teams have `organization = 'Unknown'` (`in_team_org_map = 0`). Only 7 repos exist in `team_repo`, and **18 of the 20** distinct repos in `commit_sprint_repo` have no team mapping.
- **Where**: `team`, `team_repo`, `commit_sprint_repo`.
- **Why it matters**: Org-level and team-level rollups can leave activity unattributed.
- **How we handled it**: Logged 11 `team_unmapped_org` and 18 `repo_not_mapped_to_team` entries (`info`) in `load_issue`.
- **What the app must do**: Group unmapped entries as **"Unassigned"**; never guess a team or org.

### H. Unmatched People
- **Problem**: 656 `copilot_developer_day` rows have `developer_matched_flag = 0`, 13 `commit_sprint_author` rows have `author_matched_flag = 0`, and `copilot_developer_day` has no `team` column.
- **Where**: `copilot_developer_day`, `commit_sprint_author`.
- **Why it matters**: Per-developer attribution to teams is incomplete.
- **How we handled it**: Preserved flags honestly.
- **What the app must do**: Show team attribution only via `team_repo` joins where available, and keep unmatched counts visible.

### I. Empty / Unloaded Tables
- **Problem**: `adherence_violation`, `flow_state_interval`, and `persona_metric` are empty (0 rows). (`capacity` and `day_off` are now populated with 408 and 80 rows respectively from `Capacity_Prodify_Sprint 22–24`.)
- **Where**: `adherence_violation`, `flow_state_interval`, `persona_metric`.
- **Why it matters**: No views depend on these 3 tables, so all 31 views are populated and unaffected.
- **How we handled it**: Kept tables intact in `sql/schema.sql` for future reloads.
- **What the app must do**: Continue using summary tables (`process_adherence`, `flow`) and `role` (from `config/roles.yaml`).

### J. Process Adherence NULL Percentages
- **Problem**: 511 of 970 `process_adherence` rows have `total_applicable = 0`, so `violation_pct` is `NULL`.
- **Where**: `process_adherence`.
- **Why it matters**: Showing `0%` implies perfect compliance when there was nothing to measure.
- **How we handled it**: Stored `NULL` for `violation_pct` when `total_applicable = 0`.
- **What the app must do**: Show **"N/A"** (never `0%`). For rollups, compute `SUM(violation_count) * 100.0 / SUM(total_applicable)` — never average percentages.

### K. `committed_points` & `sprint_stability` Quirks
- **Problem**: `committed_points` has 34 rows with `has_data = 0`, 15 rows where `completed_points > committed_points` (mid-sprint scope additions), and 45 rows with `capacity_points = 0`. `sprint_stability` has **41 rows** with `has_data = 0` (see Discrepancies).
- **Where**: `committed_points`, `sprint_stability`.
- **Why it matters**: Completion rates can legitimately exceed 100%, and `has_data = 0` should not look like 0 SP delivered.
- **How we handled it**: Preserved all rows with `has_data` flags.
- **What the app must do**: Filter to `has_data = 1` for averages, and show "No data" when `has_data = 0`.

### L. Burndown Coverage
- **Problem**: Sprint 24 has only 6 days of burndown data (`2026-12-16` to `2026-12-23`). `hours_remaining` is `0` or `NULL` on **513 of 572** rows.
- **Where**: `burndown`.
- **Why it matters**: Hour-based burndown charts look flat/empty.
- **How we handled it**: Loaded all 572 rows cleanly with uniform dates.
- **What the app must do**: Default burndown charts to `sp_remaining` and note the partial Sprint 24 window.

### M. Copilot Outlier in Sprint 23
- **Problem**: One PR in Sprint 23 (`is_outlier_gt_500k = 1`, ~2.4M lines) heavily skews raw Copilot contribution (`2.2%`).
- **Where**: `copilot_contribution_sprint`, `merged_pr_activity`.
- **Why it matters**: Using the raw percentage hides actual AI coding share.
- **How we handled it**: Both raw (`2.2%`) and adjusted (`26.45%`) values are stored.
- **What the app must do**: Display `adjusted_copilot_contribution_pct` (`26.45%`) with a footnote explaining the excluded outlier.

### N. GitHub PR Coverage
- **Problem**: `pull_request` only covers **QuickLedger** (61 PRs, `mobile-app`) and **MosaicHub** (38 PRs, `admin-console`). Only **7 PRs** link to work items. 14 PRs are unmerged (`cycle_time_hrs IS NULL`). 142 of 243 reviewers are bots; 101 humans have `matched_person_flag = 1`. Flags: 24 large, 18 self-merged, 3 merged without approval, 2 created before window.
- **Where**: `pull_request`, `pr_reviewer`, `pr_work_item`.
- **Why it matters**: Showing PR metrics for other teams would falsely imply zero PRs.
- **How we handled it**: Preserved all flags and `NULL` cycle times.
- **What the app must do**: Exclude unmerged PRs from cycle-time averages (never treat `NULL` as `0`) and filter out `is_bot = 1` for human reviewer stats.

### O. Commits Coverage
- **Problem**: MosaicHub's repo `admin-console` has **0 commits**, so `v_devops_commits_by_sprint` is empty for MosaicHub. Of the 7 mapped repos in `team_repo`, only `mobile-app` (QuickLedger, **51 commits**) and `customer-portal` (InsightHub, **1 commit**) have commits. Total commits per sprint: Sprint 22 = **66**, Sprint 23 = **71**, Sprint 24 = **48** (total 185).
- **Where**: `commit_sprint_repo`, `v_devops_commits_by_sprint`.
- **Why it matters**: DevOps views defaulted to MosaicHub show an empty commits chart.
- **How we handled it**: Mapped repos remain intact; unmapped repos are logged in `load_issue`.
- **What the app must do**: Consider **QuickLedger** as the default DevOps team or show an all-teams selector.

### P. Flow Multi-Sprint Items
- **Problem**: The same `work_item_id` can appear in multiple sprints in `flow`, and **232 rows** have `team_name != source_team`.
- **Where**: `flow`.
- **Why it matters**: Assuming `work_item_id` is unique will cause duplicate-key errors in UI tables.
- **How we handled it**: `flow` uses `id INTEGER PRIMARY KEY AUTOINCREMENT` (no unique constraint on `work_item_id`). All `*_hrs` columns sum to `total_cycle_time_hrs`.
- **What the app must do**: Key React list rows on `flow.id`, not `work_item_id`.

### Q. Role Definitions
- **Problem**: There is no `Role_Definitions` sheet in `Project_data_cleaned.xlsx`.
- **Where**: `role`.
- **Why it matters**: Role navigation needs canonical role names.
- **How we handled it**: Loaded all 5 roles directly from `config/roles.yaml`.
- **What the app must do**: Read role metadata from `role`.

### R. Time Coverage
- **Problem**: `work_item.created_date` runs `2026-06-11` to `2026-12-23`, but `completed_date` only spans `2026-11-18` to `2026-12-23`. `copilot_developer_day` runs `2026-11-18` to `2026-12-22`; `v_cost_daily` runs `2026-11-18` to `2026-12-23`.
- **Where**: `settings.as_of_date`, `source_freshness`.
- **Why it matters**: Empty future/older periods should not look like zero activity.
- **How we handled it**: Populated `source_freshness` and `v_source_freshness`.
- **What the app must do**: Read `as_of_date` from `settings` and display freshness status from `v_source_freshness`.

---

## 4. Bugs Fixed in `cleaned_data/build_cleaned_db.py`

| # | Fix | Before | After |
|---|---|---|---|
| 1 | Input file lookup by stem | Hardcoded exact filenames | `find_input_file(stem)` matches `{stem}.json` or `{stem}*.json` (e.g., `name 2.json`) and logs the chosen file |
| 2 | PR reviewer match flag | Read only `matched_person_flag` (`0` matched) | Falls back to `matched_person` (**101** human reviewers matched) |
| 3 | Commit sprint dates | `start_date`/`end_date` were `NULL` on `commit_sprint_repo` and `commit_sprint_author` | Backfilled from `sprint` (`Sprint 22`: Nov 18–Dec 1, `Sprint 23`: Dec 2–15, `Sprint 24`: Dec 16–29) |
| 4 | Merged PR author flag | Always `0` on `merged_pr_activity` | Backfilled from `commit_sprint_author` (**152 of 185** matched) |
| 5 | Conflict logging | `load_issue` had 0 rows | Logged 5 rules totaling **51 rows** (`6 + 13 + 3 + 18 + 11`) |
| 6 | Role table | Empty (0 rows) | Populated **5 roles** from `config/roles.yaml` |
| 7 | Safe views | No standalone cost/valid-sprint views | Added `v_cost_daily`, `v_cost_sprint`, `v_cost_team_sprint`, and `v_work_item_sprint`; updated 3 work-item views to expose `valid_sprint` |

---

## 5. Rules for Building the App (Checklist)

### DO
1. Query the **views** (`v_*`) instead of raw tables wherever possible.
2. Always filter `copilot_cost` via `v_cost_daily`, `v_cost_sprint`, or `v_cost_team_sprint`.
3. Keep `NULL` and `0` distinct (`NULL` = missing/not applicable; show **"N/A"** or **"No data"**).
4. Keep every row visible — use badges instead of dropping records.
5. Use consistent badges: **"Source mismatch"**, **"No sprint"**, **"Unassigned"**, **"Parent not in extract"**, **"N/A"**.
6. Display **"No data for this period"** for future/missing windows (e.g., Next week's actuals).
7. Expose lineage (`source_file`, `source_sheet`, `source_row`) in tooltips or detail drawers.

### DON'T
1. Never `SUM(gross_usd)` directly on `copilot_cost`.
2. Never average `process_adherence.violation_pct`; compute `SUM(violation_count) / SUM(total_applicable)`.
3. Never treat `NULL` story points or `NULL` PR `cycle_time_hrs` as `0`.
4. Never invent missing numbers for empty tables (`capacity`, `day_off`).
5. Never key React rows on `flow.work_item_id` (use `flow.id`).

---

## 6. Past / Current / Next Weeks

`v_week_window` computes Monday–Sunday windows from `settings.as_of_date` (`2026-12-23`):

| Edition | Dates | Items Completed | PRs Merged | Copilot Gross Cost |
|---|---|---:|---:|---:|
| **Past** | `2026-12-14` → `2026-12-20` | 262 | 25 | $14,032.33 |
| **Current** | `2026-12-21` → `2026-12-27` | 171 | 11 | $7,415.39 |
| **Next** | `2026-12-28` → `2027-01-03` | 0 *(No data)* | 0 *(No data)* | $0.00 *(No data)* |

**Forward-looking Next Week data**:
- **59 open items** have `target_date` in `2026-12-28`..`2027-01-03`: **43 `in_progress` + 16 `not_started`** (65 total if you include the 6 already `done`).
- `v_scrum_master_sprint_items` (`Next`) and `v_product_manager_due_next_week` both return those **59** open items.
- **Sprint 25** runs `2026-12-30` → `2027-01-12`.

---

## 7. Role Guide

### Default Team Comparison
| Team | Work Items | PRs | Mapped Commits |
|---|---:|---:|---:|
| **MosaicHub** *(default in `config/roles.yaml`)* | 142 | 38 | 0 |
| **QuickLedger** *(recommended for DevOps)* | 61 | 61 | 51 |

### Views by Role (Row Counts for `MosaicHub`)
| Role | View | Rows | Notes |
|---|---|---:|---|
| **DevOps** | `v_devops_prs` | 16 | PR events |
| | `v_devops_pr_times` | 15 | Merged PR cycle times |
| | `v_devops_commits_by_sprint` | 0 | **Empty for MosaicHub** (`admin-console` has 0 commits) |
| | `v_devops_flow_time` | 110 | Cycle time by state |
| | `v_devops_copilot_usage` | 71 | Daily model usage |
| | `v_devops_copilot_cost` | 10 | Daily cost (`breakdown='date'`) |
| **CXO** | `v_cxo_committed_vs_completed` | 4 | Sprint delivery |
| | `v_cxo_delivery_health` | 4 | Delivery performance snapshot |
| | `v_cxo_backlog` | 1 | Backlog snapshot |
| | `v_cxo_copilot_cost` | 12 | Cost by team/sprint (`breakdown='team_sprint'`) |
| **Scrum Master** | `v_scrum_master_sprint_items` | 28 | Completed/planned items |
| | `v_scrum_master_burndown` | 8 | Daily burndown |
| | `v_scrum_master_stability` | 4 | Scope stability |
| | `v_scrum_master_capacity` | 32 | Daily capacity by person/activity (524 total) |
| | `v_scrum_master_process_adherence` | 40 | Process violations |
| **Product Manager** | `v_product_manager_features_vs_target` | 21 | Features/stories vs target date |
| | `v_product_manager_releases` | 9 | Release items |
| | `v_product_manager_backlog_health` | 1 | Backlog health |
| | `v_product_manager_dependencies` | 40 | Item dependencies |
| | `v_product_manager_due_next_week` | 1 | Open items due next week |
| **Agile Team** | `v_agile_team_work_items` | 114 | Work items (includes `valid_sprint`) |
| | `v_agile_team_burndown` | 8 | Daily burndown |
| | `v_agile_team_capacity` | 32 | Daily capacity by person/activity |
| | `v_agile_team_prs` | 16 | Team PRs |
| | `v_agile_team_copilot_usage` | 12 | Team Copilot usage |

---

## 8. Known Limitations (Expected WARNs from `readiness_check.py`)

Final verdict: **`READY FOR WEBAPP`** (**0 FAIL**, **0 NEW WARN**).

Expected warnings:
- `load_issue.source_row` is `NULL` on 18 aggregate `repo_not_mapped_to_team` rows.
- Empty tables: `adherence_violation`, `flow_state_interval`, `persona_metric`.
- `work_item.parent_missing_flag = 1`: **207**
- `stability_event.item_id` not in `work_item`: **3**
- `team.organization = 'Unknown'`: **11**
- `commit_sprint_repo` repos not in `team_repo`: **18**
- `copilot_developer_day.developer_matched_flag = 0`: **656**

Re-run anytime:
```powershell
.\.venv\Scripts\python.exe cleaned_data/readiness_check.py
```

---

## 9. Discrepancies Found While Verifying

| Item | Prompt Said | Verified DB Value |
|---|---|---|
| `Project_data_cleaned.xlsx` sheet count | 14 sheets | **15 sheets** (13 populated + 2 header-only) |
| `sprint_stability` where `has_data = 0` | 60 rows | **41 rows** |
| Mapped vs. unmapped commit repos | "only 7 of 20 repos map; other 18 have no team" | `team_repo` has **7** mapped repos; `commit_sprint_repo` has **20** distinct repos, of which **18** are not in `team_repo` (only `mobile-app` and `customer-portal` appear in both) |

---

## 10. Quick Reference (One-Page Cheat Sheet)

### Top 15 Gotchas
1. Never sum `copilot_cost` without a `breakdown` filter (6x overcount).
2. `cost.team_group` is not a clean team name (`39` rows are `(unmapped)`).
3. `725` work items have `NULL` SP — don't treat as `0`.
4. `16` items have `valid_sprint IS NULL` (`Prodify`, `Sprint 21`) — keep them visible.
5. `207` items are missing their parent in the extract.
6. `6` `committed_points` and `13` `sprint_stability` rows disagree with event/item totals.
7. `11` teams have `organization = 'Unknown'`.
8. `18` repos in `commit_sprint_repo` have no team mapping.
9. `capacity` and `day_off` are empty (use `committed_points.capacity_points`).
10. `511` `process_adherence` rows have `NULL` `violation_pct` (`N/A`, not `0%`).
11. `burndown.hours_remaining` is 0/NULL on `513/572` rows — use `sp_remaining`.
12. Use `adjusted_copilot_contribution_pct` (`26.45%`) for Sprint 23, not raw `2.2%`.
13. `pull_request` only covers QuickLedger & MosaicHub; `14` unmerged PRs have `NULL` cycle time.
14. `flow.work_item_id` is NOT unique — key UI rows on `flow.id`.
15. Next week (`2026-12-28`..`2027-01-03`) has no actuals — show "No data".

### 10 Most Useful Views
| View | Description |
|---|---|
| `v_week_window` | Dynamic Past / Current / Next week date ranges from `settings.as_of_date`. |
| `v_source_freshness` | Freshness status per dataset and week edition. |
| `v_cost_daily` | Single-breakdown daily Copilot cost ($79,105.14 gross). |
| `v_cost_sprint` | Single-breakdown sprint Copilot cost. |
| `v_work_item_sprint` | `work_item` plus `valid_sprint` (`NULL` for `Prodify`/`Sprint 21`). |
| `v_scrum_master_sprint_items` | Completed items (Past/Current) and planned open items (Next). |
| `v_product_manager_due_next_week` | 59 open items with `target_date` next week. |
| `v_cxo_committed_vs_completed` | Committed vs. completed SP per team/sprint with org. |
| `v_devops_prs` | PR events (opened, merged, pending) with quality flags. |
| `v_agile_team_work_items` | Default agile team (`MosaicHub`) work items with `valid_sprint`. |
