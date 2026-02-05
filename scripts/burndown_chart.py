import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from openpyxl import load_workbook
from datetime import datetime


# ------------------------------------------------
# 1) Excel einlesen
# ------------------------------------------------
def read_snapshot(path):
    wb = load_workbook(path, read_only=True)
    sheet = wb["Snapshot"]

    # Sprint-Ende aus A2
    sprint_end = datetime.strptime(
        sheet["A2"].value.replace("Sprint-Ende:", "").strip(), "%d.%m.%Y"
    )

    # Datenzeilen lesen (ab Zeile 5)
    rows = [row for row in sheet.iter_rows(min_row=5, values_only=True) if row[0]]

    sprint_name = str(rows[0][1])  # Spalte B
    total_hours = max(int(r[2]) for r in rows if r[2])  # Spalte C
    data = [(r[0], int(r[4])) for r in rows]  # Datum + Verbleibende Stunden (Spalte E)

    wb.close()
    return data, sprint_end, total_hours, sprint_name


# ------------------------------------------------
# 2) Diagramm zeichnen
# ------------------------------------------------
def plot_burndown(data, sprint_end, total_hours, sprint_name):
    dates, remaining = zip(*data)

    plt.figure(figsize=(12, 6))

    # Tatsächlich (ROT)
    plt.plot(
        dates,
        remaining,
        marker="o",
        linestyle="-",
        color="red",
        linewidth=1.5,
        label="Tatsächlich",
    )

    # Ideal-Linie: Total → 0
    plt.plot(
        [dates[0], sprint_end],
        [total_hours, 0],
        color="grey",
        linestyle="--",
        linewidth=1.5,
        label="Ideal",
    )

    # Alle Datumswerte anzeigen
    ax = plt.gca()
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m"))
    plt.xticks(rotation=45)

    plt.ylabel("Verbleibende Stunden")
    plt.xlabel("Datum")
    plt.title(f"Burndown Chart – {sprint_name}")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.show()


# ------------------------------------------------
# 3) Aufruf
# ------------------------------------------------
data, sprint_end, total_hours, sprint_name = read_snapshot(
    "../snapshots/YOUR_SPRINT_SNAPSHOT.xlsx"
)
plot_burndown(data, sprint_end, total_hours, sprint_name)


# ------------------------------------------------
# Matplotlib (Plot-Bibliothek)
# ------------------------------------------------
# plt.figure()          : Neues Diagramm erstellen
# plt.plot()            : Linie zeichnen
# plt.gca()             : Aktuelle Achse holen
# plt.legend()          : Legende einblenden, rechts oben
# plt.xlabel()          : X-Achse beschriften
# plt.ylabel()          : Y-Achse beschriften
# plt.title()           : Titel setzen
# plt.grid()            : Gitternetz anzeigen
# plt.xticks()          : X-Achse drehen/anpassen
# plt.tight_layout()    : Alles ordentlich anordnen
# plt.show()            : Diagramm anzeigen
#
# mdates.DayLocator()   : Jeden Tag anzeigen
# mdates.DateFormatter(): Datum formatieren (z. B. 24.11)

# ------------------------------------------------
# openpyxl (Excel einlesen)
# ------------------------------------------------
# load_workbook()       : Excel-Datei öffnen
# wb["Snapshot"]        : Arbeitsblatt "Snapshot" auswählen
# sheet["A2"].value     : Inhalt der Zelle A2 lesen
# sheet.iter_rows()     : Zeilen aus Excel durchlaufen
