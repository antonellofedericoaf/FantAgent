from app.database.connection import SessionLocal

from app.database.models import (
    Player,
    Appearance,
    PlayerScore
)


class PlayerScoreEngine:


    def calculate(self, player_id):

        session = SessionLocal()

        try:

            player = (
                session.query(Player)
                .filter_by(id=player_id)
                .first()
            )


            if not player:

                return None


            appearances = (
                session.query(Appearance)
                .filter_by(
                    player_id=player_id,
                    played=True,
                )
                .all()
            )


            if not appearances:

                return None


            total_matches = len(appearances)


            total_minutes = sum(
                a.minutes
                for a in appearances
            )


            starts = sum(
                1
                for a in appearances
                if a.starter
            )


            goals = sum(
                a.goals
                for a in appearances
            )


            assists = sum(
                a.assists
                for a in appearances
            )


            starter_probability = (
                starts / total_matches
            )


            minutes_average = (
                total_minutes / total_matches
            )


            fantasy_index = (

                starter_probability * 50

                +

                min(minutes_average / 90, 1) * 30

                +

                min(goals * 5, 10)

                +

                min(assists * 5, 10)

            )


            score = PlayerScore(

                player_id=player.id,

                matches=total_matches,

                minutes=total_minutes,

                starter_probability=starter_probability,

                fantasy_index=fantasy_index,

                source="FantAgent Engine v1"

            )


            session.add(score)

            session.commit()


            return {

                "player": player.name,

                "matches": total_matches,

                "minutes": total_minutes,

                "minutes_average": round(
                    minutes_average,
                    1
                ),

                "starter_probability": round(
                    starter_probability * 100,
                    1
                ),

                "goals": goals,

                "assists": assists,

                "fantasy_index": round(
                    fantasy_index,
                    1
                )

            }


        except Exception:

            session.rollback()

            raise


        finally:

            session.close()
