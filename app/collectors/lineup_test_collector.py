from app.database.connection import SessionLocal

from app.database.models import (
    Lineup,
    Player,
    Match
)


class LineupTestCollector:


    def collect(self):

        session = SessionLocal()


        match = (
            session.query(Match)
            .first()
        )


        players = (
            session.query(Player)
            .all()
        )


        for player in players:

            lineup = Lineup(

                match_id=match.id,

                player_id=player.id,

                position=player.position,

                starter=True,

                formation="4-3-3"

            )

            session.add(lineup)


        session.commit()

        session.close()


        print(
            "Lineup inserita correttamente"
        )