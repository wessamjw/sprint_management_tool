#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# ---------------------------------------------------------
#  JIRA SPRINT EXPORT
# ---------------------------------------------------------

import sys
import re
import requests
from datetime import datetime, date
from pathlib import Path

from odoo_integration import get_odoo_hours_by_ticket


# ---------------------------------------------------------
#  KONFIGURATION
# ---------------------------------------------------------
JIRA_BASE = "xxxx"
JIRA_PAT = "xxxx"
BOARD_ID = 435
PROJECT_KEY = "DRDDBU2"
PAGE_SIZE = 100

EXCLUDE_KEYS = {"DRDDBU2-2532", "DRDDBU2-2655", "DRDDBU2-2654", "DRDDBU2-1878"}

DAUER_TICKET_KEYS = [
    "DRDDBU2-2033",
    "DRDDBU2-565",
    "DRDDBU2-2532",
    "DRDDBU2-1802",
    "DRDDBU2-2426",
    "DRDDBU2-2652",
]

FIELDS = [
    "key",
    "summary",
    "assignee",
    "priority",
    "status",
    "customfield_21104",
    "created",
    "customfield_10006",
]

PRIORITY_ORDER = [
    {"blockierend"},
    {"sehr hoch"},
    {"kritisch"},
    {"hoch"},
    {"medium", "mittel"},
    {"normal"},
    {"niedrig"},
    {"trivial"},
    {"sehr niedrig"},
    {"geringfügig"},
]

# Status-Kategorien
STATUS_STORNIERT = {"storniert", "geschlossen/storniert"}
STATUS_IN_BEARBEITUNG = {"code review", "entwicklung", "bereit für entwicklung"}
STATUS_IN_UEBERPRUEFUNG = {
    "anforderung (zebroo)",
    "backlog phase 2",
    "eskalation projektleitung",
    "fachliche konzeption",
    "offen",
    "pausiert",
    "konzeption",
    "überprüfung dor (intero)",
}
STATUS_ERLEDIGT = {
    "annahmetest (din)",
    "fertig",
    "live",
    "live deploy",
    "sprint deploy",
    "stage deploy",
    "test (din) stage",
}

SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent
SNAPSHOT_DIR = PROJECT_ROOT / "snapshots"
EXPORT_DIR = PROJECT_ROOT / "exports"

DAUER_TICKETS_HOURS = {}


# ---------------------------------------------------------
#  HEADER-DEFINITIONEN
# ---------------------------------------------------------
TABLE_HEADER = [
    "Kategorie",
    "Bearbeiter",
    "Ticket-Nr.",
    "Titel",
    "Priorität",
    "Status",
    "Grobschätzung",
    "Gebuchte Stunden",
    "Notizen",
    "Sprint",
]

SNAPSHOT_HEADER = [
    "Datum",
    "Sprint",
    "Gesamt Stunden",
    "Erledigte Stunden",
    "Verbleibende Stunden",
    "Gesamt Tickets",
    "Erledigte Tickets",
    "In Bearbeitung Tickets",
    "Neue Tickets seit Sprintstart",
    "Neuer Aufwand seit Sprintstart",
]

NEW_TICKETS_HEADER = [
    "Ticket-Nr.",
    "Titel",
    "Verschoben von",
    "Verschoben am",
    "Grobschätzung",
    "Sprint",
]


# ---------------------------------------------------------
#  HTTP SESSION
# ---------------------------------------------------------
session = requests.Session()
session.headers.update(
    {"Accept": "application/json", "Authorization": f"Bearer {JIRA_PAT}"}
)


# ---------------------------------------------------------
#  API FUNKTIONEN
# ---------------------------------------------------------
def api_get(path, **params):
    r = session.get(f"{JIRA_BASE}{path}", params=params, timeout=90)
    if r.status_code == 401:
        sys.exit("[401] Unauthorized – PAT prüfen.")
    r.raise_for_status()
    return r.json()


