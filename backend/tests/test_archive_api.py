from datetime import date

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.db import Base
from backend.app.extensions import archive
from backend.app.models import User


def test_coverage_resets_on_date_change():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        user = User(phone="123", name="Seller", password_hash="x", role="SELLER")
        db.add(user)
        db.commit()
        archive.create_season(
            archive.SeasonInput(
                year=2020, start_date=date(2020, 5, 1), end_date=date(2020, 9, 1)
            ),
            db,
        )
        result = archive.coverage(
            2020, "SOLD_STEMS", archive.CoverageInput(confirmed=True), db, user
        )
        assert result["confirmed"]
        archive.edit_season(
            2020,
            archive.SeasonDates(start_date=date(2020, 5, 2), end_date=date(2020, 9, 1)),
            db,
        )
        assert not archive.list_seasons(db)[0]["coverage"]
        with pytest.raises(HTTPException):
            archive.coverage(
                2020, "UNKNOWN", archive.CoverageInput(confirmed=True), db, user
            )
