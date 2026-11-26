from pathlib import Path
import os
import runpy


TESTS = (
    "availability_normalization_test.py",
    "season_normalization_test.py",
    "team_name_alias_test.py",
    "team_resolver_test.py",
    "team_roster_parser_test.py",
    "diretta_team_collector_test.py",
    "diretta_lineup_test.py",
    "fixture_parser_test.py",
    "player_stats_parser_test.py",
    "player_movement_stats_parser_test.py",
    "match_event_parser_test.py",
    "injury_history_parser_test.py",
    "injury_retention_test.py",
    "local_retention_test.py",
    "browser_lifecycle_test.py",
    "cli_collect_filters_test.py",
    "collection_retry_test.py",
    "transfer_prediction_test.py",
    "fotmob_tactical_parser_test.py",
    "schedule_load_test.py",
    "availability_events_test.py",
    "league_collection_test.py",
    "league_status_test.py",
    "incremental_collection_test.py",
    "disciplinary_parser_test.py",
    "rotation_validation_test.py",
    "player_summary_test.py",
    "summary_missing_minutes_test.py",
    "player_ranking_test.py",
    "starter_probability_test.py",
    "probable_lineup_test.py",
    "prediction_evaluation_test.py",
    "prediction_metrics_test.py",
    "model_comparison_test.py",
    "prediction_snapshot_test.py",
    "prediction_cycle_test.py",
    "prediction_cycle_runtime_test.py",
    "systemd_timer_test.py",
    "team_analysis_test.py",
    "data_quality_test.py",
    "data_freshness_test.py",
    "api_football_import_test.py",
    "api_football_league_import_test.py",
    "api_football_stats_test.py",
    "api_football_match_catalog_test.py",
    "team_match_service_test.py",
    "web_dashboard_test.py",
    "formation_history_test.py",
)
REQUIRED_FILES = {
    "season_normalization_test.py": (
        Path("network_captures/20260729_111353/initial_page.html"),
    ),
    "team_roster_parser_test.py": (Path("debug_diretta.html"),),
    "fixture_parser_test.py": (Path("debug_diretta.html"),),
    "player_stats_parser_test.py": (Path("network_captures/20260729_111353/initial_page.html"),),
    "player_movement_stats_parser_test.py": (Path("network_captures/20260729_111353/initial_page.html"),),
}

DB_INTEGRATION_TESTS = {"player_summary_test.py", "player_ranking_test.py"}

executed = 0
skipped = 0

for test in TESTS:
    path = Path(test)
    if not path.exists():
        print(f"[SKIP] {path.name}: file di test mancante")
        skipped += 1
        continue
    if test in DB_INTEGRATION_TESTS and os.getenv("RUN_DB_INTEGRATION") != "1":
        print(f"[SKIP] {path.name}: richiede RUN_DB_INTEGRATION=1")
        skipped += 1
        continue
    missing = [
        item for item in REQUIRED_FILES.get(test, ())
        if not item.exists()
    ]
    if missing:
        print(f"[SKIP] {path.name}: fixture mancante: {missing[0]}")
        skipped += 1
        continue
    print(f"[TEST] {path.name}")
    runpy.run_path(str(path), run_name="__main__")
    executed += 1

print(f"[OK] suite offline: {executed} eseguiti, {skipped} saltati")
