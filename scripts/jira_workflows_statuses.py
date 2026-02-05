#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# ---------------------------------------------------------
#  JIRA WORKFLOWS AND STATUSES EXPORT
# ---------------------------------------------------------

import sys
import requests
from pathlib import Path

# ---------------------------------------------------------
#  KONFIGURATION
# ---------------------------------------------------------
JIRA_BASE = "xxxx"
JIRA_PAT = "xxxxx"
PROJECT_KEY = "DRDDBU2"

# ---------------------------------------------------------
#  HTTP SESSION
# ---------------------------------------------------------
session = requests.Session()
# Try Bearer token first (Jira Cloud/Data Center API token)
session.headers.update(
    {"Accept": "application/json", "Authorization": f"Bearer {JIRA_PAT}"}
)


# ---------------------------------------------------------
#  API FUNKTIONEN
# ---------------------------------------------------------
def api_get(path, **params):
    """
    Perform a Jira API GET request with authentication.

    @param path: API endpoint path
    @type path: str
    @param params: Query parameters
    @type params: dict
    @return: JSON response data
    @rtype: dict
    """
    r = session.get(f"{JIRA_BASE}{path}", params=params, timeout=90)
    if r.status_code == 401:
        print(f"[FEHLER] 401 Unauthorized bei Endpunkt: {path}")
        print(f"[INFO] Response: {r.text[:200]}")
        sys.exit("[401] Unauthorized – PAT prüfen.")
    if r.status_code != 200:
        print(f"[WARNUNG] Status {r.status_code} bei Endpunkt: {path}")
        print(f"[INFO] Response: {r.text[:200]}")
    r.raise_for_status()
    return r.json()


def get_project_statuses(project_key):
    """
    Retrieve all statuses used in a project.

    @param project_key: The project key (e.g., "DRDDBU2")
    @type project_key: str
    @return: List of status information dictionaries
    @rtype: list
    """
    try:
        data = api_get(f"/rest/api/2/project/{project_key}/statuses")
        return data
    except Exception as e:
        print(f"[FEHLER] Fehler beim Abrufen der Projekt-Status: {e}")
        return []


def get_all_workflows():
    """
    Retrieve all workflows from Jira.

    @return: List of workflow information
    @rtype: list
    """
    try:
        # Try different workflow endpoints
        # First try the workflow search endpoint
        try:
            data = api_get("/rest/api/2/workflow/search")
            if isinstance(data, dict) and "values" in data:
                return data["values"]
            return data if isinstance(data, list) else []
        except:
            # Fallback to project workflows
            try:
                data = api_get(f"/rest/api/2/project/{PROJECT_KEY}")
                project_id = data.get("id")
                if project_id:
                    # Get workflows for this project
                    workflows_data = api_get(
                        f"/rest/api/2/project/{project_id}/statuses"
                    )
                    # Extract unique workflows from statuses
                    workflows = []
                    for issue_type in workflows_data:
                        workflows.append(
                            {
                                "name": issue_type.get("name", ""),
                                "id": issue_type.get("id", ""),
                                "description": f"Workflow for {issue_type.get('name', '')}",
                            }
                        )
                    return workflows
            except:
                pass
        return []
    except Exception as e:
        print(f"[FEHLER] Fehler beim Abrufen der Workflows: {e}")
        return []


def get_all_statuses():
    """
    Retrieve all available statuses in Jira.

    @return: List of status information
    @rtype: list
    """
    try:
        data = api_get("/rest/api/2/status")
        return data
    except Exception as e:
        print(f"[FEHLER] Fehler beim Abrufen aller Status: {e}")
        return []


def get_workflow_details(workflow_name):
    """
    Retrieve detailed information about a specific workflow.

    @param workflow_name: Name of the workflow
    @type workflow_name: str
    @return: Workflow details including transitions
    @rtype: dict
    """
    try:
        data = api_get(f"/rest/api/2/workflow", workflowName=workflow_name)
        return data
    except Exception as e:
        print(f"[FEHLER] Fehler beim Abrufen der Workflow-Details: {e}")
        return {}


# ---------------------------------------------------------
#  AUSGABE FUNKTIONEN
# ---------------------------------------------------------
def print_project_statuses(project_key):
    """
    Print all statuses used in the project, grouped by issue type.
    Only status names are displayed, without descriptions.

    @param project_key: The project key
    @type project_key: str
    @return: None
    @rtype: NoneType
    """
    print("\n" + "=" * 80)
    print(f"PROJEKT STATUSES: {project_key}")
    print("=" * 80)

    statuses_data = get_project_statuses(project_key)

    if not statuses_data:
        print("Keine Status-Daten gefunden.")
        return

    all_status_names = set()

    for issue_type_info in statuses_data:
        issue_type_name = issue_type_info.get("name", "Unbekannt")
        statuses = issue_type_info.get("statuses", [])

        print(f"\n--- Issue Type: {issue_type_name} ---")
        for status in statuses:
            status_name = status.get("name", "")
            if status_name:
                all_status_names.add(status_name)
                print(f"  • {status_name}")

    print(f"\n--- Alle eindeutigen Status ({len(all_status_names)}) ---")
    for status_name in sorted(all_status_names):
        print(f"  • {status_name}")


def print_all_workflows():
    """
    Print all workflows available in Jira.

    @return: None
    @rtype: NoneType
    """
    print("\n" + "=" * 80)
    print("ALLE WORKFLOWS")
    print("=" * 80)

    workflows_data = get_all_workflows()

    if not workflows_data:
        print("Keine Workflow-Daten gefunden.")
        return

    # Handle different response formats
    workflows = workflows_data
    if isinstance(workflows_data, dict):
        workflows = workflows_data.get("values", workflows_data.get("workflows", []))

    print(f"\nAnzahl Workflows: {len(workflows)}\n")

    for workflow in workflows:
        workflow_name = workflow.get("name", "Unbekannt")
        workflow_id = workflow.get("id", "")
        workflow_description = workflow.get("description", "")

        print(f"• {workflow_name}")
        if workflow_id:
            print(f"  ID: {workflow_id}")
        if workflow_description:
            print(f"  Beschreibung: {workflow_description}")
        print()


def print_all_statuses():
    """
    Print all available statuses in Jira.
    Only status names are displayed, without descriptions.

    @return: None
    @rtype: NoneType
    """
    print("\n" + "=" * 80)
    print("ALLE VERFÜGBAREN STATUS")
    print("=" * 80)

    statuses = get_all_statuses()

    if not statuses:
        print("Keine Status-Daten gefunden.")
        return

    print(f"\nAnzahl Status: {len(statuses)}\n")

    # Group by category
    by_category = {}
    for status in statuses:
        category = status.get("statusCategory", {})
        category_name = category.get("name", "Unbekannt") if category else "Unbekannt"
        if category_name not in by_category:
            by_category[category_name] = []
        status_name = status.get("name", "")
        if status_name:
            by_category[category_name].append(status_name)

    for category_name, status_list in sorted(by_category.items()):
        print(f"\n--- Kategorie: {category_name} ({len(status_list)} Status) ---")
        for status_name in sorted(status_list):
            print(f"  • {status_name}")


def export_to_lists(project_key):
    """
    Export all workflows and statuses to structured lists.

    @param project_key: The project key
    @type project_key: str
    @return: Dictionary containing all lists
    @rtype: dict
    """
    result = {
        "project_key": project_key,
        "project_statuses": [],
        "all_workflows": [],
        "all_statuses": [],
    }

    # Project statuses
    statuses_data = get_project_statuses(project_key)
    for issue_type_info in statuses_data:
        issue_type_name = issue_type_info.get("name", "Unbekannt")
        statuses = issue_type_info.get("statuses", [])

        for status in statuses:
            result["project_statuses"].append(
                {
                    "issue_type": issue_type_name,
                    "status_id": status.get("id", ""),
                    "status_name": status.get("name", ""),
                    "status_description": status.get("description", ""),
                    "status_category": (
                        status.get("statusCategory", {}).get("name", "")
                        if status.get("statusCategory")
                        else ""
                    ),
                }
            )

    # All workflows
    workflows_data = get_all_workflows()
    workflows = workflows_data
    if isinstance(workflows_data, dict):
        workflows = workflows_data.get("values", workflows_data.get("workflows", []))

    for workflow in workflows:
        result["all_workflows"].append(
            {
                "workflow_id": workflow.get("id", ""),
                "workflow_name": workflow.get("name", "Unbekannt"),
                "workflow_description": workflow.get("description", ""),
            }
        )

    # All statuses
    statuses = get_all_statuses()
    for status in statuses:
        category = status.get("statusCategory", {})
        result["all_statuses"].append(
            {
                "status_id": status.get("id", ""),
                "status_name": status.get("name", ""),
                "status_description": status.get("description", ""),
                "status_category": category.get("name", "") if category else "",
            }
        )

    return result


# ---------------------------------------------------------
#  HAUPTPROGRAMM
# ---------------------------------------------------------
if __name__ == "__main__":
    try:
        print(f"\n[INFO] Verbinde mit Jira: {JIRA_BASE}")
        print(f"[INFO] Projekt: {PROJECT_KEY}\n")

        # Test authentication first
        print("[INFO] Teste Authentifizierung...")
        try:
            test_data = api_get(f"/rest/api/2/project/{PROJECT_KEY}")
            print(
                f"[OK] Authentifizierung erfolgreich. Projekt: {test_data.get('name', 'N/A')}"
            )
        except Exception as e:
            print(f"[FEHLER] Authentifizierung fehlgeschlagen: {e}")
            sys.exit(1)

        # Export all data to lists
        print("\n[INFO] Lade Workflows und Status...")
        data = export_to_lists(PROJECT_KEY)

        # Print project statuses
        print_project_statuses(PROJECT_KEY)

        # Print all workflows
        print_all_workflows()

        # Print all statuses
        print_all_statuses()

        # Summary
        print("\n" + "=" * 80)
        print("ZUSAMMENFASSUNG")
        print("=" * 80)
        print(f"Projekt Statuses (nach Issue Type): {len(data['project_statuses'])}")
        print(f"Alle Workflows: {len(data['all_workflows'])}")
        print(f"Alle verfügbaren Status: {len(data['all_statuses'])}")
        print("=" * 80)

        # Print structured lists
        print("\n\n" + "=" * 80)
        print("STRUKTURIERTE LISTEN")
        print("=" * 80)

        print("\n--- Projekt Statuses Liste (nur Namen) ---")
        unique_statuses = set()
        for item in data["project_statuses"]:
            status_name = item["status_name"]
            if status_name:
                unique_statuses.add(status_name)
        for status_name in sorted(unique_statuses):
            print(f"  • {status_name}")

        print("\n--- Alle Workflows Liste (nur Namen) ---")
        for item in data["all_workflows"]:
            workflow_name = item["workflow_name"]
            if workflow_name:
                print(f"  • {workflow_name}")

        print("\n--- Alle Status Liste (nur Namen) ---")
        unique_all_statuses = set()
        for item in data["all_statuses"]:
            status_name = item["status_name"]
            if status_name:
                unique_all_statuses.add(status_name)
        for status_name in sorted(unique_all_statuses):
            print(f"  • {status_name}")

    except KeyboardInterrupt:
        print("\nAbgebrochen.")
    except Exception as e:
        print(f"\n[FEHLER] {e}")
        import traceback

        traceback.print_exc()
