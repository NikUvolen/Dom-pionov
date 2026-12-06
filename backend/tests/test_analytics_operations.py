from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.db import Base
from backend.app.extensions.analytics_operations import (
    preorder_recommendation_rows,
    sold_by_plot,
)


def test_empty_operations():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        filters = {"start": date(2026, 1, 1), "end": date(2026, 12, 31)}
        assert preorder_recommendation_rows(db, filters) == []
        assert sold_by_plot(db, filters) == []
