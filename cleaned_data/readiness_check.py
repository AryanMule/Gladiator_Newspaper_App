"""Read-only readiness audit for cleaned_data/newspaper.db.

Run from repo root:
    .\\.venv\\Scripts\\python.exe cleaned_data/readiness_check.py
"""

from __future__ import annotations

import re
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path

DB_URI = "file:cleaned_data/newspaper.db?mode=ro"

RESULTS: list[dict] = []


def record(section: str, status: str, name: str, actual, expected="", known: bool = False, sql: str = "") -> None:
    RESULTS.append(
        {
            "section": section,
            "status": status,
            "name": name,
            "actual": actual,
            "expected": expected,
            "known": known,
            "sql": sql,
        }
    )
    exp_str = f" (expected: {expected})" if expected != "" else ""
    k_str = " [known]" if status == "WARN" and known else ""
    print(f"[{status}]{k_str} {name}: actual={actual}{exp_str}")


def main() -> int:
    conn = sqlite3.connect(DB_URI, uri=True)
    conn.row_factory = None
    q1 = lambda sql: conn.execute(sql).fetchone()
    qa = lambda sql: conn.execute(sql).fetchall()

    # =========================================================================
    # SECTION 1. STRUCTURE
    # =========================================================================
    print("\n=== SECTION 1. STRUCTURE ===")
    sec = "1. Structure"
    ic = q1("PRAGMA integrity_check")[0]
    record(sec, "PASS" if ic == "ok" else "FAIL", "PRAGMA integrity_check", ic, "ok", sql="PRAGMA integrity_check")

    fk_rows = qa("PRAGMA foreign_key_check")
    record(sec, "PASS" if len(fk_rows) == 0 else "FAIL", "PRAGMA foreign_key_check", len(fk_rows), 0, sql="PRAGMA foreign_key_check")

    tables = [r[0] for r in qa("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    views = [r[0] for r in qa("SELECT name FROM sqlite_master WHERE type='view' ORDER BY name")]
    print(f"  Tables ({len(tables)}): " + ", ".join(f"{t}={q1(f'SELECT COUNT(*) FROM {t}')[0]}" for t in tables))

    view_errs = []
    for v in views:
        try:
            q1(f"SELECT * FROM {v} LIMIT 1")
        except Exception as exc:
            view_errs.append((v, str(exc)))
    record(sec, "PASS" if not view_errs else "FAIL", f"All {len(views)} views executable (LIMIT 1)", len(view_errs), "0 errors")

    # Lineage NULL checks
    lineage_nulls = []
    for t in tables:
        cols = [r[1] for r in qa(f"PRAGMA table_info({t})")]
        for lc in ("source_file", "source_sheet", "source_row"):
            if lc in cols:
                cnt = q1(f"SELECT COUNT(*) FROM {t} WHERE {lc} IS NULL")[0]
                if cnt > 0:
                    lineage_nulls.append((t, lc, cnt))
    # Note: repo_not_mapped_to_team uses source_row=None in load_issue
    non_li_nulls = [x for x in lineage_nulls if not (x[0] == "load_issue" and x[1] == "source_row")]
    record(
        sec,
        "PASS" if not lineage_nulls else ("WARN" if not non_li_nulls else "FAIL"),
        "Lineage columns non-NULL",
        lineage_nulls if lineage_nulls else 0,
        0,
        known=(bool(lineage_nulls) and not non_li_nulls),
    )

    # =========================================================================
    # SECTION 2. ROW COUNTS
    # =========================================================================
    print("\n=== SECTION 2. ROW COUNTS ===")
    sec = "2. Row Counts"
    expected_counts = {
        "team": 46,
        "sprint": 130,
        "work_item": 1670,
        "work_item_dependency": 40,
        "committed_points": 101,
        "sprint_stability": 101,
        "stability_event": 233,
        "burndown": 572,
        "process_adherence": 970,
        "backlog_snapshot": 38,
        "delivery_performance": 156,
        "copilot_developer_day": 1239,
        "flow": 1070,
        "pull_request": 99,
        "pr_reviewer": 243,
        "commit_sprint_repo": 35,
        "commit_sprint_author": 53,
        "merged_pr_activity": 185,
        "copilot_contribution_sprint": 3,
        "copilot_model_sprint": 48,
        "copilot_model_day": 267,
        "copilot_cost": 177,
        "role": 5,
        "load_issue": 51,
    }
    for tbl, exp in expected_counts.items():
        act = q1(f"SELECT COUNT(*) FROM {tbl}")[0]
        record(sec, "PASS" if act == exp else "FAIL", f"count({tbl})", act, exp, sql=f"SELECT COUNT(*) FROM {tbl}")

    expected_empty = {"capacity", "day_off"}
    view_sql_map = {r[0]: (r[1] or "") for r in qa("SELECT name, sql FROM sqlite_master WHERE type='view'")}
    for t in tables:
        if t in expected_counts:
            continue
        act = q1(f"SELECT COUNT(*) FROM {t}")[0]
        if act == 0:
            deps = [vn for vn, vs in view_sql_map.items() if re.search(rf"\b{t}\b", vs)]
            known = t in expected_empty or t in {"adherence_violation", "flow_state_interval", "persona_metric"}
            record(
                sec,
                "WARN",
                f"empty table {t} (views depending: {deps if deps else 'none'})",
                act,
                0 if t in expected_empty else "optional/absent",
                known=known,
            )

    # =========================================================================
    # SECTION 3. TOTALS RECONCILIATION
    # =========================================================================
    print("\n=== SECTION 3. TOTALS RECONCILIATION ===")
    sec = "3. Totals"

    sg_actual = {r[0]: (r[1], round(r[2] or 0.0, 2)) for r in qa("SELECT status_group, COUNT(*), SUM(sp) FROM work_item GROUP BY status_group")}
    sg_exp = {"done": (1033, 1365.75), "in_progress": (186, 354.5), "not_started": (445, 309.0), "removed": (6, 1.0)}
    record(sec, "PASS" if sg_actual == sg_exp else "FAIL", "work_item status_group (count, sum sp)", sg_actual, sg_exp)

    null_sp = q1("SELECT COUNT(*) FROM work_item WHERE sp IS NULL")[0]
    record(sec, "PASS" if null_sp == 725 else "FAIL", "work_item NULL sp count", null_sp, 725)

    done_no_date = q1("SELECT COUNT(*) FROM work_item WHERE status_group='done' AND completed_date IS NULL")[0]
    record(sec, "PASS" if done_no_date == 0 else "FAIL", "done work_items with NULL completed_date", done_no_date, 0)

    cd_min, cd_max = q1("SELECT MIN(date(completed_date)), MAX(date(completed_date)) FROM work_item WHERE completed_date IS NOT NULL")
    ok_cd = (cd_min >= "2026-11-18" and cd_max <= "2026-12-23") if (cd_min and cd_max) else False
    record(sec, "PASS" if ok_cd else "FAIL", "work_item.completed_date range", (cd_min, cd_max), ("2026-11-18", "2026-12-23"))

    cs_act = {r[0]: r[1] for r in qa("SELECT current_sprint, COUNT(*) FROM work_item GROUP BY current_sprint")}
    cs_exp = {"Sprint 22": 595, "Sprint 24": 548, "Sprint 23": 504, "Prodify": 15, "Sprint 25": 7, "Sprint 21": 1}
    record(sec, "PASS" if cs_act == cs_exp else "FAIL", "work_item per current_sprint", cs_act, cs_exp)

    cp_tot = q1("SELECT COUNT(*), SUM(CASE WHEN has_data=0 THEN 1 ELSE 0 END), SUM(CASE WHEN disagrees_with_work_items_flag=1 THEN 1 ELSE 0 END) FROM committed_points")
    record(sec, "PASS" if cp_tot == (101, 34, 6) else "FAIL", "committed_points (total, has_data=0, disagrees)", cp_tot, (101, 34, 6))

    ss_dis = q1("SELECT COUNT(*) FROM sprint_stability WHERE disagrees_with_events_flag=1")[0]
    record(sec, "PASS" if ss_dis == 13 else "FAIL", "sprint_stability disagrees_with_events_flag=1", ss_dis, 13)

    se_act = {r[0]: r[1] for r in qa("SELECT event_type, COUNT(*) FROM stability_event GROUP BY event_type")}
    se_exp = {"added": 140, "modified": 51, "removed": 42}
    record(sec, "PASS" if se_act == se_exp else "FAIL", "stability_event by event_type", se_act, se_exp)

    bd_rng = q1("SELECT MIN(day_date), MAX(day_date), COUNT(DISTINCT team_key), SUM(CASE WHEN sp_remaining < 0 THEN 1 ELSE 0 END) FROM burndown")
    record(sec, "PASS" if bd_rng == ("2026-11-18", "2026-12-23", 25, 0) else "FAIL", "burndown (min, max, teams, neg_sp)", bd_rng, ("2026-11-18", "2026-12-23", 25, 0))

    pr_stats = q1("""SELECT COUNT(*),
        SUM(is_merged),
        SUM(CASE WHEN state='open' THEN 1 ELSE 0 END),
        SUM(flag_large_pr),
        SUM(flag_self_merged),
        SUM(flag_merged_no_approval),
        SUM(flag_created_before_window),
        SUM(CASE WHEN cycle_time_hrs IS NULL THEN 1 ELSE 0 END)
        FROM pull_request""")
    pr_exp = (99, 85, 3, 24, 18, 3, 2, 14)
    record(sec, "PASS" if pr_stats == pr_exp else "FAIL", "pull_request (total,merged,open,large,self,no_appr,before_win,null_ct)", pr_stats, pr_exp)

    pr_teams = {r[0]: r[1] for r in qa("SELECT team_name, COUNT(*) FROM pull_request GROUP BY team_name")}
    record(sec, "PASS" if pr_teams == {"QuickLedger": 61, "MosaicHub": 38} else "FAIL", "pull_request teams", pr_teams, {"QuickLedger": 61, "MosaicHub": 38})

    prr = q1("SELECT COUNT(*), SUM(is_bot), SUM(CASE WHEN is_bot=0 AND matched_person_flag=1 THEN 1 ELSE 0 END) FROM pr_reviewer")
    record(sec, "PASS" if prr == (243, 142, 101) else "FAIL", "pr_reviewer (total, bots, human_matched)", prr, (243, 142, 101))

    csr_sp = {r[0]: (r[1], r[2]) for r in qa("SELECT sprint_name, SUM(commits), SUM(additions) FROM commit_sprint_repo GROUP BY sprint_name")}
    mpa_sp = {r[0]: (r[1], r[2]) for r in qa("SELECT sprint_name, COUNT(*), SUM(additions) FROM merged_pr_activity GROUP BY sprint_name")}
    sp_exp = {"Sprint 22": (66, 211888), "Sprint 23": (71, 2613891), "Sprint 24": (48, 60151)}
    record(sec, "PASS" if csr_sp == sp_exp and mpa_sp == sp_exp else "FAIL", "commits/merged_pr_activity (count, additions) per sprint", {"csr": csr_sp, "mpa": mpa_sp}, sp_exp)

    cms_sp = {r[0]: (r[1], r[2]) for r in qa("SELECT sprint_name, SUM(code_generations), SUM(interactions) FROM copilot_model_sprint GROUP BY sprint_name")}
    cmd_sp = {r[0]: (r[1], r[2]) for r in qa("SELECT sprint_name, SUM(code_generations), SUM(interactions) FROM copilot_model_day GROUP BY sprint_name")}
    m_exp = {"Sprint 22": (48076, 34781), "Sprint 23": (46471, 30298), "Sprint 24": (12901, 6266)}
    record(sec, "PASS" if cms_sp == m_exp and cmd_sp == m_exp else "FAIL", "copilot models (gen, inter) sprint vs day", {"sprint": cms_sp, "day": cmd_sp}, m_exp)

    bd_exp_rows = {"date": 36, "org_sprint": 9, "sprint": 3, "sprint_sku": 12, "team_date": 108, "team_sprint": 9}
    cost_ok = True
    cost_act = {}
    for bd, g, n, cnt in qa("SELECT breakdown, ROUND(SUM(gross_usd),2), ROUND(SUM(net_usd),2), COUNT(*) FROM copilot_cost GROUP BY breakdown"):
        cost_act[bd] = (g, n, cnt)
        if abs(g - 79105.14) > 0.05 or abs(n - 59104.60) > 0.05 or cnt != bd_exp_rows.get(bd):
            cost_ok = False
    record(sec, "PASS" if cost_ok else "FAIL", "copilot_cost breakdowns (gross, net, rows)", cost_act, "79105.14 / 59104.60 each")

    v_cost_act = {vn: round(q1(f"SELECT SUM(gross_usd) FROM {vn}")[0], 2) for vn in ("v_cost_daily", "v_cost_sprint", "v_cost_team_sprint")}
    record(sec, "PASS" if all(abs(v - 79105.14) <= 0.05 for v in v_cost_act.values()) else "FAIL", "v_cost_* gross totals", v_cost_act, 79105.14)

    flow_diff = q1("""SELECT COUNT(*),
        SUM(CASE WHEN total_cycle_time_hrs < 0 OR new_hrs < 0 OR refined_hrs < 0 OR active_hrs < 0 OR resolved_hrs < 0 OR reopened_hrs < 0 OR testing_hrs < 0 OR closed_hrs < 0 THEN 1 ELSE 0 END)
        FROM flow
        WHERE ABS(COALESCE(total_cycle_time_hrs,0) - (COALESCE(new_hrs,0)+COALESCE(refined_hrs,0)+COALESCE(active_hrs,0)+COALESCE(resolved_hrs,0)+COALESCE(reopened_hrs,0)+COALESCE(testing_hrs,0)+COALESCE(closed_hrs,0))) > 0.1""")
    flow_neg = q1("SELECT COUNT(*) FROM flow WHERE total_cycle_time_hrs < 0 OR new_hrs < 0 OR refined_hrs < 0 OR active_hrs < 0 OR resolved_hrs < 0 OR reopened_hrs < 0 OR testing_hrs < 0 OR closed_hrs < 0")[0]
    record(sec, "PASS" if flow_diff[0] == 0 and flow_neg == 0 else "FAIL", "flow sum==total_cycle_time_hrs & non-negative", {"diff>0.1": flow_diff[0], "neg": flow_neg}, {"diff>0.1": 0, "neg": 0})

    c23 = q1("SELECT copilot_contribution_pct, adjusted_copilot_contribution_pct FROM copilot_contribution_sprint WHERE sprint_name='Sprint 23'")
    ok_c23 = c23 is not None and c23[1] is not None and abs(c23[1] - 26.45) < 0.1 and c23[0] != c23[1]
    record(sec, "PASS" if ok_c23 else "FAIL", "Sprint 23 copilot contribution (raw, adjusted)", c23, "adjusted ~26.45 != raw")

    # =========================================================================
    # SECTION 4. INTEGRITY
    # =========================================================================
    print("\n=== SECTION 4. INTEGRITY ===")
    sec = "4. Integrity"

    dup_checks = [
        ("work_item.id", "SELECT COUNT(*) FROM (SELECT id FROM work_item GROUP BY id HAVING COUNT(*)>1)"),
        ("committed_points(team_key,sprint_name)", "SELECT COUNT(*) FROM (SELECT team_key, sprint_name FROM committed_points GROUP BY team_key, sprint_name HAVING COUNT(*)>1)"),
        ("sprint_stability(team_key,sprint_name)", "SELECT COUNT(*) FROM (SELECT team_key, sprint_name FROM sprint_stability GROUP BY team_key, sprint_name HAVING COUNT(*)>1)"),
        ("burndown(team_key,sprint_name,day_date)", "SELECT COUNT(*) FROM (SELECT team_key, sprint_name, day_date FROM burndown GROUP BY team_key, sprint_name, day_date HAVING COUNT(*)>1)"),
        ("pull_request(repo,pr_number)", "SELECT COUNT(*) FROM (SELECT repo, pr_number FROM pull_request GROUP BY repo, pr_number HAVING COUNT(*)>1)"),
        ("process_adherence(team_key,sprint_name,parameter)", "SELECT COUNT(*) FROM (SELECT team_key, sprint_name, parameter FROM process_adherence GROUP BY team_key, sprint_name, parameter HAVING COUNT(*)>1)"),
    ]
    for name, sql in dup_checks:
        cnt = q1(sql)[0]
        record(sec, "PASS" if cnt == 0 else "FAIL", f"dup {name}", cnt, 0, sql=sql)

    orphan_checks = [
        ("work_item.team_key -> team", "SELECT COUNT(*) FROM work_item WHERE team_key IS NOT NULL AND team_key NOT IN (SELECT team_key FROM team)"),
        ("flow.work_item_id -> work_item", "SELECT COUNT(*) FROM flow WHERE work_item_id IS NOT NULL AND work_item_id NOT IN (SELECT id FROM work_item)"),
        ("work_item_dependency.work_item_id -> work_item", "SELECT COUNT(*) FROM work_item_dependency WHERE work_item_id NOT IN (SELECT id FROM work_item)"),
        ("work_item_dependency.related_work_item_id -> work_item", "SELECT COUNT(*) FROM work_item_dependency WHERE related_work_item_id NOT IN (SELECT id FROM work_item)"),
        ("pr_work_item.work_item_id -> work_item", "SELECT COUNT(*) FROM pr_work_item WHERE work_item_id NOT IN (SELECT id FROM work_item)"),
    ]
    for name, sql in orphan_checks:
        cnt = q1(sql)[0]
        record(sec, "PASS" if cnt == 0 else "FAIL", f"orphan {name}", cnt, 0, sql=sql)

    # All tables with team_key
    tk_orphans = 0
    for t in tables:
        cols = [r[1] for r in qa(f"PRAGMA table_info({t})")]
        if "team_key" in cols and t != "team":
            tk_orphans += q1(f"SELECT COUNT(*) FROM {t} WHERE team_key IS NOT NULL AND team_key NOT IN (SELECT team_key FROM team)")[0]
    record(sec, "PASS" if tk_orphans == 0 else "FAIL", "orphan team_key across all tables", tk_orphans, 0)

    # Known WARNs
    known_warns = [
        ("work_item.parent_missing_flag=1", "SELECT COUNT(*) FROM work_item WHERE parent_missing_flag=1", 207),
        ("stability_event.item_id not in work_item", "SELECT COUNT(*) FROM stability_event WHERE item_id IS NOT NULL AND item_id NOT IN (SELECT id FROM work_item)", 3),
        ("team organization='Unknown'", "SELECT COUNT(*) FROM team WHERE organization='Unknown'", 11),
        ("commit_sprint_repo repos not in team_repo", "SELECT COUNT(DISTINCT repo) FROM commit_sprint_repo WHERE repo NOT IN (SELECT repo FROM team_repo)", 18),
        ("copilot_developer_day developer_matched_flag=0", "SELECT COUNT(*) FROM copilot_developer_day WHERE developer_matched_flag=0", 656),
    ]
    for name, sql, exp in known_warns:
        act = q1(sql)[0]
        record(sec, "WARN", name, act, exp, known=(act == exp), sql=sql)

    # Negative value checks
    neg_cols = [
        ("work_item", "sp"),
        ("committed_points", "committed_points"),
        ("committed_points", "completed_points"),
        ("committed_points", "capacity_points"),
        ("copilot_cost", "net_usd"),
        ("copilot_developer_day", "tokens"),
        ("pull_request", "additions"),
        ("pull_request", "deletions"),
    ]
    negs = [(t, c, q1(f"SELECT COUNT(*) FROM {t} WHERE {c} < 0")[0]) for t, c in neg_cols]
    negs = [x for x in negs if x[2] > 0]
    record(sec, "PASS" if not negs else "FAIL", "negative numeric checks", negs if negs else 0, 0)

    # Date checks
    inv_sp = q1("SELECT COUNT(*) FROM sprint WHERE start_date > end_date")[0]
    record(sec, "PASS" if inv_sp == 0 else "FAIL", "sprint start_date > end_date", inv_sp, 0)

    # Overlapping sprints for same team
    ov = q1("""SELECT COUNT(*) FROM sprint a JOIN sprint b
        ON a.team_key = b.team_key AND a.id < b.id
        AND a.start_date <= b.end_date AND a.end_date >= b.start_date""")[0]
    record(sec, "PASS" if ov == 0 else "FAIL", "overlapping sprints for same team", ov, 0)

    # Text hygiene
    bad_text = 0
    for t in tables:
        if t == "load_issue":
            continue
        for _, col, ctype, *_ in qa(f"PRAGMA table_info({t})"):
            if "TEXT" in (ctype or "").upper():
                cnt = q1(f"SELECT COUNT(*) FROM {t} WHERE {col} IN ('None','nan','NaN','NULL','') OR {col} != TRIM({col})")[0]
                bad_text += cnt
    record(sec, "PASS" if bad_text == 0 else "WARN", "text hygiene (literal None/nan/NULL/'' or untrimmed)", bad_text, 0, known=False)

    # Team case consistency
    case_bad = q1("SELECT COUNT(*) FROM team WHERE team_key != LOWER(TRIM(team_name))")[0]
    case_dup = q1("SELECT COUNT(*) FROM (SELECT LOWER(team_name) FROM team GROUP BY LOWER(team_name) HAVING COUNT(*)>1)")[0]
    record(sec, "PASS" if case_bad == 0 and case_dup == 0 else "FAIL", "team_key==lower(trim(team_name)) & no case dupes", (case_bad, case_dup), (0, 0))

    # =========================================================================
    # SECTION 5. WEB-APP READINESS
    # =========================================================================
    print("\n=== SECTION 5. WEB-APP READINESS ===")
    sec = "5. Webapp"

    slow_views = []
    view_counts = {}
    for v in views:
        t0 = time.perf_counter()
        cnt = q1(f"SELECT COUNT(*) FROM {v}")[0]
        dt_s = time.perf_counter() - t0
        view_counts[v] = cnt
        if dt_s > 1.0:
            slow_views.append((v, round(dt_s, 3)))
    record(sec, "PASS" if not slow_views else "WARN", "view query timing (>1s)", slow_views if slow_views else 0, 0)

    empty_views = [v for v, c in view_counts.items() if c == 0]
    print(f"  View counts: {len(views)} views, {len(empty_views)} empty: {empty_views}")

    # Week window check
    ww = qa("""SELECT w.edition, w.week_start, w.week_end,
        (SELECT COUNT(*) FROM work_item wi WHERE wi.status_group='done' AND date(wi.completed_date) BETWEEN w.week_start AND w.week_end),
        (SELECT COUNT(*) FROM pull_request p WHERE p.is_merged=1 AND date(p.merged_at) BETWEEN w.week_start AND w.week_end),
        (SELECT ROUND(COALESCE(SUM(gross_usd),0),2) FROM v_cost_daily c WHERE c.day_date BETWEEN w.week_start AND w.week_end)
        FROM v_week_window w""")
    print("  Week windows:", ww)
    past_ok = ww[0][3:] == (262, 25, 14032.33)
    cur_ok = ww[1][3:] == (171, 11, 7415.39)
    next_ok = ww[2][3:] == (0, 0, 0.0)
    record(sec, "PASS" if (past_ok and cur_ok and next_ok) else "FAIL", "week windows (Past/Current/Next)", [r[3:] for r in ww], [(262, 25, 14032.33), (171, 11, 7415.39), (0, 0, 0.0)])

    # Settings keys
    sk = sorted([r[0] for r in qa("SELECT key FROM settings")])
    record(sec, "PASS" if all(k in sk for k in ("as_of_date", "week_start", "agile_team_default")) else "FAIL", "settings keys present", sk, ["agile_team_default", "as_of_date", "week_start"])

    # copilot_cost breakdown filter in views
    unfiltered_cost = [vn for vn, vs in view_sql_map.items() if "copilot_cost" in vs and "breakdown" not in vs.lower()]
    record(sec, "PASS" if not unfiltered_cost else "FAIL", "views reading copilot_cost without breakdown filter", unfiltered_cost if unfiltered_cost else 0, 0)

    # =========================================================================
    # SECTION 5b. EXTRA CHECKS
    # =========================================================================
    print("\n=== SECTION 5b. EXTRA CHECKS ===")
    sec = "5b. Extra"

    # 1. Per-role views with team_name='MosaicHub'
    for role_id in ("devops", "cxo", "scrum_master", "product_manager", "agile_team"):
        rviews = sorted([v for v in views if v.startswith(f"v_{role_id}_")])
        role_report = []
        for rv in rviews:
            cols = [r[1] for r in qa(f"PRAGMA table_info({rv})")]
            if "team_name" in cols:
                cnt = q1(f"SELECT COUNT(*) FROM {rv} WHERE team_name='MosaicHub'")[0]
            else:
                cnt = q1(f"SELECT COUNT(*) FROM {rv}")[0]
            role_report.append(f"{rv}={cnt}{' (EMPTY)' if cnt == 0 else ''}")
        has_empty = any("(EMPTY)" in x for x in role_report)
        record(sec, "WARN" if has_empty else "PASS", f"role {role_id} views (MosaicHub)", role_report, "non-empty", known=has_empty)

    # 2. Index check on large tables
    idx_sql = " ".join((r[0] or "").lower() for r in qa("SELECT sql FROM sqlite_master WHERE type='index'"))
    idx_targets = {
        "work_item": ["team_key", "current_sprint"],
        "flow": ["work_item_id", "team_key", "sprint_name"],
        "burndown": ["team_key", "sprint_name", "day_date"],
        "copilot_cost": ["breakdown", "sprint_name", "day_date"],
        "pull_request": ["team_key", "repo", "created_at", "merged_at"],
    }
    missing_idx = []
    for tbl, cols in idx_targets.items():
        t_idx = [r[1] for r in qa(f"SELECT name, sql FROM sqlite_master WHERE type='index' AND tbl_name='{tbl}'")]
        t_idx_str = " ".join((s or "").lower() for s in t_idx)
        for col in cols:
            if col not in t_idx_str:
                missing_idx.append((tbl, col))
    record(sec, "PASS" if not missing_idx else "WARN", "indexes on large tables", missing_idx if missing_idx else "all present", "all present", known=False)

    # 3. Date format consistency
    date_cols = [
        ("work_item", "created_date"),
        ("work_item", "completed_date"),
        ("work_item", "target_date"),
        ("burndown", "day_date"),
        ("pull_request", "created_at"),
        ("pull_request", "merged_at"),
        ("sprint", "start_date"),
        ("sprint", "end_date"),
    ]
    mixed_dates = []
    for tbl, col in date_cols:
        pats = qa(f"""SELECT LENGTH({col}),
            CASE WHEN {col} LIKE '%T%' THEN 1 ELSE 0 END,
            CASE WHEN {col} LIKE '%Z' THEN 1 ELSE 0 END,
            COUNT(*)
            FROM {tbl} WHERE {col} IS NOT NULL
            GROUP BY 1, 2, 3""")
        if len(pats) > 1:
            mixed_dates.append((f"{tbl}.{col}", pats))
    record(sec, "PASS" if not mixed_dates else "WARN", "date format consistency", mixed_dates if mixed_dates else "uniform", "uniform", known=False)

    # 4. Views reading work_item / current_sprint
    raw_sprint_views = []
    for vn, vs in view_sql_map.items():
        if vn == "v_work_item_sprint":
            continue
        if "work_item" in vs.lower() and "current_sprint" in vs.lower() and "valid_sprint" not in vs.lower():
            raw_sprint_views.append(vn)
    record(sec, "PASS" if not raw_sprint_views else "WARN", "views using raw current_sprint without valid_sprint", raw_sprint_views if raw_sprint_views else 0, 0, known=False)

    # 5. Next week work_items by target_date & Sprint 25 dates
    nw_act = {r[0]: r[1] for r in qa("SELECT status_group, COUNT(*) FROM work_item WHERE date(target_date) BETWEEN '2026-12-28' AND '2027-01-03' GROUP BY status_group")}
    nw_exp = {"in_progress": 43, "not_started": 16, "done": 6}
    record(sec, "PASS" if nw_act == nw_exp else "FAIL", "next week work_item by target_date", nw_act, nw_exp)

    s25 = qa("SELECT DISTINCT start_date, end_date FROM sprint WHERE sprint_name='Sprint 25'")
    record(sec, "PASS" if s25 == [("2026-12-30", "2027-01-12")] else "FAIL", "Sprint 25 dates", s25, [("2026-12-30", "2027-01-12")])

    # 6. NULL/negative on flow *_hrs and burndown.hours_remaining
    flow_hrs_cols = [r[1] for r in qa("PRAGMA table_info(flow)") if r[1].endswith("_hrs")]
    hrs_issues = []
    for col in flow_hrs_cols:
        nulls, negs = q1(f"SELECT SUM(CASE WHEN {col} IS NULL THEN 1 ELSE 0 END), SUM(CASE WHEN {col} < 0 THEN 1 ELSE 0 END) FROM flow")
        if nulls or negs:
            hrs_issues.append((f"flow.{col}", nulls, negs))
    b_nulls, b_negs = q1("SELECT SUM(CASE WHEN hours_remaining IS NULL THEN 1 ELSE 0 END), SUM(CASE WHEN hours_remaining < 0 THEN 1 ELSE 0 END) FROM burndown")
    if b_nulls or b_negs:
        hrs_issues.append(("burndown.hours_remaining", b_nulls, b_negs))
    record(sec, "PASS" if not hrs_issues else "WARN", "NULL/negative *_hrs & hours_remaining", hrs_issues if hrs_issues else 0, 0, known=False)

    # =========================================================================
    # SECTION 6. FINAL REPORT
    # =========================================================================
    print("\n=== SECTION 6. FINAL REPORT ===")
    by_sec: dict[str, list[dict]] = defaultdict(list)
    for r in RESULTS:
        by_sec[r["section"]].append(r)

    print(f"{'Section':<18} {'Total':>6} {'PASS':>6} {'WARN':>6} {'FAIL':>6}")
    print("-" * 46)
    tot_f = 0
    new_warns = []
    for s, items in by_sec.items():
        p = sum(1 for i in items if i["status"] == "PASS")
        w = sum(1 for i in items if i["status"] == "WARN")
        f = sum(1 for i in items if i["status"] == "FAIL")
        tot_f += f
        for i in items:
            if i["status"] == "WARN" and not i["known"]:
                new_warns.append(i)
        print(f"{s:<18} {len(items):>6} {p:>6} {w:>6} {f:>6}")

    fails = [i for i in RESULTS if i["status"] == "FAIL"]
    if fails:
        print("\nFAILURES:")
        for i in fails:
            print(f"  - {i['name']}: actual={i['actual']} expected={i['expected']}")
    if new_warns:
        print("\nNEW WARNINGS:")
        for i in new_warns:
            print(f"  - {i['name']}: actual={i['actual']} expected={i['expected']}")

    if tot_f == 0 and not new_warns:
        print("\nREADY FOR WEBAPP")
    else:
        print(f"\nNOT READY ({tot_f} FAIL, {len(new_warns)} NEW WARN)")

    conn.close()
    return 1 if tot_f > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
