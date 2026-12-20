"""Shared helpers: Nepal time, settings, auth, serialisation, bill numbers, tax maths."""
import base64
import hashlib
import hmac
import os
import secrets
from datetime import date, datetime, time, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from .db import DATA_DIR, get_db
from .models import Counter, Setting, User

NPT = timezone(timedelta(hours=5, minutes=45))  # Nepal has no daylight saving


def now() -> datetime:
    """Current Nepal time as a naive datetime (everything is stored in local time)."""
    return datetime.now(NPT).replace(tzinfo=None)


def today() -> date:
    return now().date()


def day_range(d: date) -> tuple[datetime, datetime]:
    return datetime.combine(d, time.min), datetime.combine(d + timedelta(days=1), time.min)


def money(x: float) -> float:
    return round(float(x or 0) + 1e-9, 2)


# ---------------------------------------------------------------- settings
DEFAULT_SETTINGS = {
    "business_name": "Apple Hotel & Restaurant",
    "business_name_ne": "एप्पल होटल एण्ड रेस्टुरेन्ट",
    "address": "Kathmandu, Nepal",
    "phone": "",
    "pan": "",  # PAN / VAT number printed on the bill
    # "vat" = VAT registered (default). "pan" = registered for PAN only: NO VAT is charged or shown.
    # Changed in Settings -> Business & tax.
    "tax_mode": "vat",
    "vat_rate": "13",
    "service_rate": "10",
    "restaurant_service": "1",  # apply service charge on restaurant bills
    "room_service": "1",  # apply service charge on room bills
    "fiscal_year": "2083/84",  # change every Shrawan 1 -> bill numbers restart
    "checkout_time": "12:00",
    "bill_footer": "Thank you for staying with us! धन्यवाद, फेरि भेटौँला।",
    "esewa_id": "",
    "khalti_id": "",
    "fonepay_note": "",
}


def get_settings(db: Session) -> dict:
    s = dict(DEFAULT_SETTINGS)
    for r in db.query(Setting).all():
        if r.key in DEFAULT_SETTINGS:  # internal markers (e.g. room_charges_seeded) stay out of the settings screen
            s[r.key] = r.value
    return s


def set_settings(db: Session, values: dict):
    for k, v in values.items():
        if k not in DEFAULT_SETTINGS:
            continue
        row = db.get(Setting, k)
        if row:
            row.value = str(v)
        else:
            db.add(Setting(key=k, value=str(v)))


def rates(db: Session) -> tuple[float, float, dict]:
    s = get_settings(db)
    # A PAN-only business must never charge VAT, whatever the VAT % field says.
    vat = float(s["vat_rate"] or 0) if s["tax_mode"] == "vat" else 0.0
    return vat, float(s["service_rate"] or 0), s


def tax_breakdown(base: float, vat_rate: float, sc_rate: float, use_sc: bool = True) -> dict:
    """Nepal convention: 10% service charge on the base, then 13% VAT on (base + service charge)."""
    base = money(base)
    sc = money(base * sc_rate / 100) if use_sc else 0.0
    vat = money((base + sc) * vat_rate / 100)
    return {"subtotal": base, "service_charge": sc, "vat": vat, "total": money(base + sc + vat)}


def next_bill_no(db: Session, prefix: str, fy: str) -> str:
    key = f"{prefix}:{fy}"
    c = db.get(Counter, key)
    if not c:
        c = Counter(key=key, value=0)
        db.add(c)
    c.value += 1
    return f"{prefix}-{fy.replace('/', '-')}-{c.value:05d}"


# ---------------------------------------------------------------- passwords & tokens
def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1)
    return base64.b64encode(salt).decode() + "$" + base64.b64encode(h).decode()


def verify_password(pw: str, stored: str) -> bool:
    try:
        s, h = stored.split("$")
        salt, want = base64.b64decode(s), base64.b64decode(h)
        got = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1)
        return hmac.compare_digest(got, want)
    except Exception:
        return False


def _secret() -> str:
    f = DATA_DIR / "secret.key"
    if not f.exists():
        f.write_text(secrets.token_hex(32))
    return f.read_text().strip()


def make_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=14)
    return jwt.encode({"sub": str(user.id), "exp": exp}, _secret(), algorithm="HS256")


# role -> modules that role may use
ALL_MODULES = ["dashboard", "pos", "kitchen", "rooms", "inventory", "reports", "settings", "users", "payroll"]
ROLE_MODULES = {
    "owner": ALL_MODULES,
    "manager": [m for m in ALL_MODULES if m not in ("users", "payroll")],  # salaries are for the owner only
    "reception": ["rooms", "pos"],
    "waiter": ["pos", "kitchen"],
    "kitchen": ["kitchen"],
    "store": ["inventory"],
}


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise HTTPException(401, "Not logged in")
    try:
        data = jwt.decode(auth[7:], _secret(), algorithms=["HS256"])
        user = db.get(User, int(data["sub"]))
    except Exception:
        raise HTTPException(401, "Session expired, please log in again")
    if not user or not user.active:
        raise HTTPException(401, "Account disabled")
    return user


def need(*modules: str):
    """Dependency: user must have at least one of the modules."""

    def dep(user: User = Depends(current_user)) -> User:
        allowed = ROLE_MODULES.get(user.role, [])
        if not any(m in allowed for m in modules):
            raise HTTPException(403, "You do not have permission for this")
        return user

    return dep


# ---------------------------------------------------------------- serialisation
def row(obj, **extra) -> dict:
    """SQLAlchemy object -> plain dict (datetimes become ISO strings)."""
    out = {}
    for c in inspect(obj).mapper.column_attrs:
        v = getattr(obj, c.key)
        out[c.key] = v.isoformat() if isinstance(v, (datetime, date)) else v
    out.update(extra)
    return out


PAYMENT_METHODS = {"cash", "esewa", "khalti", "fonepay", "card", "bank"}


def check_payments(payments: list, total: float):
    """Validate a payment list. Sum must cover the total (within a paisa)."""
    if not payments:
        raise HTTPException(400, "Add at least one payment")
    s = 0.0
    for p in payments:
        if p.method not in PAYMENT_METHODS:
            raise HTTPException(400, f"Unknown payment method {p.method}")
        if p.amount <= 0:
            raise HTTPException(400, "Payment amount must be positive")
        s += p.amount
    if abs(s - total) > 0.011:
        raise HTTPException(400, f"Payments (Rs {s:.2f}) must equal the amount due (Rs {total:.2f})")
