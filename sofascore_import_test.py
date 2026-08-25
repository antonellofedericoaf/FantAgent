from app.services.sofascore_import_service import SofascoreImportService

incidents = [
    {"incidentType": "period", "time": 999, "text": "PEN"},
    {
        "incidentType": "substitution",
        "time": 37,
        "isHome": False,
        "playerIn": {"name": "Casadei Cesare"},
        "playerOut": {"name": "Starter One"},
    },
    {
        "incidentType": "substitution",
        "time": 78,
        "isHome": False,
        "playerIn": {"name": "Reserve Two"},
        "playerOut": {"name": "Starter Two"},
    },
]
rows = SofascoreImportService._incident_player_stats(incidents, False)
assert rows[SofascoreImportService._name("Casadei Cesare")]["minutes"] == 53
assert rows[SofascoreImportService._name("Reserve Two")]["minutes"] == 12
assert rows[SofascoreImportService._name("Starter One")]["minutes"] == 37
print("[OK] SofaScore ignora il minuto sentinella degli eventi period")