import os
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


engine = create_engine(
    os.environ.get(
        "DATABASE_URL", "postgresql+psycopg://pionov:pionov@localhost:5432/pionov"
    ),
    pool_size=int(os.environ.get("DB_POOL_SIZE", "3")),
    max_overflow=int(os.environ.get("DB_MAX_OVERFLOW", "2")),
    pool_timeout=10,
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db() -> Generator[Session]:
    with SessionLocal() as session:
        yield session