def list_sprints(board_id, states="active,closed,future"):
    sprints, start_at = [], 0
    while True:
        data = api_get(
            f"/rest/agile/1.0/board/{board_id}/sprint",
            state=states,
            maxResults=50,
            startAt=start_at,
        )
        sprints.extend(data.get("values", []))
        if data.get("isLast", True):
            break
        start_at += 50
    return sprints


def get_sprint_info(sprint_id):
    data = api_get(f"/rest/agile/1.0/sprint/{sprint_id}")
    return {
        "id": sprint_id,
        "name": (data.get("name") or f"Sprint {sprint_id}").strip(),
        "start": data.get("startDate"),
        "end": data.get("endDate"),
        "goal": (data.get("goal") or "").strip(),
    }


def fetch_issues(sprint_ids, fields, include_changelog=False):
    jql = f"project = {PROJECT_KEY} AND Sprint in ({','.join(map(str, sprint_ids))})"
    all_issues, start_at = [], 0

    while True:
        params = {
            "jql": jql,
            "fields": ",".join(f for f in fields if f != "key"),
            "startAt": start_at,
            "maxResults": PAGE_SIZE,
        }
        if include_changelog:
            params["expand"] = "changelog"

        data = api_get("/rest/api/2/search", **params)
        all_issues.extend(data.get("issues", []))

        if start_at + len(data.get("issues", [])) >= data.get("total", 0):
            break
        start_at += len(data.get("issues", []))

    return all_issues, jql


def fetch_ticket_summaries(ticket_keys):
    if not ticket_keys:
        return {}

    try:
        jql = f"key in ({', '.join(ticket_keys)})"
        data = api_get(
            "/rest/api/2/search", jql=jql, fields="summary", maxResults=len(ticket_keys)
        )
        return {
            issue.get("key", ""): issue.get("fields", {}).get("summary", "")
            for issue in data.get("issues", [])
        }
    except Exception as e:
        print(f"[WARNUNG] Fehler beim Abrufen der Beschreibungen: {e}")
        return {}


# ---------------------------------------------------------
#  SPRINT AUFLÖSUNG
# ---------------------------------------------------------
def resolve_sprint_names(names):
    all_sprints = list_sprints(BOARD_ID)
    by_name = {(sp.get("name") or "").strip().lower(): sp for sp in all_sprints}

    found_ids, logs, not_found, details = [], [], [], {}

    for name in names:
        wanted = name.strip()
        if not wanted:
            continue

        sp = by_name.get(wanted.lower())
        if sp:
            found_ids.append(sp["id"])
            details[sp["id"]] = sp
            logs.append(f"{wanted} -> {sp['id']}")
        else:
            logs.append(f"{wanted} -> NICHT GEFUNDEN")
            not_found.append(wanted)

    seen, unique = set(), []
    for i in found_ids:
        if i not in seen:
            unique.append(i)
            seen.add(i)

    return unique, logs, not_found, details


def build_sprint_details(sprint_ids):
    infos = [get_sprint_info(sid) for sid in sprint_ids]
    names = ", ".join(i["name"] for i in infos if i.get("name"))

    start_map = {}
    durations = []
    for info in infos:
        start = parse_datetime(info.get("start"))
        end = parse_datetime(info.get("end"))
        if start:
            start_map[info["id"]] = start
        if start and end:
            durations.append(f"{info['name']}: {start:%d.%m.%Y} – {end:%d.%m.%Y}")

    durations.sort()
    goals = [f"{i['name']}: {i['goal']}" for i in infos if i.get("goal")]

    return names, durations, goals, start_map


# ---------------------------------------------------------
#  HILFSFUNKTIONEN
# ---------------------------------------------------------
def parse_datetime(dt_str):
    if not dt_str:
        return None
    try:
        dt_str = dt_str.replace("Z", "+00:00")
        if len(dt_str) >= 5 and dt_str[-5] in ("+", "-") and dt_str[-4:].isdigit():
            dt_str = dt_str[:-2] + ":" + dt_str[-2:]
        return datetime.fromisoformat(dt_str)
    except ValueError:
        return None


