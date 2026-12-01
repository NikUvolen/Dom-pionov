from fastapi import APIRouter, Depends
from pydantic import BaseModel, StrictBool
from sqlalchemy.orm import Session

from .auth import csrf, current_user
from .db import get_db
from .models import User
from .notification_preferences_service import get_preferences, set_preferences

router = APIRouter(prefix="/auth", tags=["auth"])


class PreferencesInput(BaseModel):
    enabled: StrictBool


@router.get("/notifications")
def get_notifications(
    db: Session = Depends(get_db), user: User = Depends(current_user)
):
    return get_preferences(db, user.id)


@router.patch("/notifications", dependencies=[Depends(csrf)])
def update_notifications(
    data: PreferencesInput,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return set_preferences(db, user.id, data.enabled)
