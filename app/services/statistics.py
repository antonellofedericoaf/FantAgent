from app.database.connection import SessionLocal
from app.database.models import (
    Player,
    Appearance
)


def player_statistics(team_name):

    session = SessionLocal()

    results = []


    players = session.query(Player).all()


    for player in players:

        appearances = (
            session.query(Appearance)
            .filter_by(
                player_id=player.id,
                played=True,
            )
            .all()
        )


        if appearances:

            minutes = sum(
                a.minutes
                for a in appearances
            )

            goals = sum(
                a.goals
                for a in appearances
            )

            assists = sum(
                a.assists
                for a in appearances
            )

            starts = sum(
                1
                for a in appearances
                if a.starter
            )


            results.append(
                {
                    "player": player.name,
                    "minutes": minutes,
                    "goals": goals,
                    "assists": assists,
                    "starts": starts
                }
            )


    session.close()

    return results
