"""Read missed-chance counters from existing local archives. Never performs HTTP."""
from sqlalchemy import text
from app.analysis.vt90_import_policy import normalize_fixture
from app.services.vt90_draft_store import Vt90DraftStore


def local_missed_chances(connection, season):
    result = {(row[0], row[1]): row[2] for row in connection.execute(text("""
        SELECT id_giocatore,id_partita,MAX(raw_count) FROM vt90_review_drafts
        WHERE season=:season AND stat_key='bigChanceMissed'
          AND id_giocatore IS NOT NULL AND id_partita IS NOT NULL
        GROUP BY id_giocatore,id_partita
    """), {"season": season})}
    archives = connection.execute(text(
        "SELECT facts FROM vt90_review_fixture_cache WHERE season=:season"),
        {"season": season}).scalars().all()
    if not archives:
        return result
    store = Vt90DraftStore()
    players = store.local_players(connection, season)
    fixtures = dict(connection.execute(text(
        "SELECT source_event_id,match_id FROM vt90_sofa_fixture_links")).all())
    identities = dict(connection.execute(text(
        "SELECT source_player_id,player_id FROM vt90_sofa_player_links")).all())
    for raw in archives:
        fixture = normalize_fixture(raw)
        for fact in fixture["big_chances"]:
            match, player, _ = store.resolve(fixture, fact, players, fixtures, identities)
            if match is not None and player is not None:
                result[player, match] = fact["count"]
    return result
