from datetime import date

from app.database.connection import SessionLocal
from app.database.models import (
    Team,
    Player,
    Match,
    Appearance,
    Source
)


class TestCollector:


    def collect(self, team_name):

        session = SessionLocal()

        try:

            # ----------------------------
            # TEAM
            # ----------------------------

            team = (
                session.query(Team)
                .filter_by(name=team_name)
                .first()
            )

            if not team:

                team = Team(
                    name=team_name,
                    country="Italy",
                    league="Serie A"
                )

                session.add(team)
                session.commit()

                session.refresh(team)


            # ----------------------------
            # PLAYERS
            # ----------------------------

            lukaku = (
                session.query(Player)
                .filter_by(name="Romelu Lukaku")
                .first()
            )

            if not lukaku:

                lukaku = Player(
                    name="Romelu Lukaku",
                    position="ST",
                    team_id=team.id
                )

                session.add(lukaku)


            politano = (
                session.query(Player)
                .filter_by(name="Matteo Politano")
                .first()
            )

            if not politano:

                politano = Player(
                    name="Matteo Politano",
                    position="RW",
                    team_id=team.id
                )

                session.add(politano)


            session.commit()

            session.refresh(lukaku)
            session.refresh(politano)


            # ----------------------------
            # MATCH
            # ----------------------------

            match = Match(

                date=str(date.today()),

                competition="Friendly",

                home_team=team_name,

                away_team="Test FC",

                home_score=2,

                away_score=0,

                is_friendly=True
            )


            session.add(match)

            session.commit()

            session.refresh(match)


            # ----------------------------
            # APPEARANCES
            # ----------------------------

            appearance_lukaku = Appearance(

                match_id=match.id,

                player_id=lukaku.id,

                starter=True,

                minutes=90,

                goals=1,

                assists=0
            )


            appearance_politano = Appearance(

                match_id=match.id,

                player_id=politano.id,

                starter=True,

                minutes=75,

                goals=0,

                assists=1
            )


            session.add_all(
                [
                    appearance_lukaku,
                    appearance_politano
                ]
            )


            # ----------------------------
            # SOURCE
            # ----------------------------

            source = (
                session.query(Source)
                .filter_by(name="Test Collector")
                .first()
            )


            if not source:

                source = Source(

                    name="Test Collector",

                    reliability=100

                )

                session.add(source)


            session.commit()


            print(
                f"✓ Dati inseriti per {team_name}"
            )


        except Exception as e:

            session.rollback()

            print(
                f"Errore collector: {e}"
            )

            raise


        finally:

            session.close()