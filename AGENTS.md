# Codex Agents Guide — dom_pionov

This document describes the structure, domain rules, and subagent roles for Codex in the **dom_pionov** project, based on **ТЗ v2.0** (`docs/TZ_Dom_pionov_v2.md`).

---

## 1. Domain Context & Core Constraints

**AIS «Дом пионов»** is an automated system for a family-owned peony farm in Irkutsk:
- **Core Operations**: Peony cultivation accounting (plots/bushes/varieties), cut flower batches stored at ~+4 °C, flower loss tracking, bouquet assembly (materials: white/pink ribbons, packaging), client orders, and manual payment verification (cash / bank transfer).
- **Architecture**: Modular monolith — FastAPI backend, Vue 3 frontend (client showcase + seller admin panel), PostgreSQL, Redis + Celery worker for asynchronous Telegram notifications.
- **Strict Guidelines**:
  1. **Server-Side Authority**: All prices, stem quantities, reservation checks, and status transitions are validated strictly on the server.
  2. **No Mocking in Production**: Real DB operations, real errors, and real audit logs. Never simulate successful payments, messages, or reports.
  3. **Data Integrity**: Non-negative stocks and reservations (`reserve <= stock`). Historical sales imports do not decrement active inventory.
  4. **Layer Separation**: Routers (auth & contract) -> Services (transactions & business rules) -> Models (SQLAlchemy ORM) -> Schemas (Pydantic v2).
  5. **Privacy & Security**: Order assembly photos and sensitive buyer details are stored with authenticated access, never exposed in public directories.

---

## 2. Subagent Configuration

Subagents are configured in `.codex/config.toml` and `.codex/agents/`:

| Subagent | Role | Model | Thinking | Mode |
|---|---|---|---|---|
| `frontend-subagents` | Vue 3, TypeScript, Vite, Pinia, Three.js (3D constructor), ECharts (reports) | `gpt-6.1-terra` | `low` | Workspace Write |
| `backend-subagents` | FastAPI, SQLAlchemy 2.0, PostgreSQL, Alembic, Celery, aiogram 3 | `gpt-6.1-terra` | `low` | Workspace Write |
| `code-reviewer` | Impartial diff audit, business invariants, security, migrations, contracts | `gpt-6.1-sol` | `high` | Read-only |

*(Singular aliases `frontend-subagent` and `backend-subagent` are also supported)*.

---

## 3. Business Rules Reference

- **Order Status Lifecycle**:
  `created` → `prepayment_pending` → `prepayment_confirmed` → `assembling` → `assembled` → `delivery_pending` → `completed` (or `cancelled`).
- **Inventory & Reservations**:
  Reservation of stems occurs upon prepayment confirmation (or pre-order policy). Cancelled orders release reservations. Losses from storage (+4 °C) are registered through explicit loss records.
- **Bouquet Assembly & Materials**:
  Assembly begins after prepayment. Materials (ribbons, packaging) are deducted per established norms. A photo of the assembled bouquet is attached before delivery/pickup.
- **Reporting**:
  Reports are generated on demand via dynamic DB queries, exportable to PDF (`reportlab`) and XLSX (`openpyxl`).

---

## 4. Standard Project Commands

### Backend (`uv`):
```bash
# Run tests
uv run pytest

# Lint and formatting checks
uv run ruff check .
uv run ruff format --check .

# Type checking
uv run mypy src

# Database migrations
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "description"

# Celery worker (when running tasks)
uv run celery -A app.worker.celery_app worker -l info
```

### Frontend (`npm` / `pnpm`):
```bash
# Type checking and build
npm run type-check
npm run build

# Linting
npm run lint
```

---

## 5. Subagent Collaboration Rules

1. **Coordination**:
   - The primary Codex session orchestrates work across tasks.
   - For UI views, Three.js 3D bouquet constructor, Pinia stores, or ECharts dashboards, invoke `frontend-subagents`.
   - For domain modules (catalog, orders, inventory, cultivation, payments, reports, Telegram bot/worker), invoke `backend-subagents`.
   - Before committing code or finalizing tasks, invoke `code-reviewer` to audit the diff.

2. **Boundaries**:
   - `frontend-subagents` does not modify database models or server business services; formulate API requirements for the backend.
   - `backend-subagents` does not write frontend markup or Vue components.
   - `code-reviewer` operates strictly in **read-only** mode, modifying no code and running no destructive commands.