def val(field):
    if field is None:
        return ""
    if isinstance(field, dict):
        return (
            field.get("displayName")
            or field.get("name")
            or field.get("value")
            or str(field)
        )
    if isinstance(field, list):
        return ", ".join(val(x) for x in field)
    return str(field)


def get_field(fields, key, attr=None):
    value = fields.get(key)
    if attr and isinstance(value, dict):
        return value.get(attr, "")
    return val(value)


def parse_sprint_names(raw):
    def extract(x):
        if isinstance(x, dict):
            return (x.get("name") or "").strip()
        if isinstance(x, str):
            m = re.search(r"name=([^,\}\]]+)", x)
            return m.group(1).strip() if m else x.strip()
        return str(x).strip() if x else ""

    if isinstance(raw, list):
        return ", ".join(filter(None, [extract(x) for x in raw]))
    return extract(raw)


def parse_sprint_ids(raw):
    ids = set()

    def add_from(x):
        if isinstance(x, dict) and "id" in x:
            try:
                ids.add(int(x["id"]))
            except (ValueError, TypeError):
                pass
        else:
            ids.update(int(n) for n in re.findall(r"\d+", str(x)))

    if isinstance(raw, list):
        for x in raw:
            add_from(x)
    elif raw:
        add_from(raw)

    return ids


def priority_rank(name):
    n = (name or "").strip().lower()
    for idx, group in enumerate(PRIORITY_ORDER):
        if n in {g.lower() for g in group}:
            return idx
    return len(PRIORITY_ORDER)


def status_category(status_name):
    """
    Determine the category of a ticket status.

    @param status_name: The status name from JIRA
    @type status_name: str
    @return: Tuple of (group, index, label) where group: 0=Erledigt, 1=Storniert, 2=In Bearbeitung, 3=In Überprüfung
    @rtype: tuple
    """
    if not status_name:
        return (3, 0, "In Überprüfung")

    n = re.sub(r"\s+", " ", (status_name or "").strip().lower())

    if n in STATUS_STORNIERT:
        return (1, 0, "Storniert")
    if n in STATUS_IN_BEARBEITUNG:
        return (2, 0, "In Bearbeitung")
    if n in STATUS_IN_UEBERPRUEFUNG:
        return (3, 0, "In Überprüfung")
    if n in STATUS_ERLEDIGT:
        return (0, 0, "Erledigt")

    return (3, 0, "In Überprüfung")


def create_filename(sprint_name):
    if "," in sprint_name:
        parts = [
            re.sub(r"[^a-z0-9]+", "_", p.strip().lower()).strip("_")
            for p in sprint_name.split(",")
        ]
        return "_".join(parts)
    return re.sub(r"[^a-z0-9]+", "_", sprint_name.lower()).strip("_")


def sort_issues(issues):
    def key_fn(issue):
        f = issue.get("fields", {})
        status = get_field(f, "status", "name")
        priority = get_field(f, "priority", "name")
        grp, idx, _ = status_category(status)
        return (grp, idx, priority_rank(priority), issue.get("key", ""))

    issues.sort(key=key_fn)


