import hashlib
import logging
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from .core import now
from .db import DATA_DIR, SessionLocal, engine
from .models import Base
from .routers import admin, insights, inventory, payroll, pos, rooms
from .services.payroll_seed import ensure_payroll
from .routers.inventory import ensure_masters
from .routers.rooms import ensure_room_charges, ensure_room_types
from .seed import seed

log = logging.getLogger("apple")
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
BACKUP_DIR = DATA_DIR / "backups"


def _web_stamp() -> str:
    f = FRONTEND_DIST / "index.html"
    return hashlib.md5(f.read_bytes()).hexdigest()[:10] if f.exists() else ""


BOOT_STAMP = _web_stamp()  # the web app version this server process started with


def auto_backup_loop():
    """One backup file per day, keep the last 30. Cheap insurance against disk failure."""
    BACKUP_DIR.mkdir(exist_ok=True)
    while True:
        try:
            target = BACKUP_DIR / f"apple-{now():%Y%m%d}.db"
            if not target.exists():
                with engine.connect() as c:
                    c.execute(text("VACUUM INTO :p"), {"p": str(target)})
                for old in sorted(BACKUP_DIR.glob("apple-*.db"))[:-30]:
                    old.unlink(missing_ok=True)
                log.info("Backup written: %s", target)
        except Exception:
            log.exception("Backup failed")
        time.sleep(3 * 3600)


def migrate():
    """Tiny upgrades for databases created by an older version (create_all never alters existing tables)."""
    with engine.begin() as c:
        cols = {r[1] for r in c.execute(text("PRAGMA table_info(categories)"))}
        if cols and "station" not in cols:
            c.execute(text("ALTER TABLE categories ADD COLUMN station VARCHAR(10) NOT NULL DEFAULT 'kitchen'"))
            # a category whose items are all prepared at the bar becomes a bar category
            c.execute(text("UPDATE categories SET station='bar' WHERE id IN (SELECT category_id FROM menu_items "
                           "GROUP BY category_id HAVING MIN(station)='bar' AND MAX(station)='bar')"))
        stay_cols = {r[1] for r in c.execute(text("PRAGMA table_info(stays)"))}
        if stay_cols and "cancel_reason" not in stay_cols:
            c.execute(text("ALTER TABLE stays ADD COLUMN cancel_reason VARCHAR(200) NOT NULL DEFAULT ''"))
        if stay_cols and "cancelled_by" not in stay_cols:
            c.execute(text("ALTER TABLE stays ADD COLUMN cancelled_by VARCHAR(80) NOT NULL DEFAULT ''"))
        pay_emp_cols = {r[1] for r in c.execute(text("PRAGMA table_info(pay_employees)"))}
        if pay_emp_cols and "monthly_salary" not in pay_emp_cols:
            c.execute(text("ALTER TABLE pay_employees ADD COLUMN monthly_salary FLOAT NOT NULL DEFAULT 0"))
        if pay_emp_cols and "required_daily_hours" not in pay_emp_cols:
            c.execute(text("ALTER TABLE pay_employees ADD COLUMN required_daily_hours FLOAT NOT NULL DEFAULT 6"))
        pay_emp_cols = {r[1] for r in c.execute(text("PRAGMA table_info(pay_employees)"))}
        if "monthly_salary" in pay_emp_cols:
            c.execute(text("""
                UPDATE pay_employees
                SET monthly_salary = COALESCE((
                    SELECT SUM(pa.amount)
                    FROM pay_amounts pa
                    JOIN pay_components pc ON pc.id = pa.component_id
                    WHERE pa.employee_id = pay_employees.id
                      AND pc.code IN ('basic', 'grade', 'allowance')
                      AND pc.period = 'monthly'
                ), 0)
                WHERE monthly_salary IS NULL OR monthly_salary = 0
            """))


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    migrate()
    with SessionLocal() as db:
        seed(db)
        ensure_masters(db)
        ensure_room_types(db)
        ensure_room_charges(db)
        ensure_payroll(db)
    threading.Thread(target=auto_backup_loop, daemon=True).start()
    yield


app = FastAPI(title="Apple Hotel & Restaurant", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"], allow_headers=["*"],
)
for r in (admin, rooms, pos, inventory, insights, payroll):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    # restart_needed: the web app was rebuilt after this server started, so the Python side may be older than the screens
    return {"ok": True, "time": now().isoformat(), "restart_needed": _web_stamp() != BOOT_STAMP}


# Serve the built React app from the same port, so staff only need one address.
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        f = (FRONTEND_DIST / path).resolve()
        if path and f.is_file() and FRONTEND_DIST in f.parents:
            return FileResponse(f)
        return FileResponse(FRONTEND_DIST / "index.html")
