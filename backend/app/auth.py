from fastapi import APIRouter, Cookie, Depends, Header, Request, Response
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from . import auth_service
from .auth_service import Credentials, RecoveryComplete, RecoveryRequest, Registration
from .db import get_db
from .models import User

router = APIRouter(prefix="/auth", tags=["auth"])
passwords = PasswordHash.recommended()


def secret() -> str:
    return auth_service.secret()


def normalize_phone(value: str) -> str:
    return auth_service.normalize_phone(value=value)


def user_json(user: User) -> dict:
    return auth_service.user_json(user=user)


def current_user(
    access_token: str | None = Cookie(default=None), db: Session = Depends(get_db)
) -> User:
    return auth_service.current_user(access_token=access_token, db=db)


def optional_current_user(
    access_token: str | None = Cookie(default=None), db: Session = Depends(get_db)
) -> User | None:
    return auth_service.optional_current_user(access_token=access_token, db=db)


def require_seller(user: User = Depends(current_user)) -> User:
    return auth_service.require_seller(user=user)


def csrf(
    request: Request,
    csrf_token: str | None = Cookie(default=None),
    x_csrf_token: str | None = Header(default=None),
) -> None:
    return auth_service.csrf(
        request=request, csrf_token=csrf_token, x_csrf_token=x_csrf_token
    )


def optional_csrf(
    request: Request,
    access_token: str | None = Cookie(default=None),
    csrf_token: str | None = Cookie(default=None),
    x_csrf_token: str | None = Header(default=None),
) -> None:
    return auth_service.optional_csrf(
        request=request,
        access_token=access_token,
        csrf_token=csrf_token,
        x_csrf_token=x_csrf_token,
    )


def issue(user: User, db: Session, response: Response) -> None:
    return auth_service.issue(user=user, db=db, response=response)


def check_attempts(db: Session, request: Request, operation: str, phone: str) -> None:
    return auth_service.check_attempts(
        db=db, request=request, operation=operation, phone=phone
    )


@router.post("/register", status_code=201)
def register(
    data: Registration,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    return auth_service.register(data=data, request=request, response=response, db=db)


@router.post("/login")
def login(
    data: Credentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    return auth_service.login(data=data, request=request, response=response, db=db)


@router.get("/me")
def me(user: User = Depends(current_user)) -> dict:
    return auth_service.me(user=user)


@router.post("/refresh", dependencies=[Depends(csrf)])
def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> dict:
    return auth_service.refresh(response=response, refresh_token=refresh_token, db=db)


@router.post("/logout", dependencies=[Depends(csrf)])
def logout(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> dict:
    return auth_service.logout(response=response, refresh_token=refresh_token, db=db)


def check_origin(request: Request) -> None:
    return auth_service.check_origin(request=request)


@router.post("/recovery/request")
def request_recovery(
    data: RecoveryRequest, request: Request, db: Session = Depends(get_db)
) -> dict:
    return auth_service.request_recovery(data=data, request=request, db=db)


@router.post("/recovery/complete")
def complete_recovery(
    data: RecoveryComplete, request: Request, db: Session = Depends(get_db)
) -> dict:
    return auth_service.complete_recovery(data=data, request=request, db=db)
