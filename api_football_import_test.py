from app.services.api_football_import_service import ApiFootballImportService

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
rows = ApiFootballImportService._incident_player_stats(incidents, False)
assert rows[ApiFootballImportService._name("Casadei Cesare")]["minutes"] == 53
assert rows[ApiFootballImportService._name("Reserve Two")]["minutes"] == 12
assert rows[ApiFootballImportService._name("Starter One")]["minutes"] == 37
print("[OK] API-Football ignora il minuto sentinella degli eventi period")