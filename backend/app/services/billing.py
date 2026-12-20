"""Order totals and guest-stay bills."""
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core import money, rates, row, tax_breakdown
from ..models import Order, Payment, Stay


def order_items_dicts(order: Order) -> list[dict]:
    return [row(i) for i in order.items if not i.cancelled]


def recalc_order(db: Session, order: Order):
    """Recompute totals for an open order. Closed orders keep their frozen totals."""
    if order.status != "open":
        return
    vat_rate, sc_rate, s = rates(db)
    sub = sum(i.price * i.qty for i in order.items if not i.cancelled)
    order.discount = min(max(order.discount or 0, 0), sub)
    t = tax_breakdown(sub - order.discount, vat_rate, sc_rate, s["restaurant_service"] == "1")
    order.subtotal = money(sub)
    order.service_charge = t["service_charge"]
    order.vat = t["vat"]
    order.total = t["total"]


def order_dict(db: Session, order: Order) -> dict:
    recalc_order(db, order)  # open bills always show today's tax rules, never a stale stored total
    pays = db.query(Payment).filter_by(ref_type="order", ref_id=order.id).all()
    stay = db.get(Stay, order.stay_id) if order.stay_id else None
    return row(
        order,
        table_name=order.table.name if order.table else None,
        items=order_items_dicts(order),
        payments=[row(p) for p in pays],
        room_number=stay.room.number if stay else None,
        guest_name=stay.guest_name if stay else None,
    )


def nights_between(checkin, checkout) -> int:
    """Hotel nights = calendar nights between check-in and check-out dates (min 1)."""
    return max(1, (checkout.date() - checkin.date()).days)


def stay_bill(db: Session, stay: Stay, final: bool = False) -> dict:
    """Live (or frozen, if checked out) bill for a stay."""
    from ..core import now

    vat_rate, sc_rate, s = rates(db)
    orders = (
        db.query(Order).filter(Order.stay_id == stay.id, Order.status == "charged").order_by(Order.id).all()
    )
    pays = (
        db.query(Payment).filter_by(ref_type="stay", ref_id=stay.id).order_by(Payment.id).all()
    )
    paid = money(sum(p.amount for p in pays))
    restaurant = money(sum(o.total for o in orders))
    if stay.status == "out":
        nights = stay.nights
        room_charge = money(nights * stay.rate)
        extras = money(sum(f.qty * f.price for f in stay.folio))
        sub, sc, vat, room_total = stay.subtotal, stay.service_charge, stay.vat, stay.room_total
        grand = stay.grand_total
    else:
        end = now()
        # Live view: bill to the later of today and the booked check-out date (expected total).
        # final=True (actual check-out): bill only the nights actually stayed.
        nights = nights_between(stay.checkin_at, end if final else max(end, stay.expected_checkout))
        room_charge = money(nights * stay.rate)
        extras = money(sum(f.qty * f.price for f in stay.folio))
        disc = min(max(stay.discount or 0, 0), room_charge + extras)
        t = tax_breakdown(room_charge + extras - disc, vat_rate, sc_rate, s["room_service"] == "1")
        sub, sc, vat, room_total = t["subtotal"], t["service_charge"], t["vat"], t["total"]
        grand = money(room_total + restaurant)
    return {
        "nights": nights,
        "rate": stay.rate,
        "room_charge": room_charge,
        "extras": extras,
        "discount": stay.discount,
        "subtotal": sub,
        "service_charge": sc,
        "vat": vat,
        "room_total": room_total,
        "restaurant_total": restaurant,
        "restaurant_orders": [
            row(o, items=order_items_dicts(o)) for o in orders
        ],
        "grand_total": grand,
        "paid": paid,
        "due": money(grand - paid),
        "payments": [row(p) for p in pays],
    }


def sales_between(db: Session, start, end) -> dict:
    """Restaurant + room sales for [start, end)."""
    r = (
        db.query(func.coalesce(func.sum(Order.total), 0))
        .filter(Order.status.in_(["paid", "charged"]), Order.closed_at >= start, Order.closed_at < end)
        .scalar()
    )
    h = (
        db.query(func.coalesce(func.sum(Stay.room_total), 0))
        .filter(Stay.status == "out", Stay.checkout_at >= start, Stay.checkout_at < end)
        .scalar()
    )
    return {"restaurant": money(r), "rooms": money(h), "total": money(r + h)}
