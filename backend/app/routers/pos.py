"""Restaurant POS: menu, tables, orders, kitchen tickets (KOT), payment, charge-to-room."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core import check_payments, get_settings, money, need, next_bill_no, now, row
from ..db import get_db
from ..models import (Category, DiningTable, InvItem, MenuItem, Order, OrderItem, Payment, Recipe, Stay, User)
from ..services.billing import order_dict, recalc_order
from ..services.stock import consume_for_sale

router = APIRouter(prefix="/api", tags=["pos"])


# ------------------------------------------------------------------ menu
@router.get("/menu")
def menu(db: Session = Depends(get_db), user: User = Depends(need("pos", "inventory", "settings"))):
    cats = db.query(Category).order_by(Category.sort, Category.id).all()
    out = []
    for c in cats:
        out.append(row(c, items=[
            row(i, recipe=[{"inv_item_id": r.inv_item_id, "qty": r.qty, "name": r.inv_item.name, "unit": r.inv_item.unit} for r in i.recipe])
            for i in sorted(c.items, key=lambda x: x.name)
        ]))
    return out


STATIONS = ("kitchen", "bar")


def check_station(s: str):
    if s not in STATIONS:
        raise HTTPException(400, "Prepared at must be 'kitchen' or 'bar'")


class CatIn(BaseModel):
    name: str
    name_ne: str = ""
    sort: int = 0
    station: str = "kitchen"  # where this category's items are prepared


@router.post("/menu/categories")
def cat_add(body: CatIn, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    check_station(body.station)
    c = Category(**body.model_dump())
    db.add(c)
    db.commit()
    return row(c, items=[])


@router.put("/menu/categories/{cid}")
def cat_edit(cid: int, body: CatIn, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    c = db.get(Category, cid)
    if not c:
        raise HTTPException(404)
    check_station(body.station)
    moved = body.station != c.station
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    if moved:  # items already in the category follow it (kitchen tickets for them go to the new place)
        for i in c.items:
            i.station = body.station
    db.commit()
    return row(c)


class RecipeLine(BaseModel):
    inv_item_id: int
    qty: float = Field(gt=0)


class MenuItemIn(BaseModel):
    category_id: int
    name: str
    name_ne: str = ""
    price: float = Field(ge=0)
    station: str | None = None  # None = same as its category
    active: bool = True
    recipe: list[RecipeLine] | None = None


def apply_recipe(db: Session, mi: MenuItem, lines: list[RecipeLine]):
    mi.recipe.clear()
    for ln in lines:
        if not db.get(InvItem, ln.inv_item_id):
            raise HTTPException(400, "Unknown stock item in recipe")
        mi.recipe.append(Recipe(inv_item_id=ln.inv_item_id, qty=ln.qty))


@router.post("/menu/items")
def item_add(body: MenuItemIn, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    data = body.model_dump(exclude={"recipe"})
    cat = db.get(Category, body.category_id)
    if not cat:
        raise HTTPException(400, "Unknown category")
    data["station"] = body.station or cat.station
    check_station(data["station"])
    mi = MenuItem(**data)
    db.add(mi)
    db.flush()
    if body.recipe is not None:
        apply_recipe(db, mi, body.recipe)
    db.commit()
    return row(mi)


@router.put("/menu/items/{iid}")
def item_edit(iid: int, body: MenuItemIn, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    mi = db.get(MenuItem, iid)
    if not mi:
        raise HTTPException(404)
    data = body.model_dump(exclude={"recipe"})
    if not db.get(Category, body.category_id):
        raise HTTPException(400, "Unknown category")
    if data["station"] is None:
        data["station"] = mi.station
    check_station(data["station"])
    for k, v in data.items():
        setattr(mi, k, v)
    if body.recipe is not None:
        apply_recipe(db, mi, body.recipe)
    db.commit()
    return row(mi)


# ------------------------------------------------------------------ tables
@router.get("/tables")
def tables(db: Session = Depends(get_db), user: User = Depends(need("pos"))):
    open_orders = {o.table_id: o for o in db.query(Order).filter(Order.status == "open", Order.table_id.isnot(None))}
    for o in open_orders.values():
        recalc_order(db, o)
    out = []
    for t in db.query(DiningTable).filter(DiningTable.active).order_by(DiningTable.id):
        o = open_orders.get(t.id)
        out.append(row(t, order=None if not o else {
            "id": o.id, "total": o.total, "since": o.created_at.isoformat(),
            "items": sum(i.qty for i in o.items if not i.cancelled),
            "unsent": any(i.kot_no is None and not i.cancelled for i in o.items),
        }))
    return out


class TableIn(BaseModel):
    name: str
    seats: int = 4
    active: bool = True


@router.post("/tables")
def table_add(body: TableIn, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    if db.query(DiningTable).filter(DiningTable.name == body.name.strip()).first():
        raise HTTPException(400, "Table name already exists")
    t = DiningTable(**body.model_dump() | {"name": body.name.strip()})
    db.add(t)
    db.commit()
    return row(t)


@router.put("/tables/{tid}")
def table_edit(tid: int, body: TableIn, db: Session = Depends(get_db), user: User = Depends(need("settings"))):
    t = db.get(DiningTable, tid)
    if not t:
        raise HTTPException(404)
    for k, v in body.model_dump().items():
        setattr(t, k, v)
    db.commit()
    return row(t)


# ------------------------------------------------------------------ orders
def get_order(db: Session, oid: int) -> Order:
    o = db.get(Order, oid)
    if not o:
        raise HTTPException(404, "Order not found")
    return o


def open_order(db: Session, oid: int) -> Order:
    o = get_order(db, oid)
    if o.status != "open":
        raise HTTPException(400, "This bill is already closed")
    return o


class OrderIn(BaseModel):
    table_id: int | None = None
    kind: str = "dine"  # dine | takeaway
    customer: str = ""


@router.post("/orders")
def order_open(body: OrderIn, db: Session = Depends(get_db), user: User = Depends(need("pos"))):
    """Open a bill for a table (or return the one already open there)."""
    if body.table_id:
        existing = db.query(Order).filter(Order.table_id == body.table_id, Order.status == "open").first()
        if existing:
            return order_dict(db, existing)
        if not db.get(DiningTable, body.table_id):
            raise HTTPException(404, "Table not found")
    elif body.kind != "takeaway":
        raise HTTPException(400, "Pick a table or choose takeaway")
    o = Order(table_id=body.table_id, kind="dine" if body.table_id else "takeaway",
              customer=body.customer, created_by=user.id, created_at=now())
    db.add(o)
    db.commit()
    return order_dict(db, o)


@router.get("/orders")
def orders_list(status: str = "open", db: Session = Depends(get_db), user: User = Depends(need("pos", "reports"))):
    q = db.query(Order)
    if status == "today":
        from ..core import day_range, today
        a, b = day_range(today())
        q = q.filter(Order.created_at >= a, Order.created_at < b)
    elif status != "all":
        q = q.filter(Order.status == status)
    return [order_dict(db, o) for o in q.order_by(Order.id.desc()).limit(200)]


@router.get("/orders/{oid}")
def order_get(oid: int, db: Session = Depends(get_db), user: User = Depends(need("pos", "reports"))):
    return order_dict(db, get_order(db, oid))


class AddItemIn(BaseModel):
    menu_item_id: int
    qty: int = Field(default=1, ge=1, le=999)
    note: str = ""


@router.post("/orders/{oid}/items")
def order_add_item(oid: int, body: AddItemIn, db: Session = Depends(get_db), user: User = Depends(need("pos"))):
    o = open_order(db, oid)
    mi = db.get(MenuItem, body.menu_item_id)
    if not mi or not mi.active:
        raise HTTPException(400, "Item not available")
    same = next((i for i in o.items if i.menu_item_id == mi.id and i.kot_no is None and not i.cancelled and i.note == body.note), None)
    if same:
        same.qty += body.qty
    else:
        o.items.append(OrderItem(menu_item_id=mi.id, name=mi.name, name_ne=mi.name_ne, station=mi.station,
                                 price=mi.price, qty=body.qty, note=body.note))
    recalc_order(db, o)
    db.commit()
    return order_dict(db, o)


class ItemEdit(BaseModel):
    qty: int | None = Field(default=None, ge=1, le=999)
    note: str | None = None


@router.patch("/orders/{oid}/items/{iid}")
def order_edit_item(oid: int, iid: int, body: ItemEdit, db: Session = Depends(get_db), user: User = Depends(need("pos"))):
    o = open_order(db, oid)
    it = next((i for i in o.items if i.id == iid and not i.cancelled), None)
    if not it:
        raise HTTPException(404)
    if it.kot_no is not None:
        raise HTTPException(400, "Already sent to kitchen - cancel it and add again")
    if body.qty is not None:
        it.qty = body.qty
    if body.note is not None:
        it.note = body.note
    recalc_order(db, o)
    db.commit()
    return order_dict(db, o)


@router.delete("/orders/{oid}/items/{iid}")
def order_cancel_item(oid: int, iid: int, db: Session = Depends(get_db), user: User = Depends(need("pos"))):
    o = open_order(db, oid)
    it = next((i for i in o.items if i.id == iid and not i.cancelled), None)
    if not it:
        raise HTTPException(404)
    if it.kot_no is not None:
        if it.status != "new":
            # being cooked / already made: ask a manager (stock is NOT returned)
            if user.role not in ("owner", "manager"):
                raise HTTPException(403, "Food is already being prepared - ask the manager to cancel")
        else:
            consume_for_sale(db, it, user.id, restore=True)
    it.cancelled = True
    recalc_order(db, o)
    db.commit()
    return order_dict(db, o)


class OrderEdit(BaseModel):
    discount: float | None = Field(default=None, ge=0)
    note: str | None = None
    customer: str | None = None
    customer_pan: str | None = None
    table_id: int | None = None


@router.patch("/orders/{oid}")
def order_edit(oid: int, body: OrderEdit, db: Session = Depends(get_db), user: User = Depends(need("pos"))):
    o = open_order(db, oid)
    data = body.model_dump(exclude_unset=True)
    if "discount" in data and data["discount"] > 0 and user.role not in ("owner", "manager"):
        raise HTTPException(403, "Only the manager can give a discount")
    if "table_id" in data and data["table_id"] != o.table_id:
        t = data["table_id"]
        if t is None or not db.get(DiningTable, t):
            raise HTTPException(400, "Pick a table")
        if db.query(Order).filter(Order.table_id == t, Order.status == "open").first():
            raise HTTPException(400, "That table already has a bill")
        o.table_id, o.kind = t, "dine"
        data.pop("table_id")
    for k, v in data.items():
        setattr(o, k, v)
    recalc_order(db, o)
    db.commit()
    db.refresh(o)
    return order_dict(db, o)


def send_kot(db: Session, o: Order, user: User) -> int | None:
    pending = [i for i in o.items if i.kot_no is None and not i.cancelled]
    if not pending:
        return None
    o.kot_counter += 1
    t = now()
    for i in pending:
        i.kot_no, i.sent_at, i.status = o.kot_counter, t, "new"
        consume_for_sale(db, i, user.id)
    return o.kot_counter


@router.post("/orders/{oid}/kot")
def order_kot(oid: int, db: Session = Depends(get_db), user: User = Depends(need("pos"))):
    o = open_order(db, oid)
    n = send_kot(db, o, user)
    if n is None:
        raise HTTPException(400, "Nothing new to send")
    db.commit()
    return order_dict(db, o)


def close_order(db: Session, o: Order, status: str, user: User):
    send_kot(db, o, user)  # anything not yet sent still consumes stock
    s = get_settings(db)
    o.status, o.closed_at = status, now()
    o.fiscal_year = s["fiscal_year"]
    o.bill_no = next_bill_no(db, "R", s["fiscal_year"])


class PayIn(BaseModel):
    method: str
    amount: float
    reference: str = ""


class PayOrderIn(BaseModel):
    payments: list[PayIn]
    customer: str | None = None
    customer_pan: str | None = None


@router.post("/orders/{oid}/pay")
def order_pay(oid: int, body: PayOrderIn, db: Session = Depends(get_db), user: User = Depends(need("pos"))):
    o = open_order(db, oid)
    recalc_order(db, o)
    if not [i for i in o.items if not i.cancelled]:
        raise HTTPException(400, "The bill is empty")
    check_payments(body.payments, o.total)
    if body.customer is not None:
        o.customer = body.customer
    if body.customer_pan is not None:
        o.customer_pan = body.customer_pan
    close_order(db, o, "paid", user)
    for p in body.payments:
        db.add(Payment(ref_type="order", ref_id=o.id, method=p.method, amount=money(p.amount),
                       reference=p.reference, created_at=o.closed_at, created_by=user.id))
    db.commit()
    return order_dict(db, o)


class RoomChargeIn(BaseModel):
    stay_id: int


@router.post("/orders/{oid}/charge-room")
def order_charge_room(oid: int, body: RoomChargeIn, db: Session = Depends(get_db), user: User = Depends(need("pos"))):
    """Put the bill on a guest's room account, settled at check-out."""
    o = open_order(db, oid)
    recalc_order(db, o)
    if not [i for i in o.items if not i.cancelled]:
        raise HTTPException(400, "The bill is empty")
    st = db.get(Stay, body.stay_id)
    if not st or st.status != "in":
        raise HTTPException(400, "That guest is not in-house")
    o.stay_id = st.id
    close_order(db, o, "charged", user)
    db.commit()
    return order_dict(db, o)


