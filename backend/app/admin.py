from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from . import admin_service
from .auth import csrf, require_seller
from .db import get_db
from .models import (
    User,
)
from .schemas import (
    BatchInput,
    BushInput,
    ForecastInput,
    LossInput,
    MaterialInput,
    PlotInput,
    ReceiptInput,
    VarietyInput,
)

router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_seller)]
)


def obj(value):
    return admin_service.obj(value=value)


def get_or_404(db, model, id):
    return admin_service.get_or_404(db=db, model=model, id=id)


@router.get("/varieties")
def varieties(db: Session = Depends(get_db)):
    return admin_service.varieties(db=db)


@router.post("/varieties", dependencies=[Depends(csrf)], status_code=201)
def add_variety(data: VarietyInput, db: Session = Depends(get_db)):
    return admin_service.add_variety(data=data, db=db)


@router.patch("/varieties/{id}", dependencies=[Depends(csrf)])
def change_variety(id: int, data: VarietyInput, db: Session = Depends(get_db)):
    return admin_service.change_variety(id=id, data=data, db=db)


@router.get("/plots")
def plots(db: Session = Depends(get_db)):
    return admin_service.plots(db=db)


@router.post("/plots", dependencies=[Depends(csrf)], status_code=201)
def add_plot(data: PlotInput, db: Session = Depends(get_db)):
    return admin_service.add_plot(data=data, db=db)


@router.get("/bushes")
def bushes(
    plot_id: int | None = None,
    variety_id: int | None = None,
    active: bool | None = None,
    db: Session = Depends(get_db),
):
    return admin_service.bushes(
        db=db, plot_id=plot_id, variety_id=variety_id, active=active
    )


@router.post("/bushes", dependencies=[Depends(csrf)], status_code=201)
def add_bush(data: BushInput, db: Session = Depends(get_db)):
    return admin_service.add_bush(data=data, db=db)


@router.get("/forecasts")
def forecasts(db: Session = Depends(get_db)):
    return admin_service.forecasts(db=db)


@router.post("/forecasts", dependencies=[Depends(csrf)], status_code=201)
def add_forecast(data: ForecastInput, db: Session = Depends(get_db)):
    return admin_service.add_forecast(data=data, db=db)


@router.get("/batches")
@router.get("/inventory")
def batches(db: Session = Depends(get_db)):
    return admin_service.batches(db=db)


@router.post("/batches", dependencies=[Depends(csrf)], status_code=201)
def add_batch(
    data: BatchInput,
    db: Session = Depends(get_db),
    actor: User = Depends(require_seller),
):
    return admin_service.add_batch(data=data, db=db, actor=actor)


@router.post("/batches/{id}/losses", dependencies=[Depends(csrf)])
def loss(
    id: int,
    data: LossInput,
    db: Session = Depends(get_db),
    actor: User = Depends(require_seller),
):
    return admin_service.loss(id=id, data=data, db=db, actor=actor)


@router.get("/materials")
def materials(db: Session = Depends(get_db)):
    return admin_service.materials(db=db)


@router.post("/materials", dependencies=[Depends(csrf)], status_code=201)
def add_material(data: MaterialInput, db: Session = Depends(get_db)):
    return admin_service.add_material(data=data, db=db)


