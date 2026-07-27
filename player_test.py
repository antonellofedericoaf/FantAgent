from app.database.connection import SessionLocal
from app.database.models import Player


session = SessionLocal()


players = session.query(Player).all()


for p in players:

    print(
        p.name,
        p.position,
        p.role,
        p.depth_order,
        p.status
    )


session.close()