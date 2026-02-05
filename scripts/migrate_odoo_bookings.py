#!/usr/bin/env python3

# ---------------------------------------------------------
#  ODOO BUCHUNGEN MIGRATION
#  Altes Projekt (818) -> Neues Projekt (2186)
# ---------------------------------------------------------

from datetime import date
import xmlrpc.client


# ---------------------------------------------------------
#  KONFIGURATION
# ---------------------------------------------------------
ODOO_URL = "xxxx.de/"
ODOO_DB = "xx"
ODOO_USERNAME = "xxx"
ODOO_API_KEY = "xxx"

OLD_PROJECT_ID = 920
NEW_PROJECT_ID = 2167

# DIN Phase 2 IPAG
# TASK_MAPPING = {
#     36186: 39504,  # PM -> PM Kommunikation & Koordination
#     36185: 39505,  # Entwicklung -> Entwicklung
# }

# BEV Projekt
TASK_MAPPING = {
    23732: 39291,  # PM -> PM Kommunikation & Koordination
    24134: 39292,  # Entwicklung-Sprint -> Entwicklung
    23338: 39292,  # Entwicklung -> Entwicklung
}

DATE_START = "2026-01-01"


# ---------------------------------------------------------
#  ODOO VERBINDUNG
# ---------------------------------------------------------
def connect_odoo():
    url = ODOO_URL.rstrip("/")
    common = xmlrpc.client.ServerProxy(f"{url}/xmlrpc/2/common")
    uid = common.authenticate(ODOO_DB, ODOO_USERNAME, ODOO_API_KEY, {})
    if not uid:
        raise Exception("Odoo Authentifizierung fehlgeschlagen")
    models = xmlrpc.client.ServerProxy(f"{url}/xmlrpc/2/object")
    return models, uid, ODOO_API_KEY


# ---------------------------------------------------------
#  BUCHUNGEN LADEN
# ---------------------------------------------------------
def fetch_draft_bookings(models, uid, password):
    today = date.today().isoformat()

    # TEST: Nur eine spezifische ID laden
    # domain = [
    #     ("id", "=", 763506),
    #     ("project_id", "=", OLD_PROJECT_ID),
    #     ("validated_status", "=", "draft"),
    # ]
    domain = [
        ("project_id", "=", OLD_PROJECT_ID),
        ("validated_status", "=", "draft"),
        ("date", ">=", DATE_START),
        ("date", "<=", today),
    ]

    return models.execute_kw(
        ODOO_DB,
        uid,
        password,
        "account.analytic.line",
        "search_read",
        [domain],
        {"fields": ["id", "name", "date", "unit_amount", "task_id"]},
    )


# ---------------------------------------------------------
#  VORSCHAU
# ---------------------------------------------------------
def show_preview(bookings):
    print("\n" + "=" * 60)
    print("  VORSCHAU")
    print("=" * 60)
    print(f"  Zeitraum: {DATE_START} bis heute")
    print(f"  Projekt: {OLD_PROJECT_ID} -> {NEW_PROJECT_ID}")
    print(f"  Gefunden: {len(bookings)} Buchungen (Status: draft)")
    print("-" * 60)

    # task_counts = {36186: 0, 36185: 0}
    task_counts = {23732: 0, 24134: 0, 23338: 0}
    for b in bookings:
        task_id = b["task_id"][0] if b.get("task_id") else None
        if task_id in task_counts:
            task_counts[task_id] += 1

    print(f"  PM (36186 -> 39504): {task_counts[23732]} Buchungen")
    print(f"  Entwicklung (36185 -> 39505): {task_counts[24134]} Buchungen")
    print(f"  Entwicklung (36185 -> 39505): {task_counts[23338]} Buchungen")
    print("=" * 60)


# ---------------------------------------------------------
#  MIGRATION
# ---------------------------------------------------------
def migrate_bookings(models, uid, password, bookings):
    success = 0
    total = len(bookings)

    for i, b in enumerate(bookings, 1):
        old_task_id = b["task_id"][0] if b.get("task_id") else None
        new_task_id = TASK_MAPPING.get(old_task_id)

        if new_task_id:
            models.execute_kw(
                ODOO_DB,
                uid,
                password,
                "account.analytic.line",
                "write",
                [[b["id"]], {"project_id": NEW_PROJECT_ID, "task_id": new_task_id}],
            )
            success += 1

        if i % 10 == 0 or i == total:
            print(f"  Fortschritt: {i}/{total}")

    return success


# ---------------------------------------------------------
#  MAIN
# ---------------------------------------------------------
def main():
    print("\n[INFO] Verbinde mit Odoo...")
    models, uid, password = connect_odoo()

    print("[INFO] Lade Buchungen...")
    bookings = fetch_draft_bookings(models, uid, password)

    if not bookings:
        print("[INFO] Keine Buchungen gefunden.")
        return

    show_preview(bookings)

    response = input("\n  Migration durchführen? (y/n): ").strip().lower()
    if response != "y":
        print("[INFO] Abgebrochen.")
        return

    print("\n[INFO] Starte Migration...")
    success = migrate_bookings(models, uid, password, bookings)

    print(f"\n[INFO] Fertig! {success}/{len(bookings)} Buchungen migriert.")


if __name__ == "__main__":
    main()
