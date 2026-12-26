"""Build cleaned_data/newspaper.db directly from the cleaned files in cleaned_data/.

Does not modify the original data/ or pipeline/ files.
Run from repo root:
    .\\.venv\\Scripts\\python.exe cleaned_data/build_cleaned_db.py
"""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path
from typing import Any

import openpyxl
import yaml

ROOT = Path(__file__).resolve().parent.parent
CLEANED_DIR = Path(__file__).resolve().parent
DB_PATH = CLEANED_DIR / "newspaper.db"
SCHEMA_SQL = ROOT / "sql" / "schema.sql"
VIEWS_SQL = ROOT / "sql" / "views.sql"
SETTINGS_YAML = ROOT / "config" / "settings.yaml"
ROLES_YAML = ROOT / "config" / "roles.yaml"
EXCEL_FILE = CLEANED_DIR / "Project_data_cleaned.xlsx"


def team_key(name: Any) -> str | None:
    if name is None:
        return None
    s = str(name).strip().lower()
    return s if s else None


def find_input_file(stem: str) -> Path:
    exact = CLEANED_DIR / f"{stem}.json"
    if exact.exists():
        print(f"Using input file: {exact.name}")
        return exact
    matches = sorted(CLEANED_DIR.glob(f"{stem}*.json"))
    if not matches:
        raise FileNotFoundError(f"No file matching {stem}*.json found in {CLEANED_DIR}")
    print(f"Using input file: {matches[0].name}")
    return matches[0]


def clean_val(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, dt.datetime):
        return val.isoformat(sep=" ")
    if isinstance(val, dt.date):
        return val.isoformat()
    if isinstance(val, str):
        s = val.strip()
        return s if s != "" else None
    return val


def as_int(val: Any, default: int | None = None) -> int | None:
    val = clean_val(val)
    if val is None:
        return default
    if isinstance(val, bool):
        return 1 if val else 0
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default


def as_float(val: Any) -> float | None:
    val = clean_val(val)
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def read_sheet(wb: openpyxl.Workbook, sheet_name: str) -> list[tuple[int, dict[str, Any]]]:
    if sheet_name not in wb.sheetnames:
        return []
    ws = wb[sheet_name]
    rows_iter = ws.iter_rows(values_only=True)
    header_row = next(rows_iter, None)
    if not header_row:
        return []
    headers = [str(h).strip() if h is not None else "" for h in header_row]
    out: list[tuple[int, dict[str, Any]]] = []
    for idx, row in enumerate(rows_iter, start=2):
        if row is None or all(c is None or str(c).strip() == "" for c in row):
            continue
        rec = {headers[i]: clean_val(row[i]) for i in range(len(headers)) if headers[i]}
        out.append((idx, rec))
    return out


