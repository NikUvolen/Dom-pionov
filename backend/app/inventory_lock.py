from sqlalchemy import text
from sqlalchemy.orm import Session


def lock_inventory(db: Session) -> None:
    """Serialize inventory transactions for the small-farm deployment."""
    if db.bind and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": 4918285727481})
