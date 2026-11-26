import unicodedata
from collections import Counter
from datetime import date

from sqlalchemy import text

from app.database.connection import SessionLocal


class TransferService:

    PREVIOUS_SEASON = "2025-2026"
    CURRENT_SEASON = "2026-2027"
    CONFIRMED_PREVIOUS_TEAMS = {
        "kolo muani randal": "PSG",
        "diego moreira": "Strasbourg",
        "alajbegovic kerim": "Red Bull Salzburg",
        "badiashile benoit": "Chelsea",
        "costantino favasuli": "Catanzaro",
    }
    CONFIRMED_INCOMING = (
        {
            "date": "2026-08-22",
            "player": "Badiashile Benoit",
            "from_team": "Chelsea",
            "to_team": "Napoli",
            "source": "Lega Serie A",
            "type": "Prestito",
        },
    )

    def _api_transfers(self, limit):
        from app.services.api_football_dataset_store import ApiFootballDatasetStore
        from app.normalization.season import football_season_from_date
        from app.normalization.team_names import canonical_team_name
        season=football_season_from_date(date.today())
        db=SessionLocal()
        try:
            raw=db.execute(text("SELECT payload,local_player_id FROM api_football_datasets WHERE kind='transfers' AND season=:season"),{'season':season}).mappings().all()
            if not raw:return None
            clubs={canonical_team_name(row[0]['team']['name']) for row in db.execute(text("SELECT payload FROM api_football_datasets WHERE kind='squad' AND league_id=135 AND season=:season"),{'season':season})}
            flags={r['player_id']:r['eligible'] for r in db.execute(text('SELECT player_id,eligible FROM player_serie_a_status WHERE season=:season'),{'season':season}).mappings()}
            names=dict(db.execute(text('SELECT id,name FROM players')).all())
        finally:db.close()
        unique={}
        for row in raw:
            player=row['payload'].get('player') or {}
            for move in row['payload'].get('transfers') or []:
                when=move.get('date') or ''
                if not f"{season[:4]}-07-01" <= when <= date.today().isoformat():continue
                origin=(move.get('teams') or {}).get('out') or {}
                destination=(move.get('teams') or {}).get('in') or {}
                if not ({canonical_team_name(origin.get('name')),canonical_team_name(destination.get('name'))}&clubs):continue
                # Free-agent records sometimes put the player's name into teams.in.
                names_for_player=[player.get('name'),names.get(row['local_player_id'])]
                origin=self._clean_side(origin,names_for_player,move.get('type'),False)
                destination=self._clean_side(destination,names_for_player,move.get('type'),True)
                if origin.get('id') is not None and origin.get('id')==destination.get('id'):continue
                key=(player.get('id'),when,origin.get('id') or origin.get('name'),destination.get('id') or destination.get('name'))
                eligible=flags.get(row['local_player_id'])
                unique[key]={'date':when,'player':names.get(row['local_player_id'],player.get('name')),
                    'player_id':row['local_player_id'],'from_team':origin.get('name'),'to_team':destination.get('name'),
                    'source':'API-Football','type':move.get('type') or 'Trasferimento','active':eligible is True,
                    'serie_a_eligible':eligible,'from_season':f"{int(season[:4])-1}-{season[:4]}",'to_season':season}
        return sorted(unique.values(),key=lambda row:row['date'],reverse=True)[:limit]

    @classmethod
    def _clean_side(cls,side,player_names,move_type,destination):
        side=dict(side)
        if side.get('id') is not None:return side
        if 'free agent' in str(move_type).casefold():
            side['name']='Svincolato'
            return side
        identity=cls._identity(side.get('name'))
        player_identity=any(identity and identity==cls._identity(name) for name in player_names if name)
        if player_identity or not side.get('name'):
            side['name']='Svincolato' if destination and 'free agent' in str(move_type).casefold() else 'Squadra non indicata'
        return side

    @staticmethod
    def _identity(name):
        normalized = unicodedata.normalize(
            "NFKD", name or ""
        ).encode("ascii", "ignore").decode().casefold()
        return " ".join(sorted(normalized.split()))

    @staticmethod
    def _best(rows):
        return max(
            rows,
            key=lambda row: (
                row.get("appearances", 0) or 0,
                row.get("last_seen_on") or row.get("first_seen_on"),
                row.get("first_seen_on"),
                row.get("confidence", 0) or 0,
            ),
        )

    def list(self, limit=500):
        provider = self._api_transfers(limit)
        if provider is not None:
            return provider
        db = SessionLocal()
        try:
            previous_rows = db.execute(text(
                """
                SELECT p.name, t.name AS team, pts.source,
                       pts.first_seen_on, pts.last_seen_on,
                       pts.appearances, pts.confidence
                FROM player_team_seasons pts
                JOIN players p ON p.id = pts.player_id
                JOIN teams t ON t.id = pts.team_id
                WHERE pts.season = :season
                  AND pts.appearances >= 2
                UNION ALL
                SELECT p.name, es.team_name AS team, es.source,
                       DATE '2025-07-01' AS first_seen_on,
                       DATE '2026-06-30' AS last_seen_on,
                       es.appearances, CAST(es.identity_confidence AS VARCHAR) AS confidence
                FROM player_external_season_stats es
                JOIN players p ON p.id = es.player_id
                WHERE es.season = :season
                  AND es.appearances >= 2
                  AND es.verification_status = 'verified'
                  AND es.source = 'api_football'
                """
            ), {"season": self.PREVIOUS_SEASON}).mappings().all()
            appearance_rows = db.execute(text(
                """
                SELECT p.name, m.home_team, m.away_team
                FROM appearances a
                JOIN players p ON p.id = a.player_id
                JOIN matches m ON m.id = a.match_id
                WHERE m.football_season = :season
                  AND COALESCE(m.competition_scope, 'club') = 'club'
                  AND a.played = TRUE
                """
            ), {"season": self.PREVIOUS_SEASON}).mappings().all()
            current_rows = db.execute(text(
                """
                SELECT p.name, t.name AS team,
                       p.external_source AS source,
                       COALESCE(m.first_seen_on, CURRENT_DATE)
                           AS first_seen_on,
                       COALESCE(m.last_seen_on, CURRENT_DATE)
                           AS last_seen_on,
                       0 AS appearances, 0 AS confidence
                FROM players p
                JOIN teams t ON t.id = p.team_id
                LEFT JOIN player_team_memberships m
                  ON m.player_id = p.id
                 AND m.team_id = p.team_id
                 AND m.is_active = TRUE
                WHERE p.status = 'ACTIVE'
                  AND p.external_source = 'diretta'
                """
            )).mappings().all()

            previous_by_identity = {}
            current_by_identity = {}
            for row in previous_rows:
                previous_by_identity.setdefault(
                    self._identity(row["name"]), []
                ).append(dict(row))

            appearances_by_identity = {}
            names_by_identity = {}
            for row in appearance_rows:
                identity = self._identity(row["name"])
                names_by_identity[identity] = row["name"]
                counter = appearances_by_identity.setdefault(
                    identity, Counter()
                )
                if row["home_team"]:
                    counter[row["home_team"]] += 1
                if row["away_team"]:
                    counter[row["away_team"]] += 1
            for identity, counter in appearances_by_identity.items():
                if not counter:
                    continue
                team, sample = counter.most_common(1)[0]
                previous_by_identity.setdefault(
                    identity, []
                ).append({
                    "name": names_by_identity[identity],
                    "team": team,
                    "source": "presenze 2025/2026",
                    "first_seen_on": date(2025, 7, 1),
                    "last_seen_on": date(2026, 6, 30),
                    "appearances": sample,
                    "confidence": "observed",
                })

            for row in current_rows:
                identity = self._identity(row["name"])
                current_by_identity.setdefault(
                    identity, []
                ).append(dict(row))
                confirmed = self.CONFIRMED_PREVIOUS_TEAMS.get(
                    identity
                )
                if confirmed and identity not in previous_by_identity:
                    previous_by_identity[identity] = [{
                        "name": row["name"],
                        "team": confirmed,
                        "source": "confermato",
                        "first_seen_on": date(2025, 7, 1),
                        "last_seen_on": date(2026, 6, 30),
                        "appearances": 2,
                        "confidence": "confirmed",
                    }]

            transfers = []
            shared = (
                set(previous_by_identity)
                & set(current_by_identity)
            )
            for identity in shared:
                previous = self._best(
                    previous_by_identity[identity]
                )
                current = self._best(
                    current_by_identity[identity]
                )
                if (
                    previous["team"].casefold()
                    == current["team"].casefold()
                ):
                    continue
                observed_on = (
                    current["first_seen_on"] or date.today()
                )
                transfers.append({
                    "date": observed_on.isoformat(),
                    "player": current["name"],
                    "from_team": previous["team"],
                    "to_team": current["team"],
                    "source": previous["source"],
                    "type": "Cambio squadra",
                    "active": True,
                    "from_season": self.PREVIOUS_SEASON,
                    "to_season": self.CURRENT_SEASON,
                })

            existing = {
                self._identity(row["player"]) for row in transfers
            }
            for confirmed in self.CONFIRMED_INCOMING:
                if self._identity(confirmed["player"]) in existing:
                    continue
                transfers.append({
                    **confirmed,
                    "active": True,
                    "from_season": self.PREVIOUS_SEASON,
                    "to_season": self.CURRENT_SEASON,
                })

            transfers.sort(
                key=lambda row: (row["date"], row["player"]),
                reverse=True,
            )
            return transfers[:limit]
        finally:
            db.close()
