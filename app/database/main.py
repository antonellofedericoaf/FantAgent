from app.database.connection import engine
from app.database.models import Base


print("FantAgent starting...")


Base.metadata.create_all(engine)


print("Database initialized!")
