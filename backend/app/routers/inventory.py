"""Stock items, adjustments, suppliers and purchases."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core import money, need, now, row
from ..db import get_db
from ..models import InvItem, Purchase, PurchaseLine, StockCategory, StockMove, Supplier, Unit, User
from ..services.stock import move

router = APIRouter(prefix="/api", tags=["inventory"])
view = need("inventory", "dashboard")
edit = need("inventory")


# ------------------------------------------------------------------ categories & units (managed lists)
DEFAULT_CATEGORIES = [("Food", "खाना"), ("Drinks", "पेय"), ("Housekeeping", "हाउसकिपिङ"), ("Other", "अन्य")]
DEFAULT_UNITS = [("kg", "किलो"), ("g", "ग्राम"), ("ltr", "लिटर"), ("ml", "मि.लि."), ("pcs", "वटा"), ("btl", "बोतल"),
                 ("pkt", "प्याकेट"), ("roll", "रोल"), ("box", "बाकस"), ("dozen", "दर्जन")]


def ensure_masters(db: Session):
    """Run at startup: fill empty lists with sensible defaults and pick up any value already used by an item."""
    if not db.query(StockCategory).count():
        db.add_all(StockCategory(name=n, name_ne=ne) for n, ne in DEFAULT_CATEGORIES)
    if not db.query(Unit).count():
        db.add_all(Unit(name=n, name_ne=ne) for n, ne in DEFAULT_UNITS)
    db.flush()
    for Model, attr in ((StockCategory, InvItem.category), (Unit, InvItem.unit)):
        have = {n.lower() for (n,) in db.query(Model.name)}
        for (used,) in db.query(attr).distinct():
            if used and used.lower() not in have:
                db.add(Model(name=used))
                have.add(used.lower())
    db.commit()


class MetaIn(BaseModel):
    name: str
    name_ne: str = ""


def _with_counts(db: Session, Model, col) -> list[dict]:
    counts = dict(db.query(col, func.count(InvItem.id)).group_by(col).all())
    return [row(m, count=counts.get(m.name, 0)) for m in db.query(Model).order_by(Model.id)]


@router.get("/stock-meta")
def stock_meta(db: Session = Depends(get_db), user: User = Depends(need("inventory", "settings", "reports", "dashboard"))):
    return {"categories": _with_counts(db, StockCategory, InvItem.category), "units": _with_counts(db, Unit, InvItem.unit)}


def _register_master(path: str, Model, col, label: str):
    def clean(db: Session, body: MetaIn, current=None) -> str:
        name = body.name.strip()
        if not name:
            raise HTTPException(400, f"{label} name is required")
        clash = db.query(Model).filter(func.lower(Model.name) == name.lower())
        if current:
            clash = clash.filter(Model.id != current.id)
        if clash.first():
            raise HTTPException(400, f"{label} \"{name}\" already exists")
        return name

    @router.post(path)
    def create(body: MetaIn, db: Session = Depends(get_db), user: User = Depends(edit)):
        m = Model(name=clean(db, body), name_ne=body.name_ne.strip())
        db.add(m)
        db.commit()
        return row(m, count=0)

    @router.put(path + "/{mid}")
    def update(mid: int, body: MetaIn, db: Session = Depends(get_db), user: User = Depends(edit)):
        m = db.get(Model, mid)
        if not m:
            raise HTTPException(404)
        new, old = clean(db, body, m), m.name
        if new != old:  # renaming also renames it on every stock item that uses it
            db.query(InvItem).filter(col == old).update({col.key: new}, synchronize_session=False)
        m.name, m.name_ne = new, body.name_ne.strip()
        db.commit()
        return row(m)

    @router.delete(path + "/{mid}")
    def delete(mid: int, db: Session = Depends(get_db), user: User = Depends(edit)):
        m = db.get(Model, mid)
        if not m:
            raise HTTPException(404)
        used = db.query(func.count(InvItem.id)).filter(col == m.name).scalar()
        if used:
            raise HTTPException(400, f"{used} stock item(s) use this {label.lower()}. Change those items first.")
        db.delete(m)
        db.commit()
        return {"ok": True}


_register_master("/stock-categories", StockCategory, InvItem.category, "Category")
_register_master("/units", Unit, InvItem.unit, "Unit")


def check_master(db: Session, category: str, unit: str):
    """Items may only use a category / unit that exists in the managed lists."""
    if not db.query(StockCategory).filter(StockCategory.name == category).first():
        raise HTTPException(400, f'Unknown category "{category}". Add it under Stock → Categories & units.')
    if not db.query(Unit).filter(Unit.name == unit).first():
        raise HTTPException(400, f'Unknown unit "{unit}". Add it under Stock → Categories & units.')


def item_out(i: InvItem) -> dict:
    return row(i, low=i.stock <= i.reorder_level and i.reorder_level > 0, value=money(i.stock * i.cost))


class ItemIn(BaseModel):
    name: str
    name_ne: str = ""
    category: str = "Food"
    unit: str = "pcs"
    reorder_level: float = Field(default=0, ge=0)
    cost: float = Field(default=0, ge=0)
    supplier_id: int | None = None
    active: bool = True
    opening_stock: float = Field(default=0, ge=0)


@router.get("/inventory")
def inv_list(include_inactive: bool = False, db: Session = Depends(get_db), user: User = Depends(need("inventory", "dashboard", "settings"))):
    q = db.query(InvItem)
    if not include_inactive:
        q = q.filter(InvItem.active)
    items = q.order_by(InvItem.category, InvItem.name).all()
    manual = last_manual_changes(db)
    return [{**item_out(i), "last_change": manual.get(i.id)} for i in items]


def last_manual_changes(db: Session) -> dict[int, dict]:
    """Most recent hand-made change (stock count / used in kitchen / waste / found stock) for each item, with who made it.
    Sales, purchases and opening stock are not 'manual' - they have their own screens."""
    latest = [i for (i,) in db.query(func.max(StockMove.id)).filter(StockMove.kind.in_(("adjust", "waste", "use")))
              .group_by(StockMove.item_id)]
    users = {u.id: u.name for u in db.query(User)}
    return {m.item_id: {"kind": m.kind, "qty": m.qty, "note": m.note, "by": users.get(m.created_by, ""), "at": m.created_at.isoformat()}
            for m in db.query(StockMove).filter(StockMove.id.in_(latest))}


@router.post("/inventory")
def inv_add(body: ItemIn, db: Session = Depends(get_db), user: User = Depends(edit)):
    check_master(db, body.category, body.unit)
    data = body.model_dump(exclude={"opening_stock"})
    it = InvItem(**data)
    db.add(it)
    db.flush()
    if body.opening_stock > 0:
        move(db, it, body.opening_stock, "opening", note="Opening stock", user_id=user.id)
    db.commit()
    return item_out(it)


@router.put("/inventory/{iid}")
def inv_edit(iid: int, body: ItemIn, db: Session = Depends(get_db), user: User = Depends(edit)):
    it = db.get(InvItem, iid)
    if not it:
        raise HTTPException(404)
    check_master(db, body.category, body.unit)
    for k, v in body.model_dump(exclude={"opening_stock"}).items():
        setattr(it, k, v)
    db.commit()
    return item_out(it)


class AdjustIn(BaseModel):
    kind: str = "adjust"  # adjust (stock count correction) | waste (spoiled/broken/complimentary) | use (taken for cooking, by hand)
    qty: float | None = None  # signed change
    set_to: float | None = None  # or: counted quantity
    note: str = ""


@router.post("/inventory/{iid}/adjust")
def inv_adjust(iid: int, body: AdjustIn, db: Session = Depends(get_db), user: User = Depends(edit)):
    it = db.get(InvItem, iid)
    if not it:
        raise HTTPException(404)
    if body.kind not in ("adjust", "waste", "use"):
        raise HTTPException(400, "Bad kind")
    if body.set_to is not None:
        if body.set_to < 0:
            raise HTTPException(400, "Count cannot be negative")
        delta = round(body.set_to - it.stock, 4)
    elif body.qty is not None:
        delta = -abs(body.qty) if body.kind in ("waste", "use") else body.qty
    else:
        raise HTTPException(400, "Give qty or set_to")
    if delta == 0:
        return item_out(it)
    move(db, it, delta, body.kind, note=body.note, user_id=user.id)
    db.commit()
    return item_out(it)


@router.get("/inventory/{iid}/moves")
def inv_moves(iid: int, db: Session = Depends(get_db), user: User = Depends(view)):
    q = db.query(StockMove).filter(StockMove.item_id == iid).order_by(StockMove.id.desc()).limit(100)
    users = {u.id: u.name for u in db.query(User)}
    return [row(m, user=users.get(m.created_by, "")) for m in q]


# ------------------------------------------------------------------ suppliers
class SupplierIn(BaseModel):
    name: str
    phone: str = ""
    address: str = ""
    pan: str = ""


@router.get("/suppliers")
def sup_list(db: Session = Depends(get_db), user: User = Depends(view)):
    return [row(s) for s in db.query(Supplier).order_by(Supplier.name)]


@router.post("/suppliers")
def sup_add(body: SupplierIn, db: Session = Depends(get_db), user: User = Depends(edit)):
    s = Supplier(**body.model_dump())
    db.add(s)
    db.commit()
    return row(s)


@router.put("/suppliers/{sid}")
def sup_edit(sid: int, body: SupplierIn, db: Session = Depends(get_db), user: User = Depends(edit)):
    s = db.get(Supplier, sid)
    if not s:
        raise HTTPException(404)
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    db.commit()
    return row(s)


# ------------------------------------------------------------------ purchases (stock in)
class LineIn(BaseModel):
    item_id: int
    qty: float = Field(gt=0)
    unit_cost: float = Field(ge=0)


class PurchaseIn(BaseModel):
    supplier_id: int | None = None
    invoice_no: str = ""
    paid: float = Field(default=0, ge=0)
    note: str = ""
    lines: list[LineIn]


@router.post("/purchases")
def purchase_add(body: PurchaseIn, db: Session = Depends(get_db), user: User = Depends(edit)):
    if not body.lines:
        raise HTTPException(400, "Add at least one item")
    p = Purchase(supplier_id=body.supplier_id, invoice_no=body.invoice_no, paid=body.paid,
                 note=body.note, created_at=now(), created_by=user.id)
    db.add(p)
    db.flush()
    total = 0.0
    for ln in body.lines:
        it = db.get(InvItem, ln.item_id)
        if not it:
            raise HTTPException(400, "Unknown item")
        p.lines.append(PurchaseLine(item_id=it.id, qty=ln.qty, unit_cost=ln.unit_cost))
        it.cost = ln.unit_cost  # keep latest buying price
        move(db, it, ln.qty, "purchase", ref=f"purchase:{p.id}", unit_cost=ln.unit_cost,
             note=body.invoice_no, user_id=user.id)
        total += ln.qty * ln.unit_cost
    p.total = money(total)
    db.commit()
    return purchase_out(p)


def purchase_out(p: Purchase) -> dict:
    return row(p, supplier=p.supplier.name if p.supplier else "",
               lines=[row(l, name=l.item.name, unit=l.item.unit) for l in p.lines])


@router.get("/purchases")
def purchase_list(db: Session = Depends(get_db), user: User = Depends(view)):
    return [purchase_out(p) for p in db.query(Purchase).order_by(Purchase.id.desc()).limit(100)]
