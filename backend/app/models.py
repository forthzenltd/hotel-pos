from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    username: Mapped[str] = mapped_column(String(40), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    # owner | manager | reception | waiter | kitchen | store
    role: Mapped[str] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class Counter(Base):
    """Running bill numbers, one series per (prefix, fiscal year)."""
    __tablename__ = "counters"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[int] = mapped_column(Integer, default=0)


# ---------------------------------------------------------------- rooms
class RoomType(Base):
    """Managed list of room types (Single, Double, Deluxe...). Room.type stores the name."""
    __tablename__ = "room_types"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(30), unique=True)
    name_ne: Mapped[str] = mapped_column(String(40), default="")
    rate: Mapped[float] = mapped_column(Float, default=0)  # usual rate per night: pre-fills a new room


class RoomCharge(Base):
    """Quick extra charges offered when adding to a room bill (Laundry, Extra bed...). Folio rows keep the text, so deleting is always safe."""
    __tablename__ = "room_charges"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    name_ne: Mapped[str] = mapped_column(String(80), default="")
    price: Mapped[float] = mapped_column(Float, default=0)  # usual price each, before tax


class Room(Base):
    __tablename__ = "rooms"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(10), unique=True)
    type: Mapped[str] = mapped_column(String(30), default="Double")
    floor: Mapped[int] = mapped_column(Integer, default=1)
    rate: Mapped[float] = mapped_column(Float, default=0)  # per night, before tax
    # available | occupied | cleaning | maintenance
    status: Mapped[str] = mapped_column(String(15), default="available")
    notes: Mapped[str] = mapped_column(String(200), default="")


class Stay(Base):
    __tablename__ = "stays"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    guest_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(30), default="")
    address: Mapped[str] = mapped_column(String(200), default="")
    nationality: Mapped[str] = mapped_column(String(40), default="Nepali")
    id_type: Mapped[str] = mapped_column(String(30), default="")  # Citizenship / Passport / License / Voter
    id_number: Mapped[str] = mapped_column(String(50), default="")
    customer_pan: Mapped[str] = mapped_column(String(20), default="")  # for company bills
    adults: Mapped[int] = mapped_column(Integer, default=1)
    children: Mapped[int] = mapped_column(Integer, default=0)
    rate: Mapped[float] = mapped_column(Float, default=0)
    checkin_at: Mapped[datetime] = mapped_column(DateTime)
    expected_checkout: Mapped[datetime] = mapped_column(DateTime)
    checkout_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="in")  # in | out | cancelled
    discount: Mapped[float] = mapped_column(Float, default=0)
    notes: Mapped[str] = mapped_column(String(300), default="")
    # frozen at checkout
    bill_no: Mapped[str | None] = mapped_column(String(30), nullable=True)
    fiscal_year: Mapped[str | None] = mapped_column(String(10), nullable=True)
    nights: Mapped[int] = mapped_column(Integer, default=0)
    room_total: Mapped[float] = mapped_column(Float, default=0)  # taxed room+extras
    subtotal: Mapped[float] = mapped_column(Float, default=0)
    service_charge: Mapped[float] = mapped_column(Float, default=0)
    vat: Mapped[float] = mapped_column(Float, default=0)
    grand_total: Mapped[float] = mapped_column(Float, default=0)  # room_total + restaurant charged
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    # filled when a check-in made by mistake is cancelled (status 'cancelled'; checkout_at holds the cancel time)
    cancel_reason: Mapped[str] = mapped_column(String(200), default="", server_default="")
    cancelled_by: Mapped[str] = mapped_column(String(80), default="", server_default="")

    room: Mapped[Room] = relationship()
    folio: Mapped[list["FolioItem"]] = relationship(cascade="all, delete-orphan", order_by="FolioItem.id")


class FolioItem(Base):
    """Extra charges on a guest's bill: laundry, extra bed, taxi, etc."""
    __tablename__ = "folio_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    stay_id: Mapped[int] = mapped_column(ForeignKey("stays.id"))
    description: Mapped[str] = mapped_column(String(120))
    qty: Mapped[float] = mapped_column(Float, default=1)
    price: Mapped[float] = mapped_column(Float, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime)