@router.get("/materials/{id}/movements")
def material_movements(
    id: int,
    start: date | None = None,
    end: date | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return admin_service.material_movements(db, id, start, end, limit, offset)


@router.post("/materials/{id}/receipts", dependencies=[Depends(csrf)])
def receipt(
    id: int,
    data: ReceiptInput,
    db: Session = Depends(get_db),
    actor: User = Depends(require_seller),
):
    return admin_service.receipt(id=id, data=data, db=db, actor=actor)


@router.get("/material-norms")
def norms(db: Session = Depends(get_db)):
    return admin_service.norms(db=db)


@router.get("/customers")
def customers(db: Session = Depends(get_db)):
    return admin_service.customers(db=db)


@router.post("/users/{id}/verify-phone", dependencies=[Depends(csrf)])
def verify_phone(
    id: int,
    data: dict,
    db: Session = Depends(get_db),
    actor: User = Depends(require_seller),
):
    return admin_service.verify_phone(id=id, data=data, db=db, actor=actor)


from .schemas import NormInput, TemplateInput


@router.get("/bouquets")
def admin_bouquets(db: Session = Depends(get_db)):
    return admin_service.admin_bouquets(db=db)


@router.post("/bouquets", dependencies=[Depends(csrf)], status_code=201)
def add_bouquet(data: TemplateInput, db: Session = Depends(get_db)):
    return admin_service.add_bouquet(data=data, db=db)


@router.post("/material-norms", dependencies=[Depends(csrf)], status_code=201)
def add_norm(data: NormInput, db: Session = Depends(get_db)):
    return admin_service.add_norm(data=data, db=db)


from .schemas import SettingsInput


@router.get("/settings")
def settings(db: Session = Depends(get_db)):
    return admin_service.settings(db=db)


@router.patch("/settings", dependencies=[Depends(csrf)])
def update_settings(data: SettingsInput, db: Session = Depends(get_db)):
    return admin_service.update_settings(data=data, db=db)


@router.patch("/material-norms/{id}", dependencies=[Depends(csrf)])
def update_norm(id: int, data: NormInput, db: Session = Depends(get_db)):
    return admin_service.update_norm(id=id, data=data, db=db)


from .schemas import CustomerInput


@router.post("/customers", dependencies=[Depends(csrf)], status_code=201)
def add_customer(data: CustomerInput, db: Session = Depends(get_db)):
    return admin_service.add_customer(data=data, db=db)


@router.post("/forecasts/{id}/close", dependencies=[Depends(csrf)])
def close_forecast(
    id: int, db: Session = Depends(get_db), actor: User = Depends(require_seller)
):
    return admin_service.close_forecast(id=id, db=db, actor=actor)


from .schemas import LoyaltyRuleInput


@router.get("/loyalty-rules")
def get_loyalty_rules(db: Session = Depends(get_db)):
    return admin_service.get_loyalty_rules(db=db)


@router.put("/loyalty-rules", dependencies=[Depends(csrf)])
def set_loyalty_rules(data: list[LoyaltyRuleInput], db: Session = Depends(get_db)):
    return admin_service.set_loyalty_rules(data=data, db=db)


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    return admin_service.dashboard(db=db)


from .schemas import SeasonPlanInput


@router.get("/season-plans")
def season_plans(db: Session = Depends(get_db)):
    return admin_service.season_plans(db=db)


@router.post("/season-plans", dependencies=[Depends(csrf)], status_code=201)
def approve_season_plan(
    data: SeasonPlanInput,
    db: Session = Depends(get_db),
    actor: User = Depends(require_seller),
):
    return admin_service.approve_season_plan(data=data, db=db, actor=actor)


@router.patch("/bouquets/{id}", dependencies=[Depends(csrf)])
def update_bouquet(id: int, data: TemplateInput, db: Session = Depends(get_db)):
    return admin_service.update_bouquet(id=id, data=data, db=db)


@router.patch("/plots/{id}", dependencies=[Depends(csrf)])
def edit_plot(id: int, data: PlotInput, db: Session = Depends(get_db)):
    return admin_service.edit_plot(id=id, data=data, db=db)


@router.patch("/bushes/{id}", dependencies=[Depends(csrf)])
def edit_bush(id: int, data: BushInput, db: Session = Depends(get_db)):
    return admin_service.edit_bush(id=id, data=data, db=db)


@router.patch("/forecasts/{id}", dependencies=[Depends(csrf)])
def edit_forecast(id: int, data: ForecastInput, db: Session = Depends(get_db)):
    return admin_service.edit_forecast(id=id, data=data, db=db)


@router.patch("/materials/{id}", dependencies=[Depends(csrf)])
def edit_material(id: int, data: MaterialInput, db: Session = Depends(get_db)):
    return admin_service.edit_material(id=id, data=data, db=db)
