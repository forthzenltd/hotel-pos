"""Rooms, guest check-in/out and the guest folio (extra charges, advances)."""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..core import check_payments, get_settings, money, need, next_bill_no, now, row, today
from ..db import get_db
from ..models import FolioItem, Order, Payment, Room, RoomCharge, RoomType, Setting, Stay, User
from ..services.billing import stay_bill

router = APIRouter(prefix="/api", tags=["rooms"])
ROOM_STATUSES = {"available", "occupied", "cleaning", "maintenance"}


# ------------------------------------------------------------------ rooms
class RoomIn(BaseModel):
    number: str
    type: str = "Double"
    floor: int = 1
    rate: float = Field(ge=0)
    notes: str = ""


def stay_summary(db: Session, st: Stay) -> dict:
    b = stay_bill(db, st)
    return row(st, room_number=st.room.number, due=b["due"], grand_total=b["grand_total"], paid=b["paid"], nights=b["nights"])


@router.get("/rooms")
def list_rooms(db: Session = Depends(get_db), user: User = Depends(need("rooms", "pos", "dashboard", "settings"))):
    stays = {s.room_id: s for s in db.query(Stay).filter(Stay.status == "in")}
    type_ne = {t.name: t.name_ne for t in db.query(RoomType)}
    out = []
    for r in db.query(Room).order_by(Room.number):
        st = stays.get(r.id)
        out.append(row(r, type_ne=type_ne.get(r.type, ""), stay=stay_summary(db, st) if st else None))
    return out


# ------------------------------------------------------------------ room types (managed list)
DEFAULT_ROOM_TYPES = [("Single", "एकल", 1500), ("Double", "डबल", 2500), ("Twin", "ट्विन", 2500),
                      ("Deluxe", "डिलक्स", 3500), ("Family", "परिवार", 4500), ("Suite", "सुइट", 5500)]


def ensure_room_types(db: Session):
    """Startup: fill an empty list with the usual types and pick up any type a room already uses."""
    if not db.query(RoomType).count():
        db.add_all(RoomType(name=n, name_ne=ne, rate=rate) for n, ne, rate in DEFAULT_ROOM_TYPES)
        db.flush()
    have = {n.lower() for (n,) in db.query(RoomType.name)}
    for (used,) in db.query(Room.type).distinct():
        if used and used.lower() not in have:
            avg = db.query(func.avg(Room.rate)).filter(Room.type == used).scalar() or 0
            db.add(RoomType(name=used, rate=round(avg)))
            have.add(used.lower())
    db.commit()


class RoomTypeIn(BaseModel):
    name: str
    name_ne: str = ""
    rate: float = Field(default=0, ge=0)


def _type_clean(db: Session, body: RoomTypeIn, current: RoomType | None = None) -> str:
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Room type name is required")
    clash = db.query(RoomType).filter(func.lower(RoomType.name) == name.lower())
    if current:
        clash = clash.filter(RoomType.id != current.id)
    if clash.first():
        raise HTTPException(400, f'Room type "{name}" already exists')
    return name


@router.get("/room-types")
def room_types(db: Session = Depends(get_db), user: User = Depends(need("rooms", "pos", "dashboard", "settings"))):
    counts = dict(db.query(Room.type, func.count(Room.id)).group_by(Room.type).all())
    return [row(t, count=counts.get(t.name, 0)) for t in db.query(RoomType).order_by(RoomType.id)]


