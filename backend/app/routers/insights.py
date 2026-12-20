"""Dashboard + reports."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core import day_range, money, need, now, row, today
from ..db import get_db
from ..models import (Category, InvItem, MenuItem, Order, OrderItem, Payment, Room, Stay, StockMove, User)
from ..services.billing import sales_between, stay_bill

router = APIRouter(prefix="/api", tags=["insights"])


def parse_range(a: str | None, b: str | None) -> tuple[date, date]:
    try:
        d1 = date.fromisoformat(a) if a else today()
        d2 = date.fromisoformat(b) if b else d1
    except ValueError:
        raise HTTPException(400, "Dates must be YYYY-MM-DD")
    if d2 < d1:
        d1, d2 = d2, d1
    if (d2 - d1).days > 800:
        raise HTTPException(400, "Range too long")
    return d1, d2


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(need("dashboard"))):
    t0 = today()
    a, b = day_range(t0)
    ya, yb = day_range(t0 - timedelta(days=1))

    sales_today = sales_between(db, a, b)
    sales_yday = sales_between(db, ya, yb)

    by_method = {m: money(v) for m, v in db.query(Payment.method, func.sum(Payment.amount))
                 .filter(Payment.created_at >= a, Payment.created_at < b).group_by(Payment.method)}

    rooms = db.query(Room).all()
    counts = {s: 0 for s in ("available", "occupied", "cleaning", "maintenance")}
    for r in rooms:
        counts[r.status] = counts.get(r.status, 0) + 1
    in_house = db.query(Stay).filter(Stay.status == "in").all()
    arrivals = db.query(Stay).filter(Stay.checkin_at >= a, Stay.checkin_at < b).count()
    departures = [s for s in in_house if s.expected_checkout.date() <= t0]

    open_orders = db.query(Order).filter(Order.status == "open").all()
    pending_kitchen = (
        db.query(func.count(OrderItem.id)).join(Order, Order.id == OrderItem.order_id)
        .filter(Order.status == "open", OrderItem.kot_no.isnot(None), OrderItem.cancelled == False,  # noqa: E712
                OrderItem.status.in_(["new", "preparing"])).scalar()
    )

    # last 7 days
    series = []
    for n in range(6, -1, -1):
        d = t0 - timedelta(days=n)
        s = sales_between(db, *day_range(d))
        series.append({"date": d.isoformat(), **s})

    week_start = day_range(t0 - timedelta(days=6))[0]
    top = (
        db.query(OrderItem.name, func.sum(OrderItem.qty), func.sum(OrderItem.qty * OrderItem.price))
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.status.in_(["paid", "charged"]), Order.closed_at >= week_start, OrderItem.cancelled == False)  # noqa: E712
        .group_by(OrderItem.name).order_by(func.sum(OrderItem.qty * OrderItem.price).desc()).limit(6).all()
    )

    low = [i for i in db.query(InvItem).filter(InvItem.active, InvItem.reorder_level > 0)
           if i.stock <= i.reorder_level]
    low.sort(key=lambda i: i.stock / i.reorder_level if i.reorder_level else 0)

    guests = []
    for s in in_house:
        bl = stay_bill(db, s)
        guests.append({"id": s.id, "guest_name": s.guest_name, "room": s.room.number, "due": bl["due"],
                       "expected_checkout": s.expected_checkout.isoformat(), "nights": bl["nights"]})

    return {
        "today": sales_today,
        "yesterday": sales_yday,
        "collected_by_method": by_method,
        "rooms": {"total": len(rooms), **counts,
                  "occupancy_pct": round(100 * counts["occupied"] / len(rooms)) if rooms else 0,
                  "guests_in_house": sum(s.adults + s.children for s in in_house),
                  "arrivals_today": arrivals, "departures_due": len(departures)},
        "open_orders": {"count": len(open_orders), "amount": money(sum(o.total for o in open_orders))},
        "pending_kitchen": pending_kitchen,
        "series": series,
        "top_items": [{"name": n, "qty": int(q), "amount": money(v)} for n, q, v in top],
        "low_stock": [{"id": i.id, "name": i.name, "name_ne": i.name_ne, "stock": i.stock,
                       "unit": i.unit, "reorder_level": i.reorder_level} for i in low[:10]],
        "low_stock_count": len(low),
        "stock_value": money(sum(i.stock * i.cost for i in db.query(InvItem).filter(InvItem.active))),
        "guests": sorted(guests, key=lambda g: g["room"]),
    }


# ------------------------------------------------------------------ reports
@router.get("/reports/sales")
def report_sales(date_from: str | None = None, date_to: str | None = None,
                 db: Session = Depends(get_db), user: User = Depends(need("reports"))):
    d1, d2 = parse_range(date_from, date_to)
    start, end = day_range(d1)[0], day_range(d2)[1]

    days = {}
    cur = d1
    while cur <= d2:
        days[cur.isoformat()] = {"date": cur.isoformat(), "restaurant": 0.0, "rooms": 0.0, "vat": 0.0,
                                 "service_charge": 0.0, "bills": 0}
        cur += timedelta(days=1)

    orders = db.query(Order).filter(Order.status.in_(["paid", "charged"]), Order.closed_at >= start, Order.closed_at < end).all()
    for o in orders:
        d = days[o.closed_at.date().isoformat()]
        d["restaurant"] += o.total
        d["vat"] += o.vat
        d["service_charge"] += o.service_charge
        d["bills"] += 1
    stays = db.query(Stay).filter(Stay.status == "out", Stay.checkout_at >= start, Stay.checkout_at < end).all()
    for s in stays:
        d = days[s.checkout_at.date().isoformat()]
        d["rooms"] += s.room_total
        d["vat"] += s.vat
        d["service_charge"] += s.service_charge
        d["bills"] += 1
    rows = []
    for d in days.values():
        for k in ("restaurant", "rooms", "vat", "service_charge"):
            d[k] = money(d[k])
        d["total"] = money(d["restaurant"] + d["rooms"])
        rows.append(d)

    by_method = [{"method": m, "amount": money(v), "count": c} for m, v, c in
                 db.query(Payment.method, func.sum(Payment.amount), func.count())
                 .filter(Payment.created_at >= start, Payment.created_at < end).group_by(Payment.method)]

    by_cat = [{"category": c, "qty": int(q), "amount": money(v)} for c, q, v in
              db.query(Category.name, func.sum(OrderItem.qty), func.sum(OrderItem.qty * OrderItem.price))
              .select_from(OrderItem).join(Order, Order.id == OrderItem.order_id)
              .join(MenuItem, MenuItem.id == OrderItem.menu_item_id).join(Category, Category.id == MenuItem.category_id)
              .filter(Order.status.in_(["paid", "charged"]), Order.closed_at >= start, Order.closed_at < end,
                      OrderItem.cancelled == False)  # noqa: E712
              .group_by(Category.name).order_by(func.sum(OrderItem.qty * OrderItem.price).desc())]

    top = [{"name": n, "qty": int(q), "amount": money(v)} for n, q, v in
           db.query(OrderItem.name, func.sum(OrderItem.qty), func.sum(OrderItem.qty * OrderItem.price))
           .join(Order, Order.id == OrderItem.order_id)
           .filter(Order.status.in_(["paid", "charged"]), Order.closed_at >= start, Order.closed_at < end,
                   OrderItem.cancelled == False)  # noqa: E712
           .group_by(OrderItem.name).order_by(func.sum(OrderItem.qty).desc()).limit(20)]

    tot = {k: money(sum(r[k] for r in rows)) for k in ("restaurant", "rooms", "vat", "service_charge", "total")}
    tot["bills"] = sum(r["bills"] for r in rows)
    return {"from": d1.isoformat(), "to": d2.isoformat(), "days": rows, "totals": tot,
            "by_method": by_method, "by_category": by_cat, "top_items": top}


@router.get("/reports/sales-book")
def report_sales_book(date_from: str | None = None, date_to: str | None = None,
                      db: Session = Depends(get_db), user: User = Depends(need("reports"))):
    """Invoice-by-invoice register (bill no, sales, service charge, taxable value, VAT) for the accountant / IRD."""
    d1, d2 = parse_range(date_from, date_to)
    start, end = day_range(d1)[0], day_range(d2)[1]
    out = []
    for o in db.query(Order).filter(Order.status.in_(["paid", "charged"]), Order.closed_at >= start, Order.closed_at < end):
        sales = money(o.subtotal - o.discount)
        out.append({"bill_no": o.bill_no, "date": o.closed_at.isoformat(), "type": "Restaurant",
                    "customer": o.customer, "pan": o.customer_pan,
                    "sales": sales, "discount": o.discount, "service_charge": o.service_charge,
                    "taxable": money(sales + o.service_charge), "vat": o.vat, "total": o.total,
                    "charged_to_room": o.status == "charged"})
    for s in db.query(Stay).filter(Stay.status == "out", Stay.checkout_at >= start, Stay.checkout_at < end):
        out.append({"bill_no": s.bill_no, "date": s.checkout_at.isoformat(), "type": "Room",
                    "customer": s.guest_name, "pan": s.customer_pan, "sales": s.subtotal, "discount": s.discount,
                    "service_charge": s.service_charge, "taxable": money(s.subtotal + s.service_charge),
                    "vat": s.vat, "total": s.room_total, "charged_to_room": False})
    out.sort(key=lambda r: r["date"])
    return out


@router.get("/reports/stock")
def report_stock(date_from: str | None = None, date_to: str | None = None,
                 db: Session = Depends(get_db), user: User = Depends(need("reports", "inventory"))):
    d1, d2 = parse_range(date_from, date_to)
    start, end = day_range(d1)[0], day_range(d2)[1]
    moves = {}
    for item_id, kind, q in (db.query(StockMove.item_id, StockMove.kind, func.sum(StockMove.qty))
                             .filter(StockMove.created_at >= start, StockMove.created_at < end)
                             .group_by(StockMove.item_id, StockMove.kind)):
        moves.setdefault(item_id, {})[kind] = q
    items = []
    for i in db.query(InvItem).filter(InvItem.active).order_by(InvItem.category, InvItem.name):
        m = moves.get(i.id, {})
        items.append({"id": i.id, "name": i.name, "name_ne": i.name_ne, "category": i.category, "unit": i.unit,
                      "stock": i.stock, "cost": i.cost, "value": money(i.stock * i.cost),
                      "purchased": m.get("purchase", 0) + m.get("opening", 0), "used": -(m.get("sale", 0) + m.get("return", 0) + m.get("use", 0)),
                      "wasted": -m.get("waste", 0), "adjusted": m.get("adjust", 0)})
    return {"from": d1.isoformat(), "to": d2.isoformat(), "items": items,
            "total_value": money(sum(i["value"] for i in items)),
            "waste_value": money(sum(i["wasted"] * i["cost"] for i in items))}
