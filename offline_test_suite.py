from pathlib import Path
import runpy


TESTS = (
    "availability_normalization_test.py",
    "season_normalization_test.py",
    "team_resolver_test.py",
    "team_roster_parser_test.py",
    "fixture_parser_test.py",
    "player_stats_parser_test.py",
    "player_movement_stats_parser_test.py",
    "match_event_parser_test.py",
    "injury_history_parser_test.py",
    "browser_lifecycle_test.py",
    "cli_collect_filters_test.py",
    "player_summary_test.py",
    "player_ranking_test.py",
    "starter_probability_test.py",
    "probable_lineup_test.py",
    "prediction_evaluation_test.py",
    "team_analysis_test.py",
    "data_quality_test.py",
)


for test in TESTS:
    path = Path(test)
    print(f"[TEST] {path.name}")
    runpy.run_path(str(path), run_name="__main__")

print(f"[OK] {len(TESTS)} test offline superati")