def check_added_after_start(issue, target_ids, sprint_start_map):
    present_now = parse_sprint_ids(issue.get("fields", {}).get("customfield_10006"))
    present_now &= set(target_ids)

    if not present_now:
        return (False, [], {})
    changelog_data = issue.get("changelog", {}) or {}
    histories = changelog_data.get("histories", []) or []

    if not histories:
        return (False, [], {})

    added_ids = []
    move_details = {}

    for h in histories:
        changed_at = parse_datetime(h.get("created"))
        if not changed_at:
            continue

        author = h.get("author", {})
        author_name = author.get("displayName") or author.get("name") or ""

        for item in h.get("items", []) or []:
            field = (item.get("field") or "").lower()
            if field not in {"sprint", "customfield_10006"}:
                continue

            to_str = item.get("toString") or ""
            to_val = item.get("to") or ""
            from_str = item.get("fromString") or ""
            from_val = item.get("from") or ""
            to_ids = set()
            for match in re.findall(r"\[(\d+)\]", str(to_str)):
                try:
                    to_ids.add(int(match))
                except ValueError:
                    pass
            if not to_ids and to_val:
                try:
                    to_ids.add(int(to_val))
                except (ValueError, TypeError):
                    pass
            from_ids = set()
            for match in re.findall(r"\[(\d+)\]", str(from_str)):
                try:
                    from_ids.add(int(match))
                except ValueError:
                    pass
            if not from_ids and from_val:
                try:
                    from_ids.add(int(from_val))
                except (ValueError, TypeError):
                    pass

            for sid in present_now:
                start_dt = sprint_start_map.get(sid)
                if not start_dt:
                    continue

                if sid in to_ids and sid not in from_ids:
                    if changed_at >= start_dt:
                        if sid not in added_ids:
                            added_ids.append(sid)
                            move_details[sid] = {"by": author_name, "when": changed_at}

    return (len(added_ids) > 0, added_ids, move_details)


def issue_to_row(issue, sprint_ids, sprint_start_map, odoo_hours=None):
    f = issue.get("fields", {})
    status = get_field(f, "status", "name")
    _, _, label = status_category(status)
    ticket_key = issue.get("key", "")
    raw_est = f.get("customfield_21104")
    try:
        est_num = float(str(raw_est).replace(",", "."))
    except (TypeError, ValueError):
        est_num = None

    if est_num is None:
        est_str, est_hours = "", 0
    elif int(round(est_num)) == -1:
        est_str, est_hours = "0", 0
    else:
        est_hours = int(round(est_num))
        est_str = str(est_hours)
    booked = (odoo_hours or {}).get(ticket_key, 0.0)

    row = {
        "Kategorie": label,
        "Bearbeiter": get_field(f, "assignee", "displayName"),
        "Ticket-Nr.": ticket_key,
        "Titel": f.get("summary", ""),
        "Priorität": get_field(f, "priority", "name"),
        "Status": status,
        "Grobschätzung": est_str,
        "Gebuchte Stunden": str(int(booked)) if booked == int(booked) else str(booked),
        "Notizen": "-1 (nicht eingeschätzt)" if est_num == -1 else "",
        "Sprint": parse_sprint_names(f.get("customfield_10006")),
        "created": f.get("created", ""),
        "estimated_hours": est_hours,
        "booked_hours": booked,
        "category": label,
    }
    if issue.get("changelog"):
        added, _, details = check_added_after_start(issue, sprint_ids, sprint_start_map)
        row["added_after_start"] = added
        row["added_points"] = est_hours if added else 0
        if details:
            first = list(details.values())[0]
            row["moved_by"] = first.get("by", "")
            row["moved_when"] = first.get("when", "")
        else:
            row["moved_by"] = row["moved_when"] = ""
    else:
        row["added_after_start"] = False
        row["added_points"] = 0
        row["moved_by"] = row["moved_when"] = ""

    return row


# ---------------------------------------------------------
#  STATISTIK
# ---------------------------------------------------------
def calculate_stats(rows):
    done_cats = {"Erledigt", "Storniert"}
    return {
        "total_count": len(rows),
        "done_count": sum(1 for r in rows if r["category"] == "Erledigt"),
        "cancelled_count": sum(1 for r in rows if r["category"] == "Storniert"),
        "in_progress_count": sum(1 for r in rows if r["category"] == "In Bearbeitung"),
        "in_review_count": sum(1 for r in rows if r["category"] == "In Überprüfung"),
        "total_estimated": sum(r["estimated_hours"] for r in rows),
        "total_booked": sum(r["booked_hours"] for r in rows),
        "done_estimated": sum(
            r["estimated_hours"] for r in rows if r["category"] in done_cats
        ),
        "done_booked": sum(
            r["booked_hours"] for r in rows if r["category"] in done_cats
        ),
        "open_estimated": sum(
            r["estimated_hours"]
            for r in rows
            if r["category"] in {"In Bearbeitung", "In Überprüfung"}
        ),
        "open_booked": sum(
            r["booked_hours"]
            for r in rows
            if r["category"] in {"In Bearbeitung", "In Überprüfung"}
        ),
        "in_review_estimated": sum(
            r["estimated_hours"] for r in rows if r["category"] == "In Überprüfung"
        ),
        "in_review_booked": sum(
            r["booked_hours"] for r in rows if r["category"] == "In Überprüfung"
        ),
    }


def calculate_metrics(rows):
    done_cats = {"Erledigt", "Storniert"}
    total = sum(r["estimated_hours"] for r in rows)
    done = sum(r["estimated_hours"] for r in rows if r["category"] in done_cats)

    return {
        "date": date.today().strftime("%d.%m.%Y"),
        "total_points": total,
        "done_points": done,
        "remaining_points": total - done,
        "total_tickets": len(rows),
        "done_tickets": sum(1 for r in rows if r["category"] in done_cats),
        "in_progress_tickets": sum(
            1 for r in rows if r["category"] == "In Bearbeitung"
        ),
        "in_review_tickets": sum(1 for r in rows if r["category"] == "In Überprüfung"),
        "new_tickets_since_start": sum(1 for r in rows if r.get("added_after_start")),
        "scope_points_since_start": sum(r.get("added_points", 0) for r in rows),
    }


# ---------------------------------------------------------
#  ODOO DATEN
# ---------------------------------------------------------
def load_odoo_data(sprint_start_map, sprint_ids, sprint_ticket_keys):
    hours_map, misc_hours, dauer_hours, non_sprint = get_odoo_hours_by_ticket(
        sprint_start_map,
        sprint_ids,
        ask_for_dates=True,
        sprint_ticket_keys=sprint_ticket_keys,
    )
    for key in DAUER_TICKET_KEYS:
        if key in dauer_hours:
            DAUER_TICKETS_HOURS[key] = dauer_hours[key]

    return hours_map, misc_hours, dauer_hours, non_sprint


