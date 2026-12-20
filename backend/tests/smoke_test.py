"""End-to-end check of the main flows against a throw-away database.

Run from the backend folder:   .venv\\Scripts\\python tests\\smoke_test.py
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["APPLE_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def close(a, b):
    return abs(a - b) < 0.011


with TestClient(app) as c:
    def login(u, p):
        r = c.post("/api/login", json={"username": u, "password": p})
        assert r.status_code == 200, r.text
        return {"Authorization": "Bearer " + r.json()["token"]}

    owner, waiter, recep, store = login("owner", "owner123"), login("waiter", "waiter123"), login("reception", "reception123"), login("store", "store123")
    assert c.post("/api/login", json={"username": "owner", "password": "x"}).status_code == 401
    assert c.get("/api/dashboard", headers=waiter).status_code == 403, "waiter must not see dashboard"
    assert c.get("/api/dashboard").status_code == 401

    # default is VAT-registered; PAN-only is switched on in Settings
    assert c.get("/api/settings", headers=owner).json()["tax_mode"] == "vat"
    assert c.put("/api/settings", json={"tax_mode": "bogus"}, headers=owner).status_code == 400
    assert c.put("/api/settings", json={"tax_mode": "pan"}, headers=waiter).status_code == 403

    rooms = c.get("/api/rooms", headers=recep).json()
    assert len(rooms) == 18, len(rooms)
    menu = c.get("/api/menu", headers=waiter).json()
    items = {i["name"]: i for cat in menu for i in cat["items"]}
    tables = c.get("/api/tables", headers=waiter).json()

    # ---- restaurant: table order, KOT, stock deduction, tax, payment
    o = c.post("/api/orders", json={"table_id": tables[0]["id"]}, headers=waiter).json()
    assert c.post("/api/orders", json={"table_id": tables[0]["id"]}, headers=waiter).json()["id"] == o["id"]
    c.post(f"/api/orders/{o['id']}/items", json={"menu_item_id": items["Buff Momo (10 pcs)"]["id"], "qty": 2}, headers=waiter)
    o = c.post(f"/api/orders/{o['id']}/items", json={"menu_item_id": items["Coke"]["id"], "qty": 1}, headers=waiter).json()
    assert close(o["subtotal"], 540), o["subtotal"]
    assert close(o["service_charge"], 54) and close(o["vat"], 77.22) and close(o["total"], 671.22), o
    inv = {i["name"]: i for i in c.get("/api/inventory", headers=owner).json()}
    assert inv["Buff meat"]["stock"] == 12  # not deducted before KOT
    o = c.post(f"/api/orders/{o['id']}/kot", headers=waiter).json()
    inv = {i["name"]: i for i in c.get("/api/inventory", headers=owner).json()}
    assert close(inv["Buff meat"]["stock"], 11.7), inv["Buff meat"]["stock"]
    assert inv["Coke 250ml"]["stock"] == 47
    ticket = c.get("/api/kitchen", headers=waiter).json()
    assert len(ticket) == 1 and len(ticket[0]["items"]) == 2
    assert c.post(f"/api/orders/{o['id']}/pay", json={"payments": [{"method": "cash", "amount": 100}]}, headers=waiter).status_code == 400
    assert c.patch(f"/api/orders/{o['id']}", json={"discount": 50}, headers=waiter).status_code == 403
    paid = c.post(f"/api/orders/{o['id']}/pay", json={"payments": [
        {"method": "cash", "amount": 371.22}, {"method": "esewa", "amount": 300, "reference": "TXN123"}]}, headers=waiter)
    assert paid.status_code == 200, paid.text
    assert paid.json()["bill_no"].startswith("R-2083-84-"), paid.json()["bill_no"]
    assert c.post(f"/api/orders/{o['id']}/items", json={"menu_item_id": items["Coke"]["id"]}, headers=waiter).status_code == 400

    # ---- hotel: check in with advance, charge dinner to room, folio, checkout
    room = next(r for r in rooms if r["number"] == "103")  # Double, Rs 2500
    ci = c.post("/api/stays", json={"room_id": room["id"], "guest_name": "John Smith", "nationality": "UK",
                                    "id_type": "Passport", "id_number": "P123", "nights": 2,
                                    "advance": {"method": "cash", "amount": 2000}}, headers=recep)
    assert ci.status_code == 200, ci.text
    st = ci.json()
    assert st["bill"]["nights"] == 2 and close(st["bill"]["room_charge"], 5000)
    assert c.post("/api/stays", json={"room_id": room["id"], "guest_name": "X"}, headers=recep).status_code == 400  # occupied

    o2 = c.post("/api/orders", json={"table_id": tables[1]["id"]}, headers=waiter).json()
    c.post(f"/api/orders/{o2['id']}/items", json={"menu_item_id": items["Veg Dal Bhat Set"]["id"], "qty": 1}, headers=waiter)
    ch = c.post(f"/api/orders/{o2['id']}/charge-room", json={"stay_id": st["id"]}, headers=waiter)
    assert ch.status_code == 200 and ch.json()["status"] == "charged", ch.text

    c.post(f"/api/stays/{st['id']}/folio", json={"description": "Laundry", "qty": 1, "price": 300}, headers=recep)
    d = c.get(f"/api/stays/{st['id']}", headers=recep).json()["bill"]
    # room 5000 + laundry 300 = 5300; +10% = 5830; +13% VAT = 6587.9 ; restaurant 350*1.1*1.13 = 435.05
    assert close(d["room_total"], 6587.90), d["room_total"]
    assert close(d["restaurant_total"], 435.05), d["restaurant_total"]
    assert close(d["grand_total"], 7022.95) and close(d["due"], 5022.95), d

    # same-day checkout: only 1 night billed (actual stay), booked 2
    out = c.post(f"/api/stays/{st['id']}/checkout", json={"payments": [{"method": "cash", "amount": 1}]}, headers=recep)
    assert out.status_code == 400, "wrong payment must be rejected"
    b = c.get(f"/api/stays/{st['id']}", headers=recep).json()
    assert b["status"] == "in"
    due = c.post(f"/api/stays/{st['id']}/checkout", json={"payments": []}, headers=recep)
    assert due.status_code == 400
    # actual checkout bill = 1 night
    one = 2500 + 300
    room_total = round(one * 1.1 * 1.13, 2)
    due_amt = round(room_total + 435.05 - 2000, 2)
    out = c.post(f"/api/stays/{st['id']}/checkout", json={"payments": [{"method": "fonepay", "amount": due_amt}]}, headers=recep)
    assert out.status_code == 200, out.text
    j = out.json()
    assert j["status"] == "out" and j["bill_no"].startswith("H-2083-84-") and j["bill"]["nights"] == 1
    assert close(j["bill"]["due"], 0), j["bill"]
    assert c.get("/api/rooms", headers=recep).json()[2]["status"] == "cleaning"
    assert c.post(f"/api/rooms/{room['id']}/status", json={"status": "available"}, headers=recep).status_code == 200

    # ---- inventory: purchase raises stock + cost; waste lowers it
    sup = c.get("/api/suppliers", headers=owner).json()[0]
    p = c.post("/api/purchases", json={"supplier_id": sup["id"], "invoice_no": "B-77", "lines": [
        {"item_id": inv["Rice"]["id"], "qty": 50, "unit_cost": 115}]}, headers=owner)
    assert p.status_code == 200 and close(p.json()["total"], 5750)
    r = {i["name"]: i for i in c.get("/api/inventory", headers=owner).json()}["Rice"]
    assert close(r["stock"], 110 - 0.25) and r["cost"] == 115, r  # 60 + 50 - 0.25 sold (dal bhat)
    c.post(f"/api/inventory/{r['id']}/adjust", json={"kind": "waste", "qty": 2, "note": "wet"}, headers=owner)
    r = {i["name"]: i for i in c.get("/api/inventory", headers=owner).json()}["Rice"]
    assert close(r["stock"], 107.75)
    # the list shows who last changed stock by hand (purchases / sales don't count as manual)
    lc = r["last_change"]
    assert lc and lc["kind"] == "waste" and close(lc["qty"], -2) and lc["by"] and lc["note"] == "wet" and lc["at"], lc
    untouched = [i for i in c.get("/api/inventory", headers=owner).json() if i["name"] != "Rice"]
    assert untouched and all(i["last_change"] is None for i in untouched), "only hand-changed items carry a tag"
    # a later count by another user replaces it (store user does the count)
    c.post(f"/api/inventory/{r['id']}/adjust", json={"kind": "adjust", "set_to": 100, "note": "monthly count"}, headers=store)
    lc = {i["name"]: i for i in c.get("/api/inventory", headers=owner).json()}["Rice"]["last_change"]
    assert lc["kind"] == "adjust" and close(lc["qty"], -7.75) and lc["by"] != "" and lc["note"] == "monthly count", lc
    # stock taken for cooking by hand ("Used in kitchen") - for dishes whose portion can't be fixed in a recipe
    assert c.post(f"/api/inventory/{r['id']}/adjust", json={"kind": "bogus", "qty": 1}, headers=store).status_code == 400
    c.post(f"/api/inventory/{r['id']}/adjust", json={"kind": "use", "qty": 12.5, "note": "lunch rush"}, headers=store)
    rr = {i["name"]: i for i in c.get("/api/inventory", headers=owner).json()}["Rice"]
    assert close(rr["stock"], 87.5) and rr["last_change"]["kind"] == "use" and close(rr["last_change"]["qty"], -12.5), rr
    used = {i["name"]: i for i in c.get("/api/reports/stock", headers=owner).json()["items"]}["Rice"]["used"]
    assert close(used, 0.25 + 12.5), used  # counted as used, not as waste

    # ---- dashboard & reports
    dash = c.get("/api/dashboard", headers=owner).json()
    assert close(dash["today"]["restaurant"], 671.22 + 435.05), dash["today"]
    assert close(dash["today"]["rooms"], room_total), dash["today"]
    assert dash["rooms"]["total"] == 18 and dash["rooms"]["occupied"] == 0
    assert len(dash["series"]) == 7
    rep = c.get("/api/reports/sales", headers=owner).json()
    assert rep["totals"]["bills"] == 3 and close(rep["totals"]["total"], dash["today"]["total"])
    book = c.get("/api/reports/sales-book", headers=owner).json()
    assert len(book) == 3 and all(close(x["taxable"] * 0.13, x["vat"]) for x in book), book
    assert c.get("/api/reports/stock", headers=owner).json()["total_value"] > 0

    # ---- PAN-only business: no VAT anywhere, even though the VAT % field still says 13
    assert c.put("/api/settings", json={"tax_mode": "pan"}, headers=owner).status_code == 200
    o3 = c.post("/api/orders", json={"table_id": tables[2]["id"]}, headers=waiter).json()
    o3 = c.post(f"/api/orders/{o3['id']}/items", json={"menu_item_id": items["Coke"]["id"], "qty": 2}, headers=waiter).json()
    assert close(o3["subtotal"], 200) and close(o3["service_charge"], 20) and o3["vat"] == 0 and close(o3["total"], 220), o3
    p3 = c.post(f"/api/orders/{o3['id']}/pay", json={"payments": [{"method": "cash", "amount": 220}]}, headers=waiter)
    assert p3.status_code == 200 and p3.json()["vat"] == 0
    room2 = next(r for r in rooms if r["number"] == "105")
    st2 = c.post("/api/stays", json={"room_id": room2["id"], "guest_name": "Sita", "nights": 1}, headers=recep).json()
    assert st2["bill"]["vat"] == 0 and close(st2["bill"]["room_total"], 2750), st2["bill"]
    book = c.get("/api/reports/sales-book", headers=owner).json()
    assert [x["vat"] for x in book if x["total"] == 220] == [0]
    assert c.get("/api/settings", headers=owner).json()["vat_rate"] == "13"  # setting kept, just not applied

    # ---- a bill left open while the tax mode changes must follow the new rules (screen total == amount due)
    assert c.put("/api/settings", json={"tax_mode": "vat"}, headers=owner).status_code == 200
    o4 = c.post("/api/orders", json={"table_id": tables[3]["id"]}, headers=waiter).json()
    o4 = c.post(f"/api/orders/{o4['id']}/items", json={"menu_item_id": items["Coke"]["id"], "qty": 1}, headers=waiter).json()
    assert close(o4["total"], 124.3), o4  # 100 + 10% service, then 13% VAT
    assert c.put("/api/settings", json={"tax_mode": "pan"}, headers=owner).status_code == 200
    seen = c.get(f"/api/orders/{o4['id']}", headers=waiter).json()
    assert seen["vat"] == 0 and close(seen["total"], 110), seen
    tbl = next(t for t in c.get("/api/tables", headers=waiter).json() if t["id"] == tables[3]["id"])
    assert close(tbl["order"]["total"], 110), tbl
    assert c.post(f"/api/orders/{o4['id']}/pay", json={"payments": [{"method": "cash", "amount": 110}]}, headers=waiter).status_code == 200

    # ---- menu categories say where their items are prepared (kitchen / bar)
    stations = {m["name"]: m["station"] for m in c.get("/api/menu", headers=owner).json()}
    assert stations["Beer & Spirits"] == stations["Cold Drinks"] == "bar" and stations["Nepali Meals"] == "kitchen", stations
    assert c.post("/api/menu/categories", json={"name": "X", "station": "moon"}, headers=owner).status_code == 400
    juice = c.post("/api/menu/categories", json={"name": "Juices", "station": "bar"}, headers=owner).json()
    assert juice["station"] == "bar"
    j1 = c.post("/api/menu/items", json={"category_id": juice["id"], "name": "Mango Juice", "price": 150}, headers=owner).json()
    assert j1["station"] == "bar", j1  # inherited from its category
    j2 = c.post("/api/menu/items", json={"category_id": juice["id"], "name": "Hot Lemon", "price": 90, "station": "kitchen"}, headers=owner).json()
    assert j2["station"] == "kitchen", j2  # explicit choice wins
    assert c.post("/api/menu/items", json={"category_id": juice["id"], "name": "Y", "price": 1, "station": "moon"}, headers=owner).status_code == 400
    kitchen_only = c.post("/api/menu/categories", json={"name": "Hot Drinks"}, headers=owner).json()
    assert kitchen_only["station"] == "kitchen"
    # moving a whole category moves the items already in it
    assert c.put(f"/api/menu/categories/{juice['id']}", json={"name": "Juices", "station": "kitchen"}, headers=owner).status_code == 200
    cat_now = next(m for m in c.get("/api/menu", headers=owner).json() if m["id"] == juice["id"])
    assert cat_now["station"] == "kitchen" and {i["station"] for i in cat_now["items"]} == {"kitchen"}, cat_now
    # and the kitchen screen filter follows the item's station
    ob = c.post("/api/orders", json={"kind": "takeaway"}, headers=waiter).json()
    c.post(f"/api/orders/{ob['id']}/items", json={"menu_item_id": items["Coke"]["id"], "qty": 1}, headers=waiter)
    c.post(f"/api/orders/{ob['id']}/kot", headers=waiter)
    assert any(t for t in c.get("/api/kitchen?station=bar", headers=owner).json()), "bar ticket expected"
    assert c.get("/api/kitchen?station=kitchen", headers=owner).json() == [] or all(
        all(i["station"] == "kitchen" for i in t["items"]) for t in c.get("/api/kitchen?station=kitchen", headers=owner).json())
    c.post(f"/api/orders/{ob['id']}/void", json={"reason": "test"}, headers=owner)

    # ---- room types are a managed list (add / rename / delete, like stock categories)
    rt = {x["name"]: x for x in c.get("/api/room-types", headers=owner).json()}
    assert {"Single", "Double", "Twin", "Deluxe", "Family", "Suite"} <= set(rt) and rt["Double"]["count"] > 3 and rt["Double"]["rate"] == 2500, rt
    assert c.post("/api/room-types", json={"name": "Penthouse", "rate": 9000}, headers=waiter).status_code == 403
    assert c.post("/api/room-types", json={"name": "  "}, headers=owner).status_code == 400
    assert c.post("/api/room-types", json={"name": " double "}, headers=owner).status_code == 400  # duplicate, any case
    assert c.post("/api/room-types", json={"name": "X", "rate": -5}, headers=owner).status_code == 422
    pent = c.post("/api/room-types", json={"name": "Penthouse", "name_ne": "पेन्टहाउस", "rate": 9000}, headers=owner).json()
    assert pent["count"] == 0 and pent["rate"] == 9000
    assert c.post("/api/rooms", json={"number": "901", "type": "Nope", "floor": 9, "rate": 1}, headers=owner).status_code == 400
    r901 = c.post("/api/rooms", json={"number": "901", "type": "Penthouse", "floor": 9, "rate": 9000}, headers=owner).json()
    assert next(r for r in c.get("/api/rooms", headers=owner).json() if r["number"] == "901")["type_ne"] == "पेन्टहाउस"
    assert c.delete(f"/api/room-types/{pent['id']}", headers=owner).status_code == 400  # a room uses it
    assert c.put(f"/api/room-types/{pent['id']}", json={"name": "Sky Suite", "name_ne": "", "rate": 9500}, headers=owner).status_code == 200
    assert next(r for r in c.get("/api/rooms", headers=owner).json() if r["number"] == "901")["type"] == "Sky Suite"  # rename follows
    assert c.put(f"/api/rooms/{r901['id']}", json={"number": "901", "type": "Double", "floor": 9, "rate": 2500}, headers=owner).status_code == 200
    assert c.delete(f"/api/room-types/{pent['id']}", headers=owner).status_code == 200  # now unused
    assert "Sky Suite" not in {x["name"] for x in c.get("/api/room-types", headers=owner).json()}

    # ---- a table tapped by mistake (nothing ordered) can be thrown away; one with items cannot
    tl = c.get("/api/tables", headers=waiter).json()
    free_t = next(t for t in tl if not t["order"])
    eo = c.post("/api/orders", json={"table_id": free_t["id"]}, headers=waiter).json()
    assert next(t for t in c.get("/api/tables", headers=waiter).json() if t["id"] == free_t["id"])["order"]["items"] == 0
    assert c.delete(f"/api/orders/{eo['id']}", headers=waiter).status_code == 200
    assert next(t for t in c.get("/api/tables", headers=waiter).json() if t["id"] == free_t["id"])["order"] is None
    assert c.delete(f"/api/orders/{eo['id']}", headers=waiter).status_code == 404
    eo = c.post("/api/orders", json={"table_id": free_t["id"]}, headers=waiter).json()
    c.post(f"/api/orders/{eo['id']}/items", json={"menu_item_id": items["Coke"]["id"], "qty": 1}, headers=waiter)
    assert c.delete(f"/api/orders/{eo['id']}", headers=waiter).status_code == 400
    c.post(f"/api/orders/{eo['id']}/void", json={"reason": "test"}, headers=owner)

    # ---- cancel a check-in made by mistake (manager/owner only; not once money was taken)
    manager = login("manager", "manager123")
    avail = [r for r in c.get("/api/rooms", headers=owner).json() if r["status"] == "available"]
    assert len(avail) >= 2
    mk = c.post("/api/stays", json={"room_id": avail[0]["id"], "guest_name": "Oops", "nights": 1}, headers=recep).json()
    assert c.post(f"/api/stays/{mk['id']}/cancel", json={"reason": "wrong room"}, headers=recep).status_code == 403
    assert c.post(f"/api/stays/{mk['id']}/cancel", json={"reason": "wrong room"}, headers=manager).status_code == 200
    rm = next(r for r in c.get("/api/rooms", headers=owner).json() if r["id"] == avail[0]["id"])
    assert rm["status"] == "available" and rm["stay"] is None, rm
    assert mk["id"] not in [x["id"] for x in c.get("/api/stays?status=in", headers=owner).json()]
    assert mk["id"] not in [x["id"] for x in c.get("/api/stays?status=out", headers=owner).json()]
    cancelled = c.get("/api/stays?status=cancelled", headers=owner).json()
    assert [x["id"] for x in cancelled] == [mk["id"]] and cancelled[0]["cancel_reason"] == "wrong room" and cancelled[0]["cancelled_by"] and cancelled[0]["checkout_at"]
    assert c.post(f"/api/stays/{mk['id']}/cancel", json={}, headers=owner).status_code == 400  # already closed
    assert c.post("/api/stays", json={"room_id": avail[0]["id"], "guest_name": "Again", "nights": 1}, headers=recep).status_code == 200  # room can be used again
    mk2 = c.post("/api/stays", json={"room_id": avail[1]["id"], "guest_name": "Paid", "nights": 1,
                                     "advance": {"method": "cash", "amount": 500}}, headers=recep).json()
    r2 = c.post(f"/api/stays/{mk2['id']}/cancel", json={}, headers=owner)
    assert r2.status_code == 400 and "500" in r2.json()["detail"], r2.text  # money taken -> check out instead

    # ---- quick room charges are a managed list (Laundry, Extra bed...)
    rc = {x["name"]: x for x in c.get("/api/room-charges", headers=owner).json()}
    assert {"Laundry", "Extra bed", "Late checkout"} <= set(rc) and rc["Laundry"]["price"] == 300, rc
    assert "room_charges_seeded" not in c.get("/api/settings", headers=owner).json()
    assert c.get("/api/room-charges", headers=waiter).status_code == 403  # waiters never see room bills
    assert c.post("/api/room-charges", json={"name": "Spa", "price": 2000}, headers=waiter).status_code == 403
    assert c.post("/api/room-charges", json={"name": " "}, headers=owner).status_code == 400
    assert c.post("/api/room-charges", json={"name": " laundry "}, headers=owner).status_code == 400
    assert c.post("/api/room-charges", json={"name": "Spa", "price": -1}, headers=owner).status_code == 422
    spa = c.post("/api/room-charges", json={"name": "Spa", "name_ne": "स्पा", "price": 2000}, headers=owner).json()
    assert c.put(f"/api/room-charges/{spa['id']}", json={"name": "Massage", "name_ne": "", "price": 2500}, headers=owner).json()["price"] == 2500
    assert c.delete(f"/api/room-charges/{spa['id']}", headers=owner).status_code == 200
    assert "Massage" not in {x["name"] for x in c.get("/api/room-charges", headers=owner).json()}
    assert c.delete(f"/api/room-charges/{spa['id']}", headers=owner).status_code == 404

    # ---- stock categories & units are managed lists
    meta = c.get("/api/stock-meta", headers=owner).json()
    assert {"Food", "Drinks"} <= {x["name"] for x in meta["categories"]} and {"kg", "ltr", "pcs"} <= {x["name"] for x in meta["units"]}
    food = next(x for x in meta["categories"] if x["name"] == "Food")
    assert food["count"] > 5, food
    dairy = c.post("/api/stock-categories", json={"name": "Dairy", "name_ne": "दुग्ध"}, headers=store)
    assert dairy.status_code == 200, dairy.text
    assert c.post("/api/stock-categories", json={"name": " dairy "}, headers=owner).status_code == 400  # duplicate, any case
    assert c.post("/api/units", json={"name": "  "}, headers=owner).status_code == 400
    assert c.post("/api/units", json={"name": "crate"}, headers=waiter).status_code == 403
    assert c.post("/api/units", json={"name": "crate"}, headers=owner).status_code == 200
    bad = c.post("/api/inventory", json={"name": "Paneer", "category": "Nope", "unit": "kg"}, headers=owner)
    assert bad.status_code == 400
    ok = c.post("/api/inventory", json={"name": "Paneer", "category": "Dairy", "unit": "crate", "opening_stock": 2}, headers=owner)
    assert ok.status_code == 200 and ok.json()["category"] == "Dairy"
    assert c.delete(f"/api/stock-categories/{dairy.json()['id']}", headers=owner).status_code == 400  # in use
    assert c.put(f"/api/stock-categories/{dairy.json()['id']}", json={"name": "Dairy & Eggs"}, headers=owner).status_code == 200
    assert next(i for i in c.get("/api/inventory", headers=owner).json() if i["name"] == "Paneer")["category"] == "Dairy & Eggs"
    unused = c.post("/api/units", json={"name": "tray"}, headers=owner).json()
    assert c.delete(f"/api/units/{unused['id']}", headers=owner).status_code == 200

    # ---- users / backup
    assert c.get("/api/users", headers=waiter).status_code == 403
    assert c.get("/api/backup", headers=owner).status_code == 200
    print("ALL SMOKE TESTS PASSED")