# ---------------------------------------------------------------- menu & POS
class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    name_ne: Mapped[str] = mapped_column(String(60), default="")
    sort: Mapped[int] = mapped_column(Integer, default=0)
    station: Mapped[str] = mapped_column(String(10), default="kitchen", server_default="kitchen")  # kitchen | bar - where its items are prepared
    items: Mapped[list["MenuItem"]] = relationship(back_populates="category")


class MenuItem(Base):
    __tablename__ = "menu_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    name: Mapped[str] = mapped_column(String(100))
    name_ne: Mapped[str] = mapped_column(String(100), default="")
    price: Mapped[float] = mapped_column(Float)
    station: Mapped[str] = mapped_column(String(10), default="kitchen")  # kitchen | bar
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    category: Mapped[Category] = relationship(back_populates="items")
    recipe: Mapped[list["Recipe"]] = relationship(cascade="all, delete-orphan")


class Recipe(Base):
    """Which stock items (and how much) one portion of a menu item consumes."""
    __tablename__ = "recipes"
    id: Mapped[int] = mapped_column(primary_key=True)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"))
    inv_item_id: Mapped[int] = mapped_column(ForeignKey("inv_items.id"))
    qty: Mapped[float] = mapped_column(Float)
    inv_item: Mapped["InvItem"] = relationship()


class DiningTable(Base):
    __tablename__ = "dining_tables"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(20), unique=True)
    seats: Mapped[int] = mapped_column(Integer, default=4)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    table_id: Mapped[int | None] = mapped_column(ForeignKey("dining_tables.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(10), default="dine")  # dine | takeaway
    stay_id: Mapped[int | None] = mapped_column(ForeignKey("stays.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | paid | charged | void
    customer: Mapped[str] = mapped_column(String(100), default="")
    customer_pan: Mapped[str] = mapped_column(String(20), default="")
    note: Mapped[str] = mapped_column(String(200), default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    subtotal: Mapped[float] = mapped_column(Float, default=0)
    discount: Mapped[float] = mapped_column(Float, default=0)
    service_charge: Mapped[float] = mapped_column(Float, default=0)
    vat: Mapped[float] = mapped_column(Float, default=0)
    total: Mapped[float] = mapped_column(Float, default=0)
    bill_no: Mapped[str | None] = mapped_column(String(30), nullable=True)
    fiscal_year: Mapped[str | None] = mapped_column(String(10), nullable=True)
    kot_counter: Mapped[int] = mapped_column(Integer, default=0)

    table: Mapped[DiningTable | None] = relationship()
    items: Mapped[list["OrderItem"]] = relationship(cascade="all, delete-orphan", order_by="OrderItem.id")


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"))
    name: Mapped[str] = mapped_column(String(100))
    name_ne: Mapped[str] = mapped_column(String(100), default="")
    station: Mapped[str] = mapped_column(String(10), default="kitchen")
    price: Mapped[float] = mapped_column(Float)
    qty: Mapped[int] = mapped_column(Integer, default=1)
    note: Mapped[str] = mapped_column(String(120), default="")
    kot_no: Mapped[int | None] = mapped_column(Integer, nullable=True)  # None = not sent to kitchen yet
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="new")  # new | preparing | ready | served
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    ref_type: Mapped[str] = mapped_column(String(10))  # order | stay
    ref_id: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(10), default="payment")  # payment | advance
    method: Mapped[str] = mapped_column(String(10))  # cash | esewa | khalti | fonepay | card | bank
    amount: Mapped[float] = mapped_column(Float)
    reference: Mapped[str] = mapped_column(String(60), default="")  # txn id / last 4 digits
    created_at: Mapped[datetime] = mapped_column(DateTime)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


# ---------------------------------------------------------------- inventory
class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str] = mapped_column(String(30), default="")
    address: Mapped[str] = mapped_column(String(150), default="")
    pan: Mapped[str] = mapped_column(String(20), default="")


class StockCategory(Base):
    """Managed list of stock categories (Food, Drinks, Housekeeping...)."""
    __tablename__ = "stock_categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(30), unique=True)
    name_ne: Mapped[str] = mapped_column(String(30), default="")


class Unit(Base):
    """Managed list of measuring units (kg, ltr, pcs...)."""
    __tablename__ = "units"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(15), unique=True)
    name_ne: Mapped[str] = mapped_column(String(30), default="")


class InvItem(Base):
    __tablename__ = "inv_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    name_ne: Mapped[str] = mapped_column(String(100), default="")
    category: Mapped[str] = mapped_column(String(30), default="Food")  # Food | Drinks | Housekeeping | Other
    unit: Mapped[str] = mapped_column(String(15), default="pcs")
    stock: Mapped[float] = mapped_column(Float, default=0)
    reorder_level: Mapped[float] = mapped_column(Float, default=0)
    cost: Mapped[float] = mapped_column(Float, default=0)  # latest cost per unit
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class StockMove(Base):
    __tablename__ = "stock_moves"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("inv_items.id"))
    kind: Mapped[str] = mapped_column(String(10))  # purchase | sale | use | adjust | waste | return | opening
    qty: Mapped[float] = mapped_column(Float)  # signed: + in, - out
    unit_cost: Mapped[float] = mapped_column(Float, default=0)
    ref: Mapped[str] = mapped_column(String(40), default="")
    note: Mapped[str] = mapped_column(String(200), default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    item: Mapped[InvItem] = relationship()


class Purchase(Base):
    __tablename__ = "purchases"
    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True)
    invoice_no: Mapped[str] = mapped_column(String(40), default="")
    total: Mapped[float] = mapped_column(Float, default=0)
    paid: Mapped[float] = mapped_column(Float, default=0)
    note: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    supplier: Mapped[Supplier | None] = relationship()
    lines: Mapped[list["PurchaseLine"]] = relationship(cascade="all, delete-orphan")


class PurchaseLine(Base):
    __tablename__ = "purchase_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_id: Mapped[int] = mapped_column(ForeignKey("purchases.id"))
    item_id: Mapped[int] = mapped_column(ForeignKey("inv_items.id"))
    qty: Mapped[float] = mapped_column(Float)
    unit_cost: Mapped[float] = mapped_column(Float)
    item: Mapped[InvItem] = relationship()


# ---------------------------------------------------------------- payroll (separate dashboard at /payroll)
class PayProfile(Base):
    """A calculation method with its own rules: 'salary' (Salary sheet) or '8384' (8384 sheet). Never mixed."""
    __tablename__ = "pay_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    kind: Mapped[str] = mapped_column(String(10))  # salary | 8384 (picks the calculation sequence)
    name: Mapped[str] = mapped_column(String(80))
    fiscal_year: Mapped[str] = mapped_column(String(10), default="")  # the Nepal fiscal year these rules belong to
    note: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    params: Mapped[list["PayParam"]] = relationship(cascade="all, delete-orphan", order_by="PayParam.id")
    slabs: Mapped[list["PaySlab"]] = relationship(cascade="all, delete-orphan", order_by="PaySlab.seq")


class PayParam(Base):
    """One configurable number (PF %, deduction cap, credit %...). Nothing is hard-coded in the calculation."""
    __tablename__ = "pay_params"
    __table_args__ = (UniqueConstraint("profile_id", "key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("pay_profiles.id"))
    key: Mapped[str] = mapped_column(String(40))
    value: Mapped[float] = mapped_column(Float, default=0)
    label: Mapped[str] = mapped_column(String(100), default="")
    unit: Mapped[str] = mapped_column(String(6), default="")  # % | Rs | x | ""
    note: Mapped[str] = mapped_column(String(300), default="")


class PaySlab(Base):
    __tablename__ = "pay_slabs"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("pay_profiles.id"))
    grp: Mapped[str] = mapped_column(String(10), default="all")  # single | couple | all
    seq: Mapped[int] = mapped_column(Integer, default=0)
    width: Mapped[float | None] = mapped_column(Float, nullable=True)  # size of this band; empty = "and above"
    rate: Mapped[float] = mapped_column(Float, default=0)  # percent
    label: Mapped[str] = mapped_column(String(30), default="")


class PayComponent(Base):
    """Salary parts the admin can switch on/off or add (allowance types). Off = hidden everywhere and counted as zero."""
    __tablename__ = "pay_components"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    name_ne: Mapped[str] = mapped_column(String(80), default="")
    grp: Mapped[str] = mapped_column(String(12))  # earning | contribution | deduction | rule
    period: Mapped[str] = mapped_column(String(8), default="annual")  # monthly | annual | calc (calculated, not entered)
    builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    sort: Mapped[int] = mapped_column(Integer, default=100)
    note: Mapped[str] = mapped_column(String(300), default="")


class PayEmployee(Base):
    __tablename__ = "pay_employees"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    name_ne: Mapped[str] = mapped_column(String(100), default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)  # login of this person, if any
    designation: Mapped[str] = mapped_column(String(60), default="")
    profile_code: Mapped[str] = mapped_column(String(20), default="8384")
    tax_status: Mapped[str] = mapped_column(String(8), default="single")  # single | couple (Salary profile)
    gender: Mapped[str] = mapped_column(String(1), default="M")  # M | F (8384 profile: female credit)
    ssf_member: Mapped[bool] = mapped_column(Boolean, default=False)  # contributes to Social Security Fund -> 1% SST waived
    track_attendance: Mapped[bool] = mapped_column(Boolean, default=True)  # pay follows check-in/out records
    monthly_salary: Mapped[float] = mapped_column(Float, default=0)
    required_daily_hours: Mapped[float] = mapped_column(Float, default=6)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str] = mapped_column(String(200), default="")


