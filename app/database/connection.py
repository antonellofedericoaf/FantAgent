import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base


load_dotenv()


DATABASE_URL = (
    f"postgresql://"
    f"{os.getenv('DB_USER')}:"
    f"{os.getenv('DB_PASSWORD')}@"
    f"{os.getenv('DB_HOST')}:"
    f"{os.getenv('DB_PORT')}/"
    f"{os.getenv('DB_NAME')}"
)


engine = create_engine(
    DATABASE_URL,
    echo=(
        os.getenv("SQL_ECHO", "false").lower()
        in {"1", "true", "yes"}
    )
)


SessionLocal = sessionmaker(
    bind=engine
)


Base = declarative_base()
