from sqlalchemy.orm import Session

from ..core import now
from ..models import InvItem, MenuItem, OrderItem, StockMove


def move(db: Session, item: InvItem, qty: float, kind: str, *, ref="", note="", user_id=None, unit_cost=None):
    """Record a stock movement and update the running balance. qty is signed."""
    item.stock = round((item.stock or 0) + qty, 4)
    db.add(
        StockMove(
            item_id=item.id, kind=kind, qty=qty, ref=ref, note=note, created_by=user_id,
            unit_cost=item.cost if unit_cost is None else unit_cost, created_at=now(),
        )
    )


def consume_for_sale(db: Session, oi: OrderItem, user_id=None, restore=False):
    """Deduct (or give back) the stock a menu item uses via its recipe."""
    mi = db.get(MenuItem, oi.menu_item_id)
    if not mi:
        return
    for r in mi.recipe:
        qty = r.qty * oi.qty
        move(
            db, r.inv_item, qty if restore else -qty, "return" if restore else "sale",
            ref=f"order:{oi.order_id}", note=oi.name, user_id=user_id,
        )