class PayAmount(Base):
    """One salary input of one employee, as typed for that component's period (monthly or annual)."""
    __tablename__ = "pay_amounts"
    __table_args__ = (UniqueConstraint("employee_id", "component_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("pay_employees.id"))
    component_id: Mapped[int] = mapped_column(ForeignKey("pay_components.id"))
    amount: Mapped[float] = mapped_column(Float, default=0)
    source: Mapped[str] = mapped_column(String(10), default="manual")  # manual | import
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PaySalaryHistory(Base):
    __tablename__ = "pay_salary_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("pay_employees.id"))
    effective_date: Mapped[date] = mapped_column(Date)
    monthly_salary: Mapped[float] = mapped_column(Float)
    required_daily_hours: Mapped[float] = mapped_column(Float)


class PayBatch(Base):
    """One CSV upload (attendance or salary inputs) so it can be traced and undone."""
    __tablename__ = "pay_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))  # attendance | employees
    filename: Mapped[str] = mapped_column(String(120), default="")
    rows_ok: Mapped[int] = mapped_column(Integer, default=0)
    rows_bad: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class PayAttendance(Base):
    """Check-in / check-out of one employee on one day (imported from CSV or typed)."""
    __tablename__ = "pay_attendance"
    __table_args__ = (UniqueConstraint("employee_id", "work_date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("pay_employees.id"))
    work_date: Mapped[date] = mapped_column(Date)
    check_in: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    check_out: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    hours: Mapped[float] = mapped_column(Float, default=0)
    source: Mapped[str] = mapped_column(String(10), default="csv")  # csv | manual
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("pay_batches.id"), nullable=True)


class PaySetting(Base):
    __tablename__ = "pay_settings"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(String(100), default="")


class PayRun(Base):
    """A monthly payroll. Keeps a copy of the rules used, so an old month can always be reproduced."""
    __tablename__ = "pay_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    fiscal_year: Mapped[str] = mapped_column(String(10), default="")
    label: Mapped[str] = mapped_column(String(40))
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(8), default="draft")  # draft | final
    config_json: Mapped[str] = mapped_column(Text, default="{}")
    totals_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    lines: Mapped[list["PayRunLine"]] = relationship(cascade="all, delete-orphan", order_by="PayRunLine.id")


class PayRunLine(Base):
    __tablename__ = "pay_run_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("pay_runs.id"))
    employee_id: Mapped[int] = mapped_column(Integer)
    employee_name: Mapped[str] = mapped_column(String(100), default="")
    profile_code: Mapped[str] = mapped_column(String(20), default="")
    gross: Mapped[float] = mapped_column(Float, default=0)  # monthly pay before deductions, after absence
    employee_pf: Mapped[float] = mapped_column(Float, default=0)
    tax: Mapped[float] = mapped_column(Float, default=0)
    net: Mapped[float] = mapped_column(Float, default=0)
    detail_json: Mapped[str] = mapped_column(Text, default="{}")  # attendance, split and the full tax breakdown