def insert_rows(conn: sqlite3.Connection, table: str, rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0
    cols = list(rows[0].keys())
    placeholders = ", ".join(["?"] * len(cols))
    col_sql = ", ".join(cols)
    sql = f"INSERT INTO {table} ({col_sql}) VALUES ({placeholders})"
    conn.executemany(sql, [tuple(r.get(c) for c in cols) for r in rows])
    return len(rows)


def main() -> None:
    settings = yaml.safe_load(SETTINGS_YAML.read_text(encoding="utf-8"))
    roles_cfg = yaml.safe_load(ROLES_YAML.read_text(encoding="utf-8"))

    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(str(DB_PATH))
    conn.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))

    issues: list[dict[str, Any]] = []

    # 1. Settings
    settings_rows = [
        {
            "key": "as_of_date",
            "value": str(settings["dates"]["as_of_date"]),
            "description": "Anchor date for dynamic week windows (Past/Current/Next)",
        },
        {
            "key": "week_start",
            "value": str(settings["dates"]["week_start"]),
            "description": "Start day of week",
        },
        {
            "key": "agile_team_default",
            "value": str(roles_cfg.get("default_agile_team", "MosaicHub")),
            "description": "Default team for Agile Team views",
        },
    ]
    insert_rows(conn, "settings", settings_rows)

    # 1b. Roles from config/roles.yaml
    role_rows = []
    for r_idx, (role_id, rcfg) in enumerate((roles_cfg.get("roles") or {}).items()):
        views_list = rcfg.get("views") or []
        role_rows.append(
            {
                "role_id": role_id,
                "display_name": rcfg.get("display_name") or role_id,
                "description": f"Views: {', '.join(views_list)}" if views_list else None,
                "source_file": ROLES_YAML.name,
                "source_sheet": f"roles.{role_id}",
                "source_row": r_idx,
            }
        )
    insert_rows(conn, "role", role_rows)

    # 2. Load Excel sheets
    wb = openpyxl.load_workbook(str(EXCEL_FILE), read_only=True, data_only=True)
    excel_src = EXCEL_FILE.name

    # Team-Org Map
    team_rows: list[dict[str, Any]] = []
    seen_teams: set[str] = set()
    for row_num, r in read_sheet(wb, "Team-Org Map"):
        tk = team_key(r.get("team_name"))
        if not tk or tk in seen_teams:
            continue
        seen_teams.add(tk)
        team_rows.append(
            {
                "team_key": tk,
                "team_name": r["team_name"],
                "project": r.get("project"),
                "organization": r.get("organization") or "Unknown",
                "in_team_org_map": as_int(r.get("in_team_org_map"), 0),
                "source_file": excel_src,
                "source_sheet": "Team-Org Map",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "team", team_rows)

    def ensure_team(name: Any, source_sheet: str, row_num: int) -> str | None:
        tk = team_key(name)
        if not tk:
            return None
        if tk not in seen_teams:
            seen_teams.add(tk)
            conn.execute(
                "INSERT INTO team (team_key, team_name, organization, in_team_org_map, source_file, source_sheet, source_row) "
                "VALUES (?, ?, 'Unknown', 0, ?, ?, ?)",
                (tk, str(name).strip(), excel_src, source_sheet, row_num),
            )
            issues.append(
                {
                    "severity": "info",
                    "rule": "team_discovered_outside_map",
                    "source_file": excel_src,
                    "source_sheet": source_sheet,
                    "source_row": row_num,
                    "entity_id": str(name).strip(),
                    "message": f"Team '{str(name).strip()}' not in Team-Org Map; added with organization='Unknown'.",
                }
            )
        return tk

    # Sprint Dates
    sprint_rows = []
    for row_num, r in read_sheet(wb, "Sprint Dates"):
        tk = ensure_team(r.get("team_name"), "Sprint Dates", row_num)
        sprint_rows.append(
            {
                "alm": r.get("alm"),
                "project": r.get("project"),
                "team_name": r.get("team_name"),
                "team_key": tk,
                "sprint_name": r.get("sprint_name") or "",
                "raw_sprint_name": r.get("sprint_name"),
                "start_date": r.get("start_date"),
                "end_date": r.get("end_date"),
                "is_current": as_int(r.get("is_current"), 0),
                "source_file": excel_src,
                "source_sheet": "Sprint Dates",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "sprint", sprint_rows)

    # Work Items
    wi_rows = []
    wi_ids: set[int] = set()
    for row_num, r in read_sheet(wb, "Project Data"):
        wid = as_int(r.get("id"))
        if wid is None or wid in wi_ids:
            continue
        wi_ids.add(wid)
        tk = ensure_team(r.get("team_name"), "Project Data", row_num)
        wi_rows.append(
            {
                "id": wid,
                "team_name": r.get("team_name"),
                "team_key": tk,
                "original_sprint": r.get("original_sprint"),
                "current_sprint": r.get("current_sprint"),
                "issue_type": r.get("issue_type"),
                "assignee": r.get("assignee"),
                "title": r.get("title"),
                "sp": as_float(r.get("sp")),
                "status": r.get("status"),
                "status_group": r.get("status_group"),
                "created_date": r.get("created_date"),
                "activated_date": r.get("activated_date"),
                "state_changed_date": r.get("state_changed_date"),
                "completed_date": r.get("completed_date"),
                "target_date": r.get("target_date"),
                "parent_id": as_int(r.get("parent_id")),
                "parent_missing_flag": as_int(r.get("parent_missing_flag"), 0),
                "area": r.get("area"),
                "value_area": r.get("value_area"),
                "release": r.get("release"),
                "severity": r.get("severity"),
                "description_present": r.get("description_present"),
                "acceptance_criteria_present": r.get("acceptance_criteria_present"),
                "child_work_items_present": r.get("child_work_items_present"),
                "source_file": excel_src,
                "source_sheet": "Project Data",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "work_item", wi_rows)

    # Work Item Dependencies
    dep_rows = []
    for row_num, r in read_sheet(wb, "Work Item Dependencies"):
        dep_rows.append(
            {
                "work_item_id": as_int(r.get("work_item_id"), 0),
                "related_work_item_id": as_int(r.get("related_work_item_id"), 0),
                "relation_type": r.get("relation_type") or "",
                "related_missing_flag": as_int(r.get("related_missing_flag"), 0),
                "source_file": excel_src,
                "source_sheet": "Work Item Dependencies",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "work_item_dependency", dep_rows)

    # Committed Points
    cp_rows = []
    for row_num, r in read_sheet(wb, "Committed_Points"):
        tk = ensure_team(r.get("team_name"), "Committed_Points", row_num)
        cp_rows.append(
            {
                "alm": r.get("alm"),
                "project": r.get("project"),
                "team_name": r.get("team_name"),
                "team_key": tk,
                "sprint_name": r.get("sprint_name"),
                "committed_points": as_float(r.get("committed_points")),
                "completed_points": as_float(r.get("completed_points")),
                "capacity_points": as_float(r.get("capacity_points")),
                "has_data": as_int(r.get("has_data"), 1),
                "work_item_done_sp": as_float(r.get("work_item_done_sp")),
                "disagrees_with_work_items_flag": as_int(r.get("disagrees_with_work_items_flag"), 0),
                "source_file": excel_src,
                "source_sheet": "Committed_Points",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "committed_points", cp_rows)

    # Sprint Stability
    ss_rows = []
    for row_num, r in read_sheet(wb, "Sprint_Stability"):
        tk = ensure_team(r.get("team_name"), "Sprint_Stability", row_num)
        ss_rows.append(
            {
                "alm": r.get("alm"),
                "project": r.get("project"),
                "team_name": r.get("team_name"),
                "team_key": tk,
                "sprint_name": r.get("sprint_name"),
                "day1_committed_sp": as_float(r.get("day1_committed_sp")),
                "abs_delta_sp": as_float(r.get("abs_delta_sp")),
                "stability_pct": as_float(r.get("stability_pct")),
                "has_data": as_int(r.get("has_data"), 1),
                "events_abs_delta_sp": as_float(r.get("events_abs_delta_sp")),
                "disagrees_with_events_flag": as_int(r.get("disagrees_with_events_flag"), 0),
                "source_file": excel_src,
                "source_sheet": "Sprint_Stability",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "sprint_stability", ss_rows)

    # Sprint Stability Events
    se_rows = []
    for row_num, r in read_sheet(wb, "Sprint_Stability_Events"):
        tk = ensure_team(r.get("team_name"), "Sprint_Stability_Events", row_num)
        se_rows.append(
            {
                "alm": r.get("alm"),
                "project": r.get("project"),
                "team_name": r.get("team_name"),
                "team_key": tk,
                "sprint_name": r.get("sprint_name"),
                "day_index": as_int(r.get("day_index")),
                "event_date": r.get("event_date"),
                "event_type": r.get("event_type"),
                "item_id": as_int(r.get("item_id")),
                "item_type": r.get("item_type"),
                "title": r.get("title"),
                "old_sp": as_float(r.get("old_sp")),
                "new_sp": as_float(r.get("new_sp")),
                "abs_delta_sp": as_float(r.get("abs_delta_sp")),
                "change_pct": as_float(r.get("change_pct")),
                "changed_by": r.get("changed_by"),
                "source_file": excel_src,
                "source_sheet": "Sprint_Stability_Events",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "stability_event", se_rows)

    # Burndown
    bd_rows = []
    for row_num, r in read_sheet(wb, "Burndown_Data"):
        tk = ensure_team(r.get("team_name"), "Burndown_Data", row_num)
        bd_rows.append(
            {
                "alm": r.get("alm"),
                "project": r.get("project"),
                "team_name": r.get("team_name"),
                "team_key": tk,
                "sprint_name": r.get("sprint_name"),
                "day_date": r.get("day_date"),
                "sp_remaining": as_float(r.get("sp_remaining")),
                "hours_remaining": as_float(r.get("hours_remaining")),
                "source_file": excel_src,
                "source_sheet": "Burndown_Data",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "burndown", bd_rows)

    # Process Adherence
    pa_rows = []
    for row_num, r in read_sheet(wb, "Process Adherence"):
        tk = ensure_team(r.get("team_name"), "Process Adherence", row_num)
        pa_rows.append(
            {
                "alm": r.get("alm"),
                "project": r.get("project"),
                "team_name": r.get("team_name"),
                "team_key": tk,
                "sprint_name": r.get("sprint_name"),
                "parameter": r.get("parameter"),
                "violation_count": as_int(r.get("violation_count")),
                "total_applicable": as_int(r.get("total_applicable")),
                "violation_pct": as_float(r.get("violation_pct")),
                "source_file": excel_src,
                "source_sheet": "Process Adherence",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "process_adherence", pa_rows)

    # Backlog Data
    bl_rows = []
    for row_num, r in read_sheet(wb, "Backlog Data"):
        tk = ensure_team(r.get("team_name"), "Backlog Data", row_num)
        bl_rows.append(
            {
                "project": r.get("project"),
                "team_name": r.get("team_name"),
                "team_key": tk,
                "business_sp": as_float(r.get("business_sp")),
                "business_pct": as_float(r.get("business_pct")),
                "technical_sp": as_float(r.get("technical_sp")),
                "technical_pct": as_float(r.get("technical_pct")),
                "total_sp": as_float(r.get("total_sp")),
                "completed_sp": as_float(r.get("completed_sp")),
                "remain_sp": as_float(r.get("remain_sp")),
                "refined_sp": as_float(r.get("refined_sp")),
                "pending_refinement_sp": as_float(r.get("pending_refinement_sp")),
                "avg_velocity": as_float(r.get("avg_velocity")),
                "avg_size": as_float(r.get("avg_size")),
                "tech_debt_sp": as_float(r.get("tech_debt_sp")),
                "sprints_required": as_float(r.get("sprints_required")),
                "source_file": excel_src,
                "source_sheet": "Backlog Data",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "backlog_snapshot", bl_rows)

    # Delivery Performance
    dp_rows = []
    for row_num, r in read_sheet(wb, "Delivery_Performance"):
        tk = ensure_team(r.get("team_name"), "Delivery_Performance", row_num)
        dp_rows.append(
            {
                "dataset": r.get("dataset"),
                "team_name": r.get("team_name"),
                "team_key": tk,
                "project": r.get("project"),
                "metric_x": as_float(r.get("metric_x")),
                "metric_y": as_float(r.get("metric_y")),
                "label_x": r.get("label_x"),
                "label_y": r.get("label_y"),
                "meta_sprints_used": r.get("meta_sprints_used"),
                "source_file": excel_src,
                "source_sheet": "Delivery_Performance",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "delivery_performance", dp_rows)

    # Tokens_Copilot -> copilot_developer_day
    cdd_rows = []
    for row_num, r in read_sheet(wb, "Tokens_Copilot"):
        cdd_rows.append(
            {
                "day_date": r.get("day_date"),
                "developer": r.get("developer"),
                "developer_matched_flag": as_int(r.get("developer_matched_flag"), 0),
                "tokens": as_int(r.get("tokens")),
                "interactions": as_int(r.get("interactions")),
                "lines_added": as_int(r.get("lines_added")),
                "lines_deleted": as_int(r.get("lines_deleted")),
                "repo": r.get("repo"),
                "branch": r.get("branch"),
                "source_file": excel_src,
                "source_sheet": "Tokens_Copilot",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "copilot_developer_day", cdd_rows)

    # Capacity (Sprints 22-24)
    cap_rows = []
    for row_num, r in read_sheet(wb, "Capacity (Sprints 22-24)"):
        tk = ensure_team(r.get("team_name"), "Capacity (Sprints 22-24)", row_num)
        cap_rows.append(
            {
                "project": r.get("project"),
                "team_name": r.get("team_name"),
                "team_key": tk,
                "sprint_name": r.get("sprint_name"),
                "person_name": r.get("person_name"),
                "activity": r.get("activity"),
                "capacity_per_day": as_float(r.get("capacity_per_day")),
                "daily_total_for_person": as_float(r.get("daily_total_for_person")),
                "exceeds_8h_flag": as_int(r.get("exceeds_8h_flag"), 0),
                "source_file": excel_src,
                "source_sheet": "Capacity (Sprints 22-24)",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "capacity", cap_rows)

    # Days Off (Sprints 22-24)
    do_rows = []
    for row_num, r in read_sheet(wb, "Days Off (Sprints 22-24)"):
        tk = ensure_team(r.get("team_name"), "Days Off (Sprints 22-24)", row_num)
        do_rows.append(
            {
                "project": r.get("project"),
                "team_name": r.get("team_name"),
                "team_key": tk,
                "sprint_name": r.get("sprint_name"),
                "person_name": r.get("person_name"),
                "scope": r.get("scope") or "person",
                "start_date": r.get("start_date"),
                "end_date": r.get("end_date"),
                "source_file": excel_src,
                "source_sheet": "Days Off (Sprints 22-24)",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "day_off", do_rows)

    # Flow (Sprints 22-24)
    flow_rows = []
    for row_num, r in read_sheet(wb, "Flow (Sprints 22-24)"):
        tk = ensure_team(r.get("team_name"), "Flow (Sprints 22-24)", row_num)
        flow_rows.append(
            {
                "work_item_id": as_int(r.get("work_item_id")),
                "title": r.get("title"),
                "issue_type": r.get("issue_type"),
                "team_name": r.get("team_name"),
                "team_key": tk,
                "source_team": r.get("source_team"),
                "assignee": r.get("assignee"),
                "current_state": r.get("current_state"),
                "sprint_name": r.get("sprint_name"),
                "new_hrs": as_float(r.get("new_hrs")),
                "refined_hrs": as_float(r.get("refined_hrs")),
                "active_hrs": as_float(r.get("active_hrs")),
                "resolved_hrs": as_float(r.get("resolved_hrs")),
                "reopened_hrs": as_float(r.get("reopened_hrs")),
                "testing_hrs": as_float(r.get("testing_hrs")),
                "closed_hrs": as_float(r.get("closed_hrs")),
                "total_cycle_time_hrs": as_float(r.get("total_cycle_time_hrs")),
                "source_file": excel_src,
                "source_sheet": "Flow (Sprints 22-24)",
                "source_row": row_num,
            }
        )
    insert_rows(conn, "flow", flow_rows)
    wb.close()

    # 3. GitHub Pull Requests
    pr_file = find_input_file("github_pull_requests")
    pr_data = json.loads(pr_file.read_text(encoding="utf-8"))
    pr_src = pr_file.name
    pr_reviewer_rows: list[dict[str, Any]] = []
    pr_wi_rows: list[dict[str, Any]] = []

    for idx, p in enumerate(pr_data.get("prs", [])):
        tk = ensure_team(p.get("team_name"), "prs", idx)
        cur = conn.execute(
            """INSERT INTO pull_request (
                team_name, team_key, repo, pr_number, title, state, is_merged,
                base_branch, source_branch, created_at, review_requested_at,
                first_review_at, approval_at, merged_at, cycle_time_hrs,
                pickup_time_hrs, human_pickup_time_hrs, review_time_hrs,
                additions, deletions, changed_lines, size, review_comments,
                reviewer_count, human_reviewer_count, total_commits,
                rework_commits, rework_rate, author_type, author,
                author_matched_flag, merged_by, flag_large_pr,
                flag_self_merged, flag_merged_no_approval,
                flag_created_before_window, source_file, source_sheet, source_row
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                p.get("team_name"),
                tk,
                p.get("repo"),
                as_int(p.get("pr_number")),
                p.get("title"),
                p.get("state"),
                as_int(p.get("is_merged"), 0),
                p.get("base_branch"),
                p.get("source_branch"),
                p.get("created_at"),
                p.get("review_requested_at"),
                p.get("first_review_at"),
                p.get("approval_at"),
                p.get("merged_at"),
                as_float(p.get("cycle_time_hrs")),
                as_float(p.get("pickup_time_hrs")),
                as_float(p.get("human_pickup_time_hrs")),
                as_float(p.get("review_time_hrs")),
                as_int(p.get("additions")),
                as_int(p.get("deletions")),
                as_int(p.get("changed_lines")),
                p.get("size"),
                as_int(p.get("review_comments")),
                as_int(p.get("reviewer_count")),
                as_int(p.get("human_reviewer_count")),
                as_int(p.get("total_commits")),
                as_int(p.get("rework_commits")),
                as_float(p.get("rework_rate")),
                p.get("author_type"),
                p.get("author"),
                as_int(p.get("author_matched_flag"), 0),
                clean_val(p.get("merged_by")),
                as_int(p.get("flag_large_pr"), 0),
                as_int(p.get("flag_self_merged"), 0),
                as_int(p.get("flag_merged_no_approval"), 0),
                as_int(p.get("flag_created_before_window"), 0),
                pr_src,
                f"prs[{idx}]",
                idx,
            ),
        )
        pr_id = cur.lastrowid

        for r_idx, rev in enumerate(p.get("reviewers") or []):
            if isinstance(rev, dict):
                login = rev.get("reviewer_login") or rev.get("login") or ""
                is_bot = as_int(rev.get("is_bot"), 0)
                matched = as_int(rev.get("matched_person_flag", rev.get("matched_person")), 0)
            else:
                login = str(rev)
                is_bot = 1 if "[bot]" in login.lower() else 0
                matched = 0
            if login:
                pr_reviewer_rows.append(
                    {
                        "pull_request_id": pr_id,
                        "reviewer_login": login,
                        "is_bot": is_bot,
                        "matched_person_flag": matched,
                        "source_file": pr_src,
                        "source_sheet": f"prs[{idx}].reviewers[{r_idx}]",
                        "source_row": r_idx,
                    }
                )

        for w_idx, wid in enumerate(p.get("work_item_ids") or []):
            wid_int = as_int(wid)
            if wid_int is not None:
                pr_wi_rows.append(
                    {
                        "pull_request_id": pr_id,
                        "work_item_id": wid_int,
                        "work_item_missing_flag": 0 if wid_int in wi_ids else 1,
                        "source_file": pr_src,
                        "source_sheet": f"prs[{idx}].work_item_ids[{w_idx}]",
                        "source_row": w_idx,
                    }
                )

    insert_rows(conn, "pr_reviewer", pr_reviewer_rows)
    insert_rows(conn, "pr_work_item", pr_wi_rows)

    # 4. GitHub Commits by Sprint
    gc_file = find_input_file("github_commits_by_sprint")
    gc_data = json.loads(gc_file.read_text(encoding="utf-8"))
    gc_src = gc_file.name

    tr_rows = []
    for t_idx, (tname, repos) in enumerate((gc_data.get("team_repos") or {}).items()):
        tk = ensure_team(tname, "team_repos", t_idx)
        for r_idx, repo in enumerate(repos or []):
            tr_rows.append(
                {
                    "team_name": tname,
                    "team_key": tk,
                    "repo": str(repo).strip(),
                    "source_file": gc_src,
                    "source_sheet": f"team_repos.{tname}",
                    "source_row": r_idx,
                }
            )
    insert_rows(conn, "team_repo", tr_rows)

    csr_rows, csa_rows, mpa_rows = [], [], []
    for s_idx, sp in enumerate(gc_data.get("sprints") or []):
        sname = sp.get("sprint") or sp.get("sprint_name") or ""
        sdate = sp.get("start_date")
        edate = sp.get("end_date")
        for r_idx, r in enumerate(sp.get("by_repo") or []):
            csr_rows.append(
                {
                    "sprint_name": sname,
                    "start_date": sdate,
                    "end_date": edate,
                    "org": r.get("org"),
                    "repo": r.get("repo") or "",
                    "raw_repo": r.get("raw_repo") or r.get("repo"),
                    "commits": as_int(r.get("commits")),
                    "additions": as_int(r.get("additions")),
                    "deletions": as_int(r.get("deletions")),
                    "source_file": gc_src,
                    "source_sheet": f"sprints[{s_idx}].by_repo",
                    "source_row": r_idx,
                }
            )
        for a_idx, a in enumerate(sp.get("by_author") or []):
            csa_rows.append(
                {
                    "sprint_name": sname,
                    "start_date": sdate,
                    "end_date": edate,
                    "author": a.get("author") or "",
                    "author_matched_flag": as_int(a.get("author_matched_flag"), 0),
                    "commits": as_int(a.get("commits")),
                    "additions": as_int(a.get("additions")),
                    "deletions": as_int(a.get("deletions")),
                    "source_file": gc_src,
                    "source_sheet": f"sprints[{s_idx}].by_author",
                    "source_row": a_idx,
                }
            )
        for m_idx, m in enumerate(sp.get("merged_pr_activity") or []):
            mpa_rows.append(
                {
                    "sprint_name": sname,
                    "day_date": m.get("day_date"),
                    "repo": m.get("repo") or "",
                    "raw_repo": m.get("raw_repo") or m.get("repo"),
                    "pr_number": as_int(m.get("pr_number")),
                    "title": m.get("title"),
                    "author": m.get("author"),
                    "author_matched_flag": as_int(m.get("author_matched_flag"), 0),
                    "additions": as_int(m.get("additions")),
                    "deletions": as_int(m.get("deletions")),
                    "is_outlier_gt_500k": as_int(m.get("is_outlier_gt_500k"), 0),
                    "source_file": gc_src,
                    "source_sheet": f"sprints[{s_idx}].merged_pr_activity",
                    "source_row": m_idx,
                }
            )
    insert_rows(conn, "commit_sprint_repo", csr_rows)
    insert_rows(conn, "commit_sprint_author", csa_rows)
    insert_rows(conn, "merged_pr_activity", mpa_rows)

    # 5. Copilot Usage
    cu_file = find_input_file("copilot_usage")
    cu_data = json.loads(cu_file.read_text(encoding="utf-8"))
    cu_src = cu_file.name

    ccs_rows = []
    for idx, c in enumerate(cu_data.get("copilot_code_contribution_by_sprint") or []):
        ccs_rows.append(
            {
                "sprint_name": c.get("sprint_name") or "",
                "start_date": c.get("start_date"),
                "end_date": c.get("end_date"),
                "lines_added_total": as_int(c.get("lines_added_total")),
                "lines_added_by_copilot": as_int(c.get("lines_added_by_copilot")),
                "copilot_contribution_pct": as_float(c.get("copilot_contribution_pct")),
                "outlier_lines_excluded": as_int(c.get("outlier_lines_excluded"), 0),
                "adjusted_lines_added_total": as_int(c.get("adjusted_lines_added_total")),
                "adjusted_copilot_contribution_pct": as_float(c.get("adjusted_copilot_contribution_pct")),
                "adjustment_note": c.get("adjustment_note"),
                "source_file": cu_src,
                "source_sheet": "copilot_code_contribution_by_sprint",
                "source_row": idx,
            }
        )
    insert_rows(conn, "copilot_contribution_sprint", ccs_rows)

    cms_rows = []
    for sname, models in (cu_data.get("models_by_sprint") or {}).items():
        for m_idx, (model, stats) in enumerate(models.items()):
            cms_rows.append(
                {
                    "sprint_name": sname,
                    "model": model,
                    "code_generations": as_int(stats.get("code_generations")),
                    "interactions": as_int(stats.get("interactions")),
                    "source_file": cu_src,
                    "source_sheet": f"models_by_sprint.{sname}",
                    "source_row": m_idx,
                }
            )
    insert_rows(conn, "copilot_model_sprint", cms_rows)

    cmd_rows = []
    for idx, m in enumerate(cu_data.get("models_by_day") or []):
        cmd_rows.append(
            {
                "day_date": m.get("day_date") or "",
                "sprint_name": m.get("sprint_name"),
                "model": m.get("model") or "",
                "code_generations": as_int(m.get("code_generations")),
                "interactions": as_int(m.get("interactions")),
                "source_file": cu_src,
                "source_sheet": "models_by_day",
                "source_row": idx,
            }
        )
    insert_rows(conn, "copilot_model_day", cmd_rows)

    # 6. Copilot Cost
    cc_file = find_input_file("copilot_cost")
    cc_data = json.loads(cc_file.read_text(encoding="utf-8"))
    cc_src = cc_file.name
    cc_rows = []
    for breakdown, items in (cc_data.get("breakdowns") or {}).items():
        for idx, item in enumerate(items or []):
            cc_rows.append(
                {
                    "breakdown": item.get("breakdown") or breakdown,
                    "day_date": item.get("day_date"),
                    "sprint_name": item.get("sprint_name"),
                    "team_group": item.get("team_group"),
                    "sku": item.get("sku"),
                    "organization": item.get("organization"),
                    "currency": item.get("currency") or "USD",
                    "gross_usd": as_float(item.get("gross_usd")),
                    "net_usd": as_float(item.get("net_usd")),
                    "discount_usd": as_float(item.get("discount_usd")),
                    "quantity": as_float(item.get("quantity")),
                    "source_file": cc_src,
                    "source_sheet": f"breakdowns.{breakdown}",
                    "source_row": idx,
                }
            )
    insert_rows(conn, "copilot_cost", cc_rows)

    # 6b. Backfill commit sprint dates & merged_pr_activity author_matched_flag
    for tbl in ("commit_sprint_repo", "commit_sprint_author"):
        conn.execute(
            f"""UPDATE {tbl}
                SET start_date = (SELECT MIN(s.start_date) FROM sprint s WHERE s.sprint_name = {tbl}.sprint_name),
                    end_date = (SELECT MAX(s.end_date) FROM sprint s WHERE s.sprint_name = {tbl}.sprint_name)
                WHERE start_date IS NULL"""
        )

    conn.execute(
        """UPDATE merged_pr_activity
           SET author_matched_flag = COALESCE(
               (SELECT MAX(c.author_matched_flag)
                FROM commit_sprint_author c
                WHERE c.sprint_name = merged_pr_activity.sprint_name
                  AND c.author = merged_pr_activity.author),
               0
           )"""
    )

    # 7. Populate source_freshness
    freshness_specs = [
        ("work_item", "daily", "SELECT MIN(date(completed_date)), MAX(date(completed_date)), COUNT(*) FROM work_item", excel_src),
        ("burndown", "daily", "SELECT MIN(day_date), MAX(day_date), COUNT(*) FROM burndown", excel_src),
        ("pull_request", "daily", "SELECT MIN(date(created_at)), MAX(date(COALESCE(merged_at, created_at))), COUNT(*) FROM pull_request", pr_src),
        ("copilot_model_day", "daily", "SELECT MIN(day_date), MAX(day_date), COUNT(*) FROM copilot_model_day", cu_src),
        ("copilot_developer_day", "daily", "SELECT MIN(day_date), MAX(day_date), COUNT(*) FROM copilot_developer_day", excel_src),
        ("copilot_cost", "daily", "SELECT MIN(day_date), MAX(day_date), COUNT(*) FROM copilot_cost WHERE day_date IS NOT NULL", cc_src),
        ("commit_sprint_repo", "sprint", "SELECT MIN(start_date), MAX(end_date), COUNT(*) FROM commit_sprint_repo", gc_src),
        ("backlog_snapshot", "snapshot", "SELECT NULL, NULL, COUNT(*) FROM backlog_snapshot", excel_src),
        ("delivery_performance", "snapshot", "SELECT NULL, NULL, COUNT(*) FROM delivery_performance", excel_src),
    ]
    sf_rows = []
    for ds, grain, q, src in freshness_specs:
        mn, mx, cnt = conn.execute(q).fetchone()
        sf_rows.append(
            {
                "dataset": ds,
                "grain": grain,
                "earliest_date": mn,
                "latest_date": mx,
                "row_count": cnt or 0,
                "is_future_planned": 0,
                "notes": "Built from cleaned_data/",
                "source_file": src,
            }
        )
    insert_rows(conn, "source_freshness", sf_rows)

    # 7b. Log known conflicts in load_issue
    for team_name, sprint_name, sf, ss, sr in conn.execute(
        "SELECT team_name, sprint_name, source_file, source_sheet, source_row "
        "FROM committed_points WHERE disagrees_with_work_items_flag = 1"
    ):
        issues.append(
            {
                "severity": "warning",
                "rule": "committed_points_disagrees",
                "source_file": sf,
                "source_sheet": ss,
                "source_row": sr,
                "entity_id": f"{team_name} {sprint_name}",
                "message": "committed_points disagrees with completed work_item SP.",
            }
        )

    for team_name, sprint_name, sf, ss, sr in conn.execute(
        "SELECT team_name, sprint_name, source_file, source_sheet, source_row "
        "FROM sprint_stability WHERE disagrees_with_events_flag = 1"
    ):
        issues.append(
            {
                "severity": "warning",
                "rule": "stability_disagrees",
                "source_file": sf,
                "source_sheet": ss,
                "source_row": sr,
                "entity_id": f"{team_name} {sprint_name}",
                "message": "sprint_stability abs_delta_sp disagrees with stability_event sum.",
            }
        )

    for item_id, sf, ss, sr in conn.execute(
        "SELECT item_id, source_file, source_sheet, source_row "
        "FROM stability_event WHERE item_id IS NOT NULL AND item_id NOT IN (SELECT id FROM work_item)"
    ):
        issues.append(
            {
                "severity": "warning",
                "rule": "event_item_not_in_work_item",
                "source_file": sf,
                "source_sheet": ss,
                "source_row": sr,
                "entity_id": str(item_id),
                "message": f"stability_event item_id {item_id} not found in work_item.",
            }
        )

    for (repo,) in conn.execute(
        "SELECT DISTINCT repo FROM commit_sprint_repo WHERE repo NOT IN (SELECT repo FROM team_repo)"
    ):
        issues.append(
            {
                "severity": "info",
                "rule": "repo_not_mapped_to_team",
                "source_file": gc_src,
                "source_sheet": "commit_sprint_repo",
                "source_row": None,
                "entity_id": repo,
                "message": f"Repo '{repo}' in commit_sprint_repo is not mapped in team_repo.",
            }
        )

    for tname, sf, ss, sr in conn.execute(
        "SELECT team_name, source_file, source_sheet, source_row FROM team WHERE in_team_org_map = 0"
    ):
        issues.append(
            {
                "severity": "info",
                "rule": "team_unmapped_org",
                "source_file": sf,
                "source_sheet": ss,
                "source_row": sr,
                "entity_id": tname,
                "message": f"Team '{tname}' is not in Team-Org Map (organization='Unknown').",
            }
        )

    # 8. Record load_issue rows
    insert_rows(conn, "load_issue", issues)

    # 9. Apply analytical views
    conn.executescript(VIEWS_SQL.read_text(encoding="utf-8"))
    conn.commit()

    # 10. Verify tables & views
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    print(f"=== Built {DB_PATH} ({len(tables)} tables) ===")
    for t in tables:
        cnt = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        if cnt > 0:
            print(f"  {t}: {cnt}")
        else:
            print(f"  {t}: 0 (empty)")

    views = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='view' ORDER BY name")]
    bad_views = []
    for v in views:
        try:
            conn.execute(f"SELECT COUNT(*) FROM {v}").fetchone()
        except Exception as exc:
            bad_views.append((v, str(exc)))
    print(f"\n=== Verified {len(views)} views ({len(bad_views)} errors) ===")
    for v, err in bad_views:
        print(f"  ERROR {v}: {err}")

    conn.close()


if __name__ == "__main__":
    main()
