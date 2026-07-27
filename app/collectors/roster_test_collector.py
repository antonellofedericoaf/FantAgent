from app.database.connection import SessionLocal

from app.database.models import Player, Team


class RosterTestCollector:


    def collect(self, team_name):

        session = SessionLocal()


        team = (
            session.query(Team)
            .filter_by(name=team_name)
            .first()
        )


        if not team:
            print("Squadra non trovata")
            return


        roster = [

            {
                "name": "Alex Meret",
                "position": "GK",
                "role": "GK",
                "depth_order": 1
            },

            {
                "name": "Elia Caprile",
                "position": "GK",
                "role": "GK",
                "depth_order": 2
            },

            {
                "name": "Giovanni Di Lorenzo",
                "position": "RB",
                "role": "RB",
                "depth_order": 1
            },

            {
                "name": "Alessandro Buongiorno",
                "position": "CB",
                "role": "CB",
                "depth_order": 1
            },

            {
                "name": "Amir Rrahmani",
                "position": "CB",
                "role": "CB",
                "depth_order": 1
            },

            {
                "name": "Scott McTominay",
                "position": "CM",
                "role": "CM",
                "depth_order": 1
            },

            {
                "name": "Stanislav Lobotka",
                "position": "DM",
                "role": "DM",
                "depth_order": 1
            },

            {
                "name": "Khvicha Kvaratskhelia",
                "position": "LW",
                "role": "LW",
                "depth_order": 1
            },

            {
                "name": "Romelu Lukaku",
                "position": "ST",
                "role": "ST",
                "depth_order": 1
            },

            {
                "name": "Matteo Politano",
                "position": "RW",
                "role": "RW",
                "depth_order": 1
            }

        ]


        for item in roster:

            existing = (
                session.query(Player)
                .filter_by(
                    name=item["name"],
                    team_id=team.id
                )
                .first()
            )


            if existing:

                existing.role = item["role"]
                existing.position = item["position"]
                existing.depth_order = item["depth_order"]

            else:

                player = Player(

                    name=item["name"],

                    position=item["position"],

                    role=item["role"],

                    depth_order=item["depth_order"],

                    team_id=team.id

                )

                session.add(player)


        session.commit()

        session.close()


        print(
            "Rosa caricata correttamente"
        )