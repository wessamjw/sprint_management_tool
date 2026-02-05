# Sprint Management

Tools zum Exportieren von Sprint-Daten aus Jira und Erstellen von Burndown-Charts mit Odoo-Integration.

## Ordnerstruktur

```
sprint_management/
├── scripts/
│   ├── jira_sprint_export.py
│   ├── burndown_chart.py
│   └── odoo_integration.py
├── snapshots/          # Generierte XLSX-Snapshots
└── exports/            # Generierte Export-Dateien
```

## Verwendung

### Sprint-Export

```bash
python3 scripts/jira_sprint_export.py "Sprint 31"
python3 scripts/jira_sprint_export.py "Sprint 31, Schnittstellen"
```

### Burndown-Chart

```bash
python3 scripts/burndown_chart.py
```

## Konfiguration

API-Credentials in `scripts/jira_sprint_export.py` und `scripts/odoo_integration.py` anpassen.