# ---------------------------------------------------------
#  XLSX EXPORT
# ---------------------------------------------------------
def write_export(
    issues,
    filename,
    sprint_names,
    durations,
    goals,
    sprint_ids,
    sprint_start_map,
    use_odoo=False,
):
    try:
        from openpyxl import Workbook
    except ImportError:
        print("[WARNUNG] openpyxl nicht installiert: pip install openpyxl")
        return None

    ticket_keys = {issue.get("key", "").upper() for issue in issues}
    ticket_keys.discard("")
    print(f"[INFO] {len(ticket_keys)} Tickets im Sprint gefunden")
    odoo_hours, misc_hours, _, non_sprint = {}, 0.0, {}, {}
    if use_odoo:
        odoo_hours, misc_hours, _, non_sprint = load_odoo_data(
            sprint_start_map, sprint_ids, ticket_keys
        )
        if non_sprint:
            print(
                f"[WARNUNG] {len(non_sprint)} Tickets mit Odoo-Buchungen NICHT im Sprint!"
            )
    rows = [issue_to_row(it, sprint_ids, sprint_start_map, odoo_hours) for it in issues]
    stats = calculate_stats(rows)
    Path(filename).unlink(missing_ok=True)

    wb = Workbook()
    ws = wb.active
    ws.title = "Sprint Export"
    ws.append(["Sprint:", sprint_names, "Anzahl Tickets", stats["total_count"]])
    ws.append(
        ["Dauer:", durations[0] if durations else "", "Erledigt", stats["done_count"]]
    )
    ws.append(
        [
            "",
            durations[1] if len(durations) > 1 else "",
            "Storniert",
            stats["cancelled_count"],
        ]
    )
    ws.append(
        [
            "Ziel:",
            goals[0] if goals else "",
            "In Bearbeitung",
            stats["in_progress_count"],
        ]
    )
    ws.append(
        [
            "",
            goals[1] if len(goals) > 1 else "",
            "In Überprüfung",
            stats["in_review_count"],
        ]
    )
    for g in goals[2:]:
        ws.append(["", g])
    ws.append([])

    from openpyxl.styles import PatternFill

    ws.append(TABLE_HEADER)
    header_row = len(list(ws.iter_rows()))

    for r in rows:
        row_data = [r[h] for h in TABLE_HEADER]
        ws.append(row_data)
        est_hours = r.get("estimated_hours", 0)
        booked_hours = r.get("booked_hours", 0.0)
        if est_hours > 0 and booked_hours > est_hours:
            current_row = len(list(ws.iter_rows()))
            gebuchte_col = TABLE_HEADER.index("Gebuchte Stunden") + 1
            cell = ws.cell(row=current_row, column=gebuchte_col)
            cell.fill = PatternFill(
                start_color="FFCCCC", end_color="FFCCCC", fill_type="solid"
            )
    ws.append([])
    ws.append(
        ["", "", "", "", "", "Summe", stats["total_estimated"], stats["total_booked"]]
    )
    ws.append(
        ["", "", "", "", "", "Done", stats["done_estimated"], stats["done_booked"]]
    )
    ws.append(
        ["", "", "", "", "", "Offen", stats["open_estimated"], stats["open_booked"]]
    )
    if use_odoo:
        ws.append([])
        ws.append(["Dauertickets:"])
        dauer_summaries = fetch_ticket_summaries(DAUER_TICKET_KEYS)
        dt_total = 0.0
        for key in DAUER_TICKET_KEYS:
            hrs = DAUER_TICKETS_HOURS.get(key, 0)
            dt_total += hrs
            ws.append(["", "", key, dauer_summaries.get(key, ""), "", "", "", hrs])
        ws.append(["", "", "", "", "", "Gesamtsumme", "", dt_total])
        ns_total = 0.0
        if non_sprint:
            ws.append([])
            ws.append(
                ["WARNUNG: Tickets mit gebuchten Stunden, die NICHT im Sprint sind:"]
            )
            ns_summaries = fetch_ticket_summaries(list(non_sprint.keys()))
            for key, hrs in sorted(
                non_sprint.items(), key=lambda x: x[1], reverse=True
            ):
                ns_total += hrs
                ws.append(["", "", key, ns_summaries.get(key, ""), "", "", "", hrs])
            ws.append(["", "", "", "", "", "Summe Nicht-Sprint-Tickets", "", ns_total])
        if misc_hours > 0:
            ws.append([])
            ws.append(["", "", "", "", "", "Weitere Aufwände", "", misc_hours])
        ws.append([])
        total_booked_all = stats["total_booked"] + dt_total + ns_total + misc_hours
        ws.append(
            ["", "", "", "", "", "GESAMTSUMME gebuchte Stunden", "", total_booked_all]
        )

    wb.save(filename)


