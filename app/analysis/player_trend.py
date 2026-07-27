from app.database.connection import SessionLocal

from app.database.models import (
    PlayerScore
)


class PlayerTrendEngine:


    def calculate(self, player_id):

        session = SessionLocal()


        scores = (
            session.query(PlayerScore)
            .filter_by(player_id=player_id)
            .order_by(
                PlayerScore.calculated_at.desc()
            )
            .limit(5)
            .all()
        )


        if not scores:

            session.close()

            return None


        values = [
            s.fantasy_index
            for s in scores
        ]


        last_score = values[0]


        average = (
            sum(values) / len(values)
        )


        variation = (
            (last_score - average)
            /
            average
        ) * 100


        if variation > 5:

            status = "IN CRESCITA"

        elif variation < -5:

            status = "IN CALO"

        else:

            status = "STABILE"



        session.close()


        return {

            "player_id": player_id,

            "last_score": round(
                last_score,
                1
            ),

            "average": round(
                average,
                1
            ),

            "variation": round(
                variation,
                2
            ),

            "status": status

        }