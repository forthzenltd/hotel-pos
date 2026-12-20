"""Login, current user, staff accounts, business settings, backup."""
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from ..core import (ROLE_MODULES, current_user, get_settings, hash_password, make_token, need, now, row,
                    set_settings, verify_password)
from ..db import get_db
from ..models import User

router = APIRouter(prefix="/api", tags=["admin"])


class LoginIn(BaseModel):
    username: str
    password: str


def user_out(u: User) -> dict:
    d = row(u)
    d.pop("password_hash", None)
    d["modules"] = ROLE_MODULES.get(u.role, [])
    return d


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    u = db.query(User).filter(User.username == body.username.strip().lower()).first()
    if not u or not u.active or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, "Wrong username or password")
    return {"token": make_token(u), "user": user_out(u)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)


# ---- settings
@router.get("/settings")
def read_settings(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return get_settings(db)


@router.put("/settings")
def write_settings(body: dict, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    if "tax_mode" in body and body["tax_mode"] not in ("vat", "pan"):
        raise HTTPException(400, "tax_mode must be 'vat' or 'pan'")
    set_settings(db, body)
    db.flush()
    # VAT / service-charge changes must reach bills that are already open, or the screen and the till disagree
    from ..models import Order
    from ..services.billing import recalc_order
    for o in db.query(Order).filter(Order.status == "open"):
        recalc_order(db, o)
    db.commit()
    return get_settings(db)


# ---- users (owner only)
class UserIn(BaseModel):
    name: str
    username: str
    password: str | None = None
    role: str
    active: bool = True


@router.get("/users")
def list_users(db: Session = Depends(get_db), user: User = Depends(need("users"))):
    return [user_out(u) for u in db.query(User).order_by(User.id)]


@router.post("/users")
def create_user(body: UserIn, db: Session = Depends(get_db), user: User = Depends(need("users"))):
    if body.role not in ROLE_MODULES:
        raise HTTPException(400, "Unknown role")
    uname = body.username.strip().lower()
    if db.query(User).filter(User.username == uname).first():
        raise HTTPException(400, "Username already taken")
    if not body.password or len(body.password) < 4:
        raise HTTPException(400, "Password must be at least 4 characters")
    u = User(name=body.name.strip(), username=uname, password_hash=hash_password(body.password), role=body.role, active=body.active)
    db.add(u)
    db.commit()
    return user_out(u)


@router.put("/users/{uid}")
def update_user(uid: int, body: UserIn, db: Session = Depends(get_db), user: User = Depends(need("users"))):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404)
    if body.role not in ROLE_MODULES:
        raise HTTPException(400, "Unknown role")
    if u.id == user.id and (body.role != u.role or not body.active):
        raise HTTPException(400, "You cannot change your own role or disable yourself")
    u.name, u.role, u.active = body.name.strip(), body.role, body.active
    if body.password:
        if len(body.password) < 4:
            raise HTTPException(400, "Password must be at least 4 characters")
        u.password_hash = hash_password(body.password)
    db.commit()
    return user_out(u)


class PwIn(BaseModel):
    old: str
    new: str


@router.post("/me/password")
def change_password(body: PwIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not verify_password(body.old, user.password_hash):
        raise HTTPException(400, "Old password is wrong")
    if len(body.new) < 4:
        raise HTTPException(400, "Password must be at least 4 characters")
    user.password_hash = hash_password(body.new)
    db.commit()
    return {"ok": True}


# ---- backup: a consistent copy of the whole database
@router.get("/backup")
def backup(db: Session = Depends(get_db), user: User = Depends(need("users", "settings"))):
    tmp = Path(tempfile.mkdtemp()) / f"apple-backup-{now():%Y%m%d-%H%M}.db"
    db.execute(text("VACUUM INTO :p"), {"p": str(tmp)})
    return FileResponse(tmp, filename=tmp.name, media_type="application/octet-stream",
                        background=BackgroundTask(lambda: (tmp.unlink(missing_ok=True), tmp.parent.rmdir())))