# ---------------------------------------------------------
#  EXCEL SNAPSHOT
# ---------------------------------------------------------
def write_snapshot(sprint_names, metrics, new_tickets, sprint_ids):
    try:
        from openpyxl import Workbook, load_workbook
    except ImportError:
        print("[WARNUNG] openpyxl nicht installiert: pip install openpyxl")
        return None

    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    filename = create_filename(sprint_names)
    xlsx_path = SNAPSHOT_DIR / f"{filename}_snapshot.xlsx"
    sprint_lines = []
    for sid in sprint_ids:
        info = get_sprint_info(sid)
        start = parse_datetime(info.get("start"))
        end = parse_datetime(info.get("end"))
        if start and end:
            sprint_lines.append((info["name"], start, end))

    if xlsx_path.exists():
        try:
            wb = load_workbook(xlsx_path)
            ws = wb["Snapshot"]
            ws.append(
                [
                    metrics["date"],
                    sprint_names,
                    metrics["total_points"],
                    metrics["done_points"],
                    metrics["remaining_points"],
                    metrics["total_tickets"],
                    metrics["done_tickets"],
                    metrics["in_progress_tickets"],
                    metrics["new_tickets_since_start"],
                    metrics["scope_points_since_start"],
                ]
            )
            action = "aktualisiert"
        except PermissionError:
            print(f"[WARNUNG] Datei geöffnet: {xlsx_path.name}")
            return None
    else:
        wb = Workbook()
        ws = wb.active
        ws.title = "Snapshot"

        ws.append(["SNAPSHOT - BURNDOWN"])
        end_date = None
        if sprint_lines:
            if len(sprint_lines) == 1:
                end_date = sprint_lines[0][2].strftime("%d.%m.%Y")
            else:
                print("\n[INFO] Mehrere Sprints. Welches Enddatum?")
                for i, (name, _, end) in enumerate(sprint_lines, 1):
                    print(f"  {i}) {name} (Ende: {end:%d.%m.%Y})")
                choice = input(
                    f"Wählen [1-{len(sprint_lines)}] oder Enter für letzten: "
                ).strip()
                idx = int(choice) - 1 if choice.isdigit() else len(sprint_lines) - 1
                end_date = sprint_lines[idx][2].strftime("%d.%m.%Y")

        if end_date:
            ws.append([f"Sprint-Ende: {end_date}"])

        ws.append([])
        ws.append(SNAPSHOT_HEADER)
        ws.append(
            [
                metrics["date"],
                sprint_names,
                metrics["total_points"],
                metrics["done_points"],
                metrics["remaining_points"],
                metrics["total_tickets"],
                metrics["done_tickets"],
                metrics["in_progress_tickets"],
                metrics["new_tickets_since_start"],
                metrics["scope_points_since_start"],
            ]
        )
        action = "erstellt"
    if "Neue Tickets" in wb.sheetnames:
        del wb["Neue Tickets"]
    ws2 = wb.create_sheet("Neue Tickets")

    for name, start, end in sprint_lines:
        ws2.append(
            [f"Sprintstart: {name}: {start:%d.%m.%Y %H:%M} – {end:%d.%m.%Y %H:%M}"]
        )
    if sprint_lines:
        ws2.append([])

    ws2.append(NEW_TICKETS_HEADER)
    if new_tickets:
        for r in new_tickets:
            moved_when = r.get("moved_when", "")
            ws2.append(
                [
                    r.get("Ticket-Nr.", ""),
                    r.get("Titel", ""),
                    r.get("moved_by", ""),
                    (
                        f"'{moved_when:%d.%m.%Y %H:%M}"
                        if hasattr(moved_when, "strftime")
                        else ""
                    ),
                    r.get("Grobschätzung", ""),
                    r.get("Sprint", ""),
                ]
            )
    else:
        ws2.append(["Keine neuen Tickets gefunden"])

    wb.save(str(xlsx_path))
    print(
        f"[OK] Snapshot {action} ({len(new_tickets)} neue Tickets) → {xlsx_path.name}"
    )
    return str(xlsx_path)


# ---------------------------------------------------------
#  HAUPTPROGRAMM
# ---------------------------------------------------------
if __name__ == "__main__":
    try:
        if len(sys.argv) > 1:
            sprint_names_in = [
                p.strip() for p in " ".join(sys.argv[1:]).split(",") if p.strip()
            ]
        else:
            raw = input(
                "Sprint-Namen kommasepariert (z.B. 'Sprint 30, Schnittstellen'): "
            ).strip()
            if not raw:
                sys.exit("Keine Sprint-Namen eingegeben.")
            sprint_names_in = [x.strip() for x in raw.split(",") if x.strip()]

        if not sprint_names_in:
            sys.exit("Keine Sprint-Namen eingegeben.")
        ids, logs, not_found, details = resolve_sprint_names(sprint_names_in)
        print("\n[Auflösung Sprintnamen -> IDs]")
        for line in logs:
            print("  ", line)

        if not ids:
            sys.exit("Keine gültigen Sprint-IDs gefunden.")
        if not_found:
            sys.exit(f"Sprints nicht gefunden: {', '.join(not_found)}")
        mode = (
            input("Export-Modus: [N]ormal oder [S]napshot (mit Burndown)? ")
            .strip()
            .lower()
        )
        is_snapshot = mode in {"s", "snapshot"}

        use_odoo = False
        if not is_snapshot:
            odoo_choice = (
                input("Odoo-Stunden abrufen? [J]a oder [N]ein: ").strip().lower()
            )
            use_odoo = odoo_choice in {"j", "ja", "y", "yes"}
        sprint_names, durations, goals, start_map = build_sprint_details(ids)
        print("[INFO] Hole Issues …" + (" (mit Changelog)" if is_snapshot else ""))
        issues, jql = fetch_issues(ids, FIELDS, include_changelog=is_snapshot)
        print(f"[OK] {len(issues)} Issues gefunden")
        print(f"[INFO] JQL: {jql}")
        excl = {k.strip().upper() for k in EXCLUDE_KEYS if k.strip()}
        if excl:
            before = len(issues)
            issues = [it for it in issues if it.get("key", "").upper() not in excl]
            if before > len(issues):
                print(f"[INFO] {before - len(issues)} Tickets ausgeschlossen")

        sort_issues(issues)

        if not issues:
            print("Keine Issues gefunden.")
        elif is_snapshot:
            rows = [issue_to_row(it, ids, start_map, {}) for it in issues]
            metrics = calculate_metrics(rows)
            new_tickets = [r for r in rows if r.get("added_after_start")]
            print(f"[INFO] {len(new_tickets)} neue Tickets seit Sprint-Start gefunden")
            write_snapshot(sprint_names, metrics, new_tickets, ids)
        else:
            EXPORT_DIR.mkdir(parents=True, exist_ok=True)
            suffix = "with_odoo" if use_odoo else "only_jira"
            out_file = EXPORT_DIR / f"{create_filename(sprint_names)}_{suffix}.xlsx"
            write_export(
                issues,
                str(out_file),
                sprint_names,
                durations,
                goals,
                ids,
                start_map,
                use_odoo,
            )
            print(f"[OK] Excel exportiert: {out_file}")

    except KeyboardInterrupt:
        print("\nAbgebrochen.")


# ------------------------------------------------
# Jira Sprint Export – wichtigste Funktionen
# ------------------------------------------------
# api_get()              : Jira API GET-Request mit Authentifizierung
# list_sprints()         : Alle Sprints eines Boards auflisten
# get_sprint_info()      : Sprint-Details (Name, Start, Ende, Ziel) abrufen
# fetch_issues()         : Issues für Sprint-IDs laden (mit optionalem Changelog)
#
# resolve_sprint_names() : Sprint-Namen zu IDs auflösen
# build_sprint_details() : Sprint-Header-Informationen erstellen
#
# sort_issues()          : Issues nach Status, Priorität, Ticket-Nr. sortieren
# issue_to_row()         : Issue in Tabellenzeile umwandeln (mit Odoo-Stunden)
# check_added_after_start(): Prüft ob Ticket nach Sprint-Start hinzugefügt wurde
#
# calculate_stats()      : Ticket-Statistiken berechnen (Anzahl, Stunden)
# calculate_metrics()    : Tägliche Snapshot-Metriken für Burndown
#
# load_odoo_data()       : Odoo-Zeiterfassungsdaten laden und gruppieren
# write_export()         : Excel-Export mit Tickets, Statistiken, Dauertickets
# write_snapshot()        : Excel-Snapshot für Burndown-Chart erstellen/aktualisieren