@router.post("/room-types")
def room_type_add(body: RoomTypeIn, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    t = RoomType(name=_type_clean(db, body), name_ne=body.name_ne.strip(), rate=body.rate)
    db.add(t)
    db.commit()
    return row(t, count=0)


@router.put("/room-types/{tid}")
def room_type_edit(tid: int, body: RoomTypeIn, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    t = db.get(RoomType, tid)
    if not t:
        raise HTTPException(404)
    new, old = _type_clean(db, body, t), t.name
    if new != old:  # renaming also renames it on every room that uses it
        db.query(Room).filter(Room.type == old).update({"type": new}, synchronize_session=False)
    t.name, t.name_ne, t.rate = new, body.name_ne.strip(), body.rate
    db.commit()
    return row(t)


@router.delete("/room-types/{tid}")
def room_type_delete(tid: int, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    t = db.get(RoomType, tid)
    if not t:
        raise HTTPException(404)
    used = db.query(func.count(Room.id)).filter(Room.type == t.name).scalar()
    if used:
        raise HTTPException(400, f"{used} room(s) use this room type. Change those rooms first.")
    db.delete(t)
    db.commit()
    return {"ok": True}


def check_room_type(db: Session, name: str):
    if not db.query(RoomType).filter(RoomType.name == name).first():
        raise HTTPException(400, f'Unknown room type "{name}". Add it under Settings → Rooms & tables.')


# ------------------------------------------------------------------ quick room charges (managed list)
DEFAULT_ROOM_CHARGES = [("Laundry", "लुगा धुलाई", 300), ("Extra bed", "थप ओछ्यान", 800), ("Extra breakfast", "थप बिहानको खाजा", 350),
                        ("Taxi / pickup", "ट्याक्सी / लिन आउने", 1500), ("Late checkout", "ढिलो चेक आउट", 1000)]


def ensure_room_charges(db: Session):
    """First start only: offer the usual charges. After that the owner's list is left alone, even if emptied."""
    if not db.get(Setting, "room_charges_seeded"):
        if not db.query(RoomCharge).count():
            db.add_all(RoomCharge(name=n, name_ne=ne, price=p) for n, ne, p in DEFAULT_ROOM_CHARGES)
        db.add(Setting(key="room_charges_seeded", value="1"))
        db.commit()


class RoomChargeIn(BaseModel):
    name: str
    name_ne: str = ""
    price: float = Field(default=0, ge=0)


def _charge_name(db: Session, body: RoomChargeIn, current: RoomCharge | None = None) -> str:
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Charge name is required")
    clash = db.query(RoomCharge).filter(func.lower(RoomCharge.name) == name.lower())
    if current:
        clash = clash.filter(RoomCharge.id != current.id)
    if clash.first():
        raise HTTPException(400, f'Charge "{name}" already exists')
    return name


@router.get("/room-charges")
def room_charges(db: Session = Depends(get_db), user: User = Depends(need("rooms", "settings"))):
    return [row(c) for c in db.query(RoomCharge).order_by(RoomCharge.id)]


@router.post("/room-charges")
def room_charge_add(body: RoomChargeIn, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    c = RoomCharge(name=_charge_name(db, body), name_ne=body.name_ne.strip(), price=body.price)
    db.add(c)
    db.commit()
    return row(c)


@router.put("/room-charges/{cid}")
def room_charge_edit(cid: int, body: RoomChargeIn, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    c = db.get(RoomCharge, cid)
    if not c:
        raise HTTPException(404)
    c.name, c.name_ne, c.price = _charge_name(db, body, c), body.name_ne.strip(), body.price
    db.commit()
    return row(c)


@router.delete("/room-charges/{cid}")
def room_charge_delete(cid: int, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    c = db.get(RoomCharge, cid)
    if not c:
        raise HTTPException(404)
    db.delete(c)  # charges already on guest bills keep their text
    db.commit()
    return {"ok": True}


@router.post("/rooms")
def add_room(body: RoomIn, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    if db.query(Room).filter(Room.number == body.number.strip()).first():
        raise HTTPException(400, "Room number already exists")
    check_room_type(db, body.type)
    r = Room(**body.model_dump() | {"number": body.number.strip()})
    db.add(r)
    db.commit()
    return row(r)


@router.put("/rooms/{rid}")
def edit_room(rid: int, body: RoomIn, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    r = db.get(Room, rid)
    if not r:
        raise HTTPException(404)
    check_room_type(db, body.type)
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    db.commit()
    return row(r)


class StatusIn(BaseModel):
    status: str


@router.post("/rooms/{rid}/status")
def set_room_status(rid: int, body: StatusIn, db: Session = Depends(get_db), user: User = Depends(need("rooms"))):
    r = db.get(Room, rid)
    if not r:
        raise HTTPException(404)
    if body.status not in ROOM_STATUSES or body.status == "occupied":
        raise HTTPException(400, "Invalid status (use check-in to occupy a room)")
    if db.query(Stay).filter(Stay.room_id == rid, Stay.status == "in").first():
        raise HTTPException(400, "A guest is staying in this room")
    r.status = body.status
    db.commit()
    return row(r)


# ------------------------------------------------------------------ stays
class PayIn(BaseModel):
    method: str
    amount: float
    reference: str = ""


class CheckInIn(BaseModel):
    room_id: int
    guest_name: str
    phone: str = ""
    address: str = ""
    nationality: str = "Nepali"
    id_type: str = ""
    id_number: str = ""
    customer_pan: str = ""
    adults: int = 1
    children: int = 0
    nights: int = Field(default=1, ge=1, le=365)
    rate: float | None = None
    notes: str = ""
    advance: PayIn | None = None


@router.post("/stays")
def check_in(body: CheckInIn, db: Session = Depends(get_db), user: User = Depends(need("rooms"))):
    room = db.get(Room, body.room_id)
    if not room:
        raise HTTPException(404, "Room not found")
    if room.status not in ("available", "cleaning"):
        raise HTTPException(400, f"Room {room.number} is {room.status}")
    if not body.guest_name.strip():
        raise HTTPException(400, "Guest name is required")
    t = now()
    st = Stay(
        room_id=room.id, guest_name=body.guest_name.strip(), phone=body.phone, address=body.address,
        nationality=body.nationality, id_type=body.id_type, id_number=body.id_number,
        customer_pan=body.customer_pan, adults=body.adults, children=body.children,
        rate=body.rate if body.rate is not None else room.rate, checkin_at=t,
        expected_checkout=datetime.combine(t.date() + timedelta(days=body.nights), datetime.min.time()).replace(hour=12),
        notes=body.notes, created_by=user.id,
    )
    db.add(st)
    room.status = "occupied"
    db.flush()
    if body.advance and body.advance.amount > 0:
        add_payment(db, st, body.advance, "advance", user)
    db.commit()
    return stay_detail(db, st)


def add_payment(db: Session, st: Stay, p: PayIn, kind: str, user: User):
    check_payments([p], p.amount)
    db.add(Payment(ref_type="stay", ref_id=st.id, kind=kind, method=p.method, amount=money(p.amount),
                   reference=p.reference, created_at=now(), created_by=user.id))


def stay_detail(db: Session, st: Stay, final: bool = False) -> dict:
    return row(st, room_number=st.room.number, room_type=st.room.type,
               folio=[row(f) for f in st.folio], bill=stay_bill(db, st, final=final))


@router.get("/stays")
def list_stays(status: str | None = None, q: str | None = None, limit: int = 100,
               db: Session = Depends(get_db), user: User = Depends(need("rooms", "pos"))):
    qry = db.query(Stay)
    if status:
        qry = qry.filter(Stay.status == status)
    if q:
        like = f"%{q.strip()}%"
        qry = qry.filter(or_(Stay.guest_name.ilike(like), Stay.phone.like(like), Stay.id_number.like(like), Stay.bill_no.like(like)))
    return [stay_summary(db, s) for s in qry.order_by(Stay.id.desc()).limit(limit)]


def get_stay(db: Session, sid: int) -> Stay:
    st = db.get(Stay, sid)
    if not st:
        raise HTTPException(404, "Stay not found")
    return st


def open_stay(db: Session, sid: int) -> Stay:
    st = get_stay(db, sid)
    if st.status != "in":
        raise HTTPException(400, "This guest has already checked out")
    return st


@router.get("/stays/{sid}")
def stay_get(sid: int, final: bool = False, db: Session = Depends(get_db), user: User = Depends(need("rooms", "pos"))):
    """final=true previews the bill exactly as check-out would charge it (nights actually stayed)."""
    return stay_detail(db, get_stay(db, sid), final)


class StayEdit(BaseModel):
    guest_name: str | None = None
    phone: str | None = None
    address: str | None = None
    nationality: str | None = None
    id_type: str | None = None
    id_number: str | None = None
    customer_pan: str | None = None
    adults: int | None = None
    children: int | None = None
    rate: float | None = None
    discount: float | None = None
    notes: str | None = None
    extend_nights: int | None = None  # +/- change to the booked nights


@router.patch("/stays/{sid}")
def stay_edit(sid: int, body: StayEdit, db: Session = Depends(get_db), user: User = Depends(need("rooms"))):
    st = open_stay(db, sid)
    data = body.model_dump(exclude_unset=True)
    ext = data.pop("extend_nights", None)
    if "discount" in data and data["discount"] < 0:
        raise HTTPException(400, "Discount cannot be negative")
    for k, v in data.items():
        setattr(st, k, v)
    if ext:
        new = st.expected_checkout + timedelta(days=ext)
        if new.date() <= st.checkin_at.date():
            raise HTTPException(400, "Check-out must be after check-in")
        st.expected_checkout = new
    db.commit()
    return stay_detail(db, st)


class FolioIn(BaseModel):
    description: str
    qty: float = Field(default=1, gt=0)
    price: float = Field(ge=0)


@router.post("/stays/{sid}/folio")
def folio_add(sid: int, body: FolioIn, db: Session = Depends(get_db), user: User = Depends(need("rooms"))):
    st = open_stay(db, sid)
    db.add(FolioItem(stay_id=st.id, created_at=now(), **body.model_dump()))
    db.commit()
    db.refresh(st)
    return stay_detail(db, st)


@router.delete("/stays/{sid}/folio/{fid}")
def folio_del(sid: int, fid: int, db: Session = Depends(get_db), user: User = Depends(need("rooms"))):
    st = open_stay(db, sid)
    f = db.get(FolioItem, fid)
    if not f or f.stay_id != st.id:
        raise HTTPException(404)
    db.delete(f)
    db.commit()
    db.refresh(st)
    return stay_detail(db, st)


@router.post("/stays/{sid}/payments")
def stay_pay(sid: int, body: PayIn, db: Session = Depends(get_db), user: User = Depends(need("rooms"))):
    """Take an advance / part-payment while the guest is in-house."""
    st = open_stay(db, sid)
    add_payment(db, st, body, "advance", user)
    db.commit()
    return stay_detail(db, st)


class MoveIn(BaseModel):
    room_id: int


@router.post("/stays/{sid}/move")
def stay_move(sid: int, body: MoveIn, db: Session = Depends(get_db), user: User = Depends(need("rooms"))):
    st = open_stay(db, sid)
    new = db.get(Room, body.room_id)
    if not new or new.status != "available":
        raise HTTPException(400, "Target room is not available")
    old = st.room
    old.status = "cleaning"
    new.status = "occupied"
    st.room_id = new.id
    db.commit()
    db.refresh(st)
    return stay_detail(db, st)


class CancelStayIn(BaseModel):
    reason: str = ""


@router.post("/stays/{sid}/cancel")
def cancel_stay(sid: int, body: CancelStayIn, db: Session = Depends(get_db), user: User = Depends(need("rooms"))):
    """Undo a check-in made by mistake: the stay is kept (status 'cancelled') but never billed, and the room is free again."""
    if user.role not in ("owner", "manager"):
        raise HTTPException(403, "Only the manager or owner can cancel a check-in")
    st = open_stay(db, sid)
    paid = db.query(func.sum(Payment.amount)).filter(Payment.ref_type == "stay", Payment.ref_id == st.id).scalar() or 0
    if paid:
        raise HTTPException(400, f"Rs {paid:,.0f} was already received from this guest. Use Check out to settle the bill instead.")
    if db.query(Order).filter(Order.stay_id == st.id, Order.status == "charged").first():
        raise HTTPException(400, "Restaurant bills were charged to this room. Use Check out to settle the bill instead.")
    st.status, st.checkout_at = "cancelled", now()
    st.cancel_reason, st.cancelled_by = body.reason.strip()[:200], user.name
    st.room.status = "available"
    db.commit()
    return {"ok": True}


class CheckoutIn(BaseModel):
    payments: list[PayIn] = []


@router.post("/stays/{sid}/checkout")
def check_out(sid: int, body: CheckoutIn, db: Session = Depends(get_db), user: User = Depends(need("rooms"))):
    st = open_stay(db, sid)
    # restaurant bills still open for this guest are not charged -> must be settled first
    b = stay_bill(db, st, final=True)
    due = b["due"]
    if due > 0.011:
        check_payments(body.payments, due)
    elif body.payments:
        raise HTTPException(400, "Nothing is due - remove the payment")
    s = get_settings(db)
    t = now()
    st.status, st.checkout_at, st.nights = "out", t, b["nights"]
    st.subtotal, st.service_charge, st.vat = b["subtotal"], b["service_charge"], b["vat"]
    st.room_total, st.grand_total = b["room_total"], b["grand_total"]
    st.fiscal_year = s["fiscal_year"]
    st.bill_no = next_bill_no(db, "H", s["fiscal_year"])
    for p in body.payments:
        db.add(Payment(ref_type="stay", ref_id=st.id, kind="payment", method=p.method, amount=money(p.amount),
                       reference=p.reference, created_at=t, created_by=user.id))
    st.room.status = "cleaning"
    db.commit()
    db.refresh(st)
    return stay_detail(db, st)