class VoidIn(BaseModel):
    reason: str = ""


@router.delete("/orders/{oid}")
def order_discard(oid: int, db: Session = Depends(get_db), user: User = Depends(need("pos"))):
    """Throw away a bill that was opened by tapping a table but never had anything added (frees the table)."""
    o = open_order(db, oid)
    if o.items:
        raise HTTPException(400, "This bill has items - cancel the bill instead")
    db.delete(o)
    db.commit()
    return {"ok": True}


@router.post("/orders/{oid}/void")
def order_void(oid: int, body: VoidIn, db: Session = Depends(get_db), user: User = Depends(need("pos"))):
    o = open_order(db, oid)
    for i in o.items:
        if i.kot_no is not None and not i.cancelled and i.status == "new":
            consume_for_sale(db, i, user.id, restore=True)
    o.status, o.closed_at = "void", now()
    o.note = (o.note + " | VOID: " + body.reason).strip(" |")
    db.commit()
    return order_dict(db, o)


# ------------------------------------------------------------------ kitchen display
@router.get("/kitchen")
def kitchen(station: str | None = None, db: Session = Depends(get_db), user: User = Depends(need("kitchen", "pos"))):
    q = (
        db.query(OrderItem, Order)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.status == "open", OrderItem.kot_no.isnot(None), OrderItem.cancelled == False,  # noqa: E712
                OrderItem.status != "served")
    )
    if station:
        q = q.filter(OrderItem.station == station)
    tickets: dict = {}
    for it, o in q.order_by(OrderItem.sent_at):
        key = (o.id, it.kot_no)
        tk = tickets.setdefault(key, {
            "order_id": o.id, "kot_no": it.kot_no, "table": o.table.name if o.table else "Takeaway",
            "sent_at": it.sent_at.isoformat(), "items": [],
        })
        tk["items"].append(row(it))
    return list(tickets.values())


class KStatus(BaseModel):
    status: str


@router.post("/kitchen/items/{iid}")
def kitchen_status(iid: int, body: KStatus, db: Session = Depends(get_db), user: User = Depends(need("kitchen", "pos"))):
    if body.status not in ("new", "preparing", "ready", "served"):
        raise HTTPException(400, "Bad status")
    it = db.get(OrderItem, iid)
    if not it:
        raise HTTPException(404)
    it.status = body.status
    db.commit()
    return row(it)
