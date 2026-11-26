from pathlib import Path

from app.services.dashboard_service import DashboardService
from app.services.web_job_service import WebJobService
from app.web.main import app


paths = {route.path for route in app.routes}
assert "/" in paths
assert "/api/overview" in paths
assert "/api/teams" in paths
assert "/api/teams/{team_name}/analysis" in paths
assert "/api/teams/{team_name}/summary" in paths
assert "/api/leagues/{league_name}/summary" in paths
assert "/api/teams/{team_name}/matches" in paths
assert "/api/teams/{team_name}/season-matches" in paths
assert "/api/teams/{team_name}/fixtures" in paths
assert "/api/matches/{match_id}" in paths
assert "/api/players/{player_id}" in paths
assert "/api/jobs" in paths
assert "/api/jobs/{job_id}/cancel" in paths
assert "/api/jobs/cancel-all" in paths
assert "/api/commands" in paths

workflow = DashboardService.workflow([{
    "status": "completed",
}])
assert workflow[0]["status"] == "ready"
assert workflow[1]["status"] == "planned"
assert DashboardService._expected_teams(
    "Serie A", {"Inter": {}}, "running"
) == 20

assert (
    Path("app/web/static/index.html").read_text(
        encoding="utf-8"
    ).find("Tattica 90 · Football intelligence")
    >= 0
)
try:
    WebJobService().start("not-allowed", "2026-2027")
except ValueError:
    pass
else:
    raise AssertionError("Il job non consentito deve fallire.")
assert "summary" in WebJobService().catalog()
assert "api-football-stats" in WebJobService().catalog()
assert isinstance(WebJobService._import_processes(), set)
assert WebJobService.COMMANDS["resume-league"][-1] == "--resume"
assert WebJobService.COMMANDS["retry-league"][-2:] == (
    "--retries", "5",
)
dashboard_html = Path("app/web/static/index.html").read_text(
    encoding="utf-8"
)
assert 'data-kind="resume-league"' in dashboard_html
assert 'data-kind="retry-league"' in dashboard_html
assert 'data-kind="update-team"' in dashboard_html
assert 'id="import-team"' in dashboard_html
assert 'id="job-health"' in dashboard_html
assert WebJobService.STALE_AFTER_SECONDS == 20 * 60
assert WebJobService.MAX_RUNTIME_SECONDS == 8 * 60 * 60

print("[OK] dashboard web")
