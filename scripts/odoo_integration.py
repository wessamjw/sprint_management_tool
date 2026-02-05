#!/usr/bin/env python3

# ---------------------------------------------------------
#  ODOO TIMESHEET INTEGRATION
# ---------------------------------------------------------

from datetime import datetime, date
import xmlrpc.client
import re


# ---------------------------------------------------------
#  KONFIGURATION
# ---------------------------------------------------------
ODOO_URL = "xx.de/"
ODOO_DB = "xxx"
ODOO_USERNAME = "xxx"
ODOO_API_KEY = "xxx"
ODOO_PROJECT_ID = 2186


# ---------------------------------------------------------
# Datum eingeben
# ---------------------------------------------------------
def get_user_start_date():
    user_input = input("Odoo STARTDATUM (TT.MM.JJJJ): ").strip()
    return datetime.strptime(user_input, "%d.%m.%Y").date()


def get_user_end_date():
    user_input = input("Odoo ENDDATUM (TT.MM.JJJJ, leer = heute): ").strip()
    if user_input:
        return datetime.strptime(user_input, "%d.%m.%Y").date()
    return date.today()


# ---------------------------------------------------------
# Verbindung zu Odoo
# ---------------------------------------------------------
def connect_odoo(url, db, username, api_key):
    url = url.rstrip("/")
    common = xmlrpc.client.ServerProxy(f"{url}/xmlrpc/2/common")
    uid = common.authenticate(db, username, api_key, {})
    if not uid:
        raise Exception("Odoo API key authentication failed")
    models = xmlrpc.client.ServerProxy(f"{url}/xmlrpc/2/object")
    return models, uid, api_key


# ---------------------------------------------------------
# Timesheets holen
# ---------------------------------------------------------
def fetch_odoo_timesheets(models, uid, password, project_id, date_start, date_end):
    domain = [
        ("project_id", "=", project_id),
        ("date", ">=", date_start.isoformat()),
        ("date", "<=", date_end.isoformat()),
    ]
    return models.execute_kw(
        ODOO_DB,
        uid,
        password,
        "account.analytic.line",
        "search_read",
        [domain],
        {"fields": ["name", "unit_amount"]},
    )


# ---------------------------------------------------------
# Stunden pro Ticket gruppieren
# ---------------------------------------------------------
def process_timesheet_entries(timesheets, dauer_keys, sprint_keys=None):
    hours_sprint = {}
    hours_dauer = {}
    hours_non_sprint = {}
    hours_misc = 0.0

    for ts in timesheets:
        text = ts.get("name", "")
        hours = float(ts.get("unit_amount") or 0)

        # Muster für Ticket-Nummern: DRDDBU2-XXXX
        m = re.match(r"^\s*(DRDDBU2-\d+)", text, re.IGNORECASE)
        if not m:
            hours_misc += hours
            continue

        ticket = m.group(1).upper()

        if ticket in dauer_keys:
            hours_dauer[ticket] = hours_dauer.get(ticket, 0) + hours
            continue
        # Sprintticket
        hours_sprint[ticket] = hours_sprint.get(ticket, 0) + hours

        # Ticket nicht im Sprint
        if sprint_keys and ticket not in sprint_keys:
            hours_non_sprint[ticket] = hours_non_sprint.get(ticket, 0) + hours

    return hours_sprint, hours_misc, hours_dauer, hours_non_sprint


# ---------------------------------------------------------
# HAUPTFUNKTION
# ---------------------------------------------------------
def get_odoo_hours_by_ticket(
    sprint_start_map=None,
    date_start=None,
    date_end=None,
    ask_for_dates=True,
    sprint_ticket_keys=None,
):
    """Holt Odoo-Stunden und gruppiert sie (Sprint / Dauertickets / Rest)."""
    from jira_sprint_export import DAUER_TICKET_KEYS

    # -----------------------------------------------------
    # DATUM FESTLEGEN
    # -----------------------------------------------------
    if ask_for_dates:
        date_start = get_user_start_date()
        date_end = get_user_end_date()

    # -----------------------------------------------------
    # ODOO DATEN ABFRAGEN
    # -----------------------------------------------------
    try:
        print("[INFO] Verbinde mit Odoo…")
        models, uid, password = connect_odoo(
            ODOO_URL, ODOO_DB, ODOO_USERNAME, ODOO_API_KEY
        )

        print("[INFO] Lade Timesheets…")
        timesheets = fetch_odoo_timesheets(
            models, uid, password, ODOO_PROJECT_ID, date_start, date_end
        )

        # -------------------------------------------------
        # TIMESHEETS GRUPPIEREN
        # -------------------------------------------------
        return process_timesheet_entries(
            timesheets, DAUER_TICKET_KEYS, sprint_ticket_keys
        )

    except Exception as e:
        print("[WARNUNG] Odoo Fehler:", e)
        return {}, 0.0, {}, {}


# ------------------------------------------------
# Odoo – wichtigste Funktionen
# ------------------------------------------------
# get_user_start_date() : Startdatum vom Benutzer (TT.MM.JJJJ)
# get_user_end_date()   : Enddatum vom Benutzer oder heute
#
# connect_odoo()        : Verbindet mit Odoo über XML-RPC
# fetch_odoo_timesheets(): Holt Timesheets für Projekt + Zeitraum
#
# process_timesheet_entries():
#       Gruppiert Odoo-Stunden nach:
#       - Sprinttickets
#       - Dauertickets (aus Jira übernommen)
#       - Nicht-Sprint Tickets
#       - Sonstige Einträge (kein Ticketpattern)
#
# get_odoo_hours_by_ticket():
#       Hauptfunktion für Jira:
#       - Datum bestimmen (User oder automatisch)
#       - Timesheets laden
#       - Stunden gruppieren
