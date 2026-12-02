"""One-off farm catalog import; dry-run by default, never imports inventory."""

import argparse
import hashlib
import json
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.app.db import engine
from backend.app.inventory_lock import lock_inventory
from backend.app.models import AuditEvent, Bush, Plot, User, Variety

PREFIX = "FARM-20261202-"
EVENT = "FARM_CATALOG_IMPORT"


def fail(message):
    raise SystemExit(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--actor-id", type=int, required=True)
    parser.add_argument(
        "--apply", action="store_true", help="Commit instead of rollback"
    )
    args = parser.parse_args()
    raw = args.manifest.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    manifest = json.loads(raw)
    rows = manifest["varieties"]
    if (
        len(rows) != 35
        or [v["index"] for v in rows] != list(range(1, 36))
        or len({v["name"] for v in rows}) != 35
        or sum(v["bushes"] for v in rows) != 322
        or sum(bool(v["active"]) for v in rows) != 26
        or [v["active"] for v in rows] != [True] * 26 + [False] * 9
        or manifest["plot_codes"] != ["1", "2"]
        or manifest["bushes_plot_2_per_variety"] != 2
        or any(v["bushes"] < 2 or Decimal(str(v["price"])) <= 0 for v in rows)
    ):
        fail("Invalid manifest: expected 35 varieties, 26 active, and 322 bushes")
    if engine.dialect.name != "postgresql":
        fail("PostgreSQL required")
    print(f"Manifest SHA-256: {digest}; mode: {'APPLY' if args.apply else 'DRY RUN'}")
    with Session(engine) as db:
        # The advisory locks are transaction-scoped and disappear on rollback/commit.
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": 4918285727482})
        lock_inventory(db)
        actor = db.get(User, args.actor_id)
        if actor is None or actor.role != "SELLER":
            fail("Actor must be an existing seller")
        plots = {
            p.code: p
            for p in db.scalars(select(Plot).where(Plot.code.in_(["1", "2"]))).all()
        }
        if set(plots) != {"1", "2"}:
            fail("Required plots 1 and 2 do not exist")
        names = [v["name"] for v in rows]
        existing = {
            v.name: v
            for v in db.scalars(select(Variety).where(Variety.name.in_(names))).all()
        }
        bushes = {
            b.code: b
            for b in db.scalars(
                select(Bush).where(Bush.code.startswith(PREFIX, autoescape=True))
            ).all()
        }
        audits = db.scalars(
            select(AuditEvent).where(
                AuditEvent.event == EVENT, AuditEvent.reason.contains(digest)
            )
        ).all()
        if existing or bushes or audits:
            if len(existing) != 35 or len(bushes) != 322 or len(audits) != 1:
                fail("Partial or conflicting prior import: no data changed")
            for row in rows:
                variety = existing[row["name"]]
                for field in ("color", "description", "photo_url", "active"):
                    if getattr(variety, field) != row[field]:
                        fail(f"Prior import drift: {row['name']} {field}")
                if variety.price != Decimal(str(row["price"])):
                    fail(f"Prior import drift: {row['name']} price")
                for n in range(1, row["bushes"] + 1):
                    code = f"{PREFIX}V{row['index']:02d}-B{n:03d}"
                    bush = bushes.get(code)
                    plot = plots["2" if n <= 2 else "1"]
                    if (
                        not bush
                        or bush.variety_id != variety.id
                        or bush.plot_id != plot.id
                        or not bush.active
                    ):
                        fail(f"Prior import drift: {code}")
            audit = audits[0]
            if (
                audit.actor_user_id != args.actor_id
                or audit.target_user_id != args.actor_id
            ):
                fail("Prior audit actor differs")
            print("Already imported exactly: 35 varieties, 322 bushes; no changes")
            db.rollback()
            return
        for row in rows:
            variety = Variety(
                name=row["name"],
                color=row["color"],
                price=Decimal(str(row["price"])),
                description=row["description"],
                photo_url=row["photo_url"],
                active=row["active"],
            )
            db.add(variety)
            db.flush()
            for n in range(1, row["bushes"] + 1):
                db.add(
                    Bush(
                        code=f"{PREFIX}V{row['index']:02d}-B{n:03d}",
                        plot_id=plots["2" if n <= 2 else "1"].id,
                        variety_id=variety.id,
                        active=True,
                    )
                )
        db.add(
            AuditEvent(
                actor_user_id=actor.id,
                target_user_id=actor.id,
                event=EVENT,
                reason=f"Импорт каталога по поручению владельца; SHA-256 манифеста {digest}; 35 сортов, 322 куста. Распределение кустов по сортам и участкам условное; цены назначены при заполнении.",
            )
        )
        db.flush()
        count = db.scalar(
            select(func.count(Bush.id)).where(
                Bush.code.startswith(PREFIX, autoescape=True)
            )
        )
        if count != 322:
            fail("Incorrect inserted bush count; transaction rolled back")
        if args.apply:
            db.commit()
            print(
                "Committed: 35 varieties (26 active), 322 bushes (plot 1: 252, plot 2: 70), one audit event"
            )
        else:
            db.rollback()
            print(
                "Rolled back dry-run: 35 varieties (26 active), 322 bushes (plot 1: 252, plot 2: 70), one audit event"
            )


if __name__ == "__main__":
    main()
