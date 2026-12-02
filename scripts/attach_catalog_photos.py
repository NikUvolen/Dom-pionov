"""Attach reviewed photo links to the original farm catalog, atomically."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.db import engine
from backend.app.inventory_lock import lock_inventory
from backend.app.models import AuditEvent, User, Variety

EVENT = "FARM_CATALOG_PHOTOS"


def fail(message: str) -> None:
    raise SystemExit(message)


def https_url(value: object) -> bool:
    if not isinstance(value, str) or not value or value != value.strip():
        return False
    parsed = urlsplit(value)
    return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--actor-id", type=int, required=True)
    parser.add_argument("--apply", action="store_true", help="Commit the changes")
    args = parser.parse_args()

    catalog_raw = args.catalog.read_bytes()
    photos_raw = args.manifest.read_bytes()
    catalog = json.loads(catalog_raw)
    manifest = json.loads(photos_raw)
    catalog_hash = hashlib.sha256(catalog_raw).hexdigest()
    photos_hash = hashlib.sha256(photos_raw).hexdigest()
    if manifest.get("source_catalog_sha256") != catalog_hash:
        fail("Catalog hash differs from photo manifest")
    catalog_rows = catalog.get("varieties", [])
    photo_rows = manifest.get("photos", [])
    if len(catalog_rows) != 35 or len(photo_rows) != 35:
        fail("Expected exactly 35 catalog and photo rows")
    base = {row["name"]: row for row in catalog_rows}
    photos = {row["name"]: row for row in photo_rows}
    if len(base) != 35 or len(photos) != 35 or set(base) != set(photos):
        fail("Catalog and photo names must match uniquely")
    for name, row in photos.items():
        if not https_url(row.get("photo_url")) or not https_url(row.get("source_url")):
            fail(f"HTTPS photo and source URLs required: {name}")
        if row.get("match") not in {"exact", "illustrative"}:
            fail(f"Invalid photo match: {name}")
        caption = row.get("caption")
        if row["match"] == "illustrative" and (
            not isinstance(caption, str) or not caption.strip()
        ):
            fail(f"Illustrative photo requires a caption: {name}")
        if caption is not None and not isinstance(caption, str):
            fail(f"Invalid caption: {name}")
        if base[name].get("photo_url") is not None:
            fail(f"Original catalog already has a photo: {name}")
    if engine.dialect.name != "postgresql":
        fail("PostgreSQL required")
    print(
        f"Photo manifest SHA-256: {photos_hash}; mode: {'APPLY' if args.apply else 'DRY RUN'}"
    )

    with Session(engine, autoflush=False) as db:
        lock_inventory(db)
        actor = db.get(User, args.actor_id)
        if actor is None or actor.role != "SELLER":
            fail("Actor must be an existing seller")
        varieties = {
            v.name: v for v in db.scalars(select(Variety).with_for_update()).all()
        }
        if set(varieties) != set(base):
            fail("Database catalog differs from original 35 names")
        audits = db.scalars(
            select(AuditEvent).where(
                AuditEvent.event == EVENT, AuditEvent.reason.contains(photos_hash)
            )
        ).all()
        if len(audits) > 1:
            fail("Duplicate photo import audits")
        changes = []
        for name, row in photos.items():
            variety = varieties[name]
            old_description = base[name]["description"]
            new_description = old_description
            if row.get("caption") and row["caption"].strip():
                new_description = f"{old_description} {row['caption'].strip()}".strip()
            if variety.photo_url not in (None, row["photo_url"]):
                fail(f"Existing photo differs: {name}")
            if variety.description not in (old_description, new_description):
                fail(f"Existing description differs: {name}")
            if (
                variety.photo_url != row["photo_url"]
                or variety.description != new_description
            ):
                changes.append((variety, row["photo_url"], new_description))
        if audits and changes:
            fail("Photo audit exists but catalog has partial or changed data")
        if not changes:
            if len(audits) != 1:
                fail("Photos already present without matching audit")
            print("Already attached exactly: no changes")
            return
        if any(
            v.photo_url is not None or v.description != base[v.name]["description"]
            for v, _, _ in changes
        ):
            fail("Partial or conflicting prior photo import")
        if len(changes) != 35:
            fail("Partial or conflicting prior photo import")
        exact = sum(row["match"] == "exact" for row in photo_rows)
        illustrative = len(photo_rows) - exact
        print(
            f"Planned: {len(changes)} photo links, exact={exact}, illustrative={illustrative}"
        )
        if not args.apply:
            print("Dry run complete: no rows changed")
            return
        for variety, url, description in changes:
            variety.photo_url = url
            variety.description = description
        db.add(
            AuditEvent(
                actor_user_id=actor.id,
                target_user_id=actor.id,
                event=EVENT,
                reason=(
                    f"Ссылки на фотографии каталога; SHA-256 манифеста {photos_hash}; "
                    f"сортов: {len(changes)}, точных: {exact}, иллюстративных: {illustrative}."
                ),
            )
        )
        db.commit()
        print("Committed photo links and one audit event")


if __name__ == "__main__":
    main()
