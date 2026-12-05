from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app import planning
from backend.app.db import Base
from backend.app.models import Bush, Plot, Variety


def test_plan_lifecycle_and_stale_writes():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        variety = Variety(name="Сорт", color="pink", price=100, active=False)
        plot = Plot(code="A")
        db.add_all([variety, plot])
        db.flush()
        db.add(Bush(code="B", plot_id=plot.id, variety_id=variety.id))
        db.commit()
        plan = planning.create(
            planning.PlanCreate(
                year=2027,
                start_date=date(2027, 5, 1),
                end_date=date(2027, 8, 1),
                per_bush=Decimal(5000),
            ),
            db,
        )
        assert plan["bush_count"] == 1
        token = plan["draft_token"]
        row = planning.PlanRow(
            variety_id=variety.id,
            opening_stems=0,
            planned_cut_stems=10,
            planned_sold_stems=9,
            revenue_override=Decimal(6000),
        )
        invalid = row.model_copy(update={"planned_sold_stems": 11})
        with pytest.raises(HTTPException) as error:
            planning.patch(
                plan["id"], planning.PlanPatch(draft_token=token, rows=[invalid]), db
            )
        assert error.value.status_code == 422
        db.rollback()
        changed = planning.patch(
            plan["id"], planning.PlanPatch(draft_token=token, rows=[row]), db
        )
        with pytest.raises(HTTPException):
            planning.patch(
                plan["id"], planning.PlanPatch(draft_token=token, rows=[row]), db
            )
        first = planning.approve(
            plan["id"],
            planning.TokenInput(draft_token=changed["draft_token"]),
            db,
            None,
        )
        assert Decimal(first["planned_revenue"]) == Decimal(6000)
        draft = planning.revision(
            plan["id"], planning.RevisionInput(base_version=1), db
        )
        row.revenue_override = Decimal(7000)
        changed = planning.patch(
            plan["id"],
            planning.PlanPatch(draft_token=draft["draft_token"], rows=[row]),
            db,
        )
        planning.approve(
            plan["id"],
            planning.TokenInput(draft_token=changed["draft_token"]),
            db,
            None,
        )
        assert Decimal(
            planning.version(plan["id"], 1, db)["planned_revenue"]
        ) == Decimal(6000)
