import os
import re
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import csrf, current_user, require_seller
from .db import get_db
from .models import OrderPhoto, User
from .orders import owned

router = APIRouter(tags=["media"])


def resolve_media_path(key: str) -> Path:
    root = Path(os.getenv("PRIVATE_MEDIA_DIR", "/tmp/dom-pionov-media")).resolve()
    name = Path(key).name if Path(key).is_absolute() else key
    if not re.fullmatch(r"[0-9a-f]{64}", name):
        raise ValueError("Invalid media key")
    return root / name


@router.get("/orders/{id}/photos")
def photos(id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    owned(db, id, user)
    return [
        {"id": v.id, "url": f"/api/v1/media/{v.id}"}
        for v in db.scalars(select(OrderPhoto).where(OrderPhoto.order_id == id)).all()
    ]


@router.post("/orders/{id}/photos", dependencies=[Depends(csrf)])
def upload(
    id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_seller),
):
    owned(db, id, user)
    payload = file.file.read(10_000_001)
    if len(payload) > 10_000_000:
        raise HTTPException(413, "Файл слишком большой")
    from io import BytesIO

    try:
        im = Image.open(BytesIO(payload))
        im.verify()
        if im.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError()
    except UnidentifiedImageError, ValueError, OSError:
        raise HTTPException(422, "Недопустимый файл изображения") from None
    directory = Path(os.getenv("PRIVATE_MEDIA_DIR", "/tmp/dom-pionov-media"))
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / secrets.token_hex(32)
    path.write_bytes(payload)
    row = OrderPhoto(
        order_id=id,
        path=path.name,
        content_type={"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}[
            im.format
        ],
    )
    db.add(row)
    try:
        db.commit()
    except Exception:
        path.unlink(missing_ok=True)
        raise
    db.refresh(row)
    return {"id": row.id, "url": f"/api/v1/media/{row.id}"}


@router.get("/media/{id}")
def download(
    id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    photo = db.get(OrderPhoto, id)
    if not photo:
        raise HTTPException(404, "Фото не найдено")
    owned(db, photo.order_id, user)
    try:
        path = resolve_media_path(photo.path)
    except ValueError:
        raise HTTPException(404, "Фото не найдено") from None
    return FileResponse(
        path,
        media_type=photo.content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
