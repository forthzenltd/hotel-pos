"""Creates the payroll rules on first start, and a small set of demo staff + attendance so the screens can be tried."""
from __future__ import annotations

import random
from datetime import datetime, time, timedelta

from sqlalchemy.orm import Session

from ..core import now
from ..models import (PayAmount, PayAttendance, PayBatch, PayComponent, PayEmployee, PayParam, PayProfile, PaySetting,
                      PaySlab, User)
from .payroll import BUILTIN_COMPONENTS, PARAM_DEFS, SLAB_DEFS

PROFILES = [
    ("8384", "8384", "8384 method (FY 2083/84 slabs)", "2083/84",
     "Contributions are calculated (PF x2 + gratuity + ARF + medical). One set of slabs for everyone. Life insurance is subtracted. "
     "These slabs are the Nepal FY 2083/84 individual rates."),
    ("salary", "salary", "Salary method (Single / Couple slabs)", "2082/83",
     "Total contribution is entered. Separate Single / Couple slabs. Life insurance is not subtracted. "
     "These slabs are the PREVIOUS year's (FY 2082/83) - Nepal removed the Single/Couple difference from FY 2083/84."),
]


def ensure_rules(db: Session):
    """Fill in anything missing (never overwrites what the owner has edited)."""
    for code, kind, name, fy, note in PROFILES:
        p = db.query(PayProfile).filter(PayProfile.code == code).first()
        if not p:
            p = PayProfile(code=code, kind=kind, name=name, fiscal_year=fy, note=note)
            db.add(p)
            db.flush()
            for key, label, unit, pnote, val in PARAM_DEFS[kind]:
                db.add(PayParam(profile_id=p.id, key=key, label=label, unit=unit, note=pnote, value=val))
            for grp, rows in SLAB_DEFS[kind].items():
                for i, (width, rate, lab) in enumerate(rows):
                    db.add(PaySlab(profile_id=p.id, grp=grp, seq=i, width=width, rate=rate, label=lab))
        else:  # new rule keys added by a later version
            have = {x.key for x in p.params}
            for key, label, unit, pnote, val in PARAM_DEFS[kind]:
                if key not in have:
                    db.add(PayParam(profile_id=p.id, key=key, label=label, unit=unit, note=pnote, value=val))
    have = {c.code for c in db.query(PayComponent)}
    for code, name, name_ne, grp, period, sort, note, _ in BUILTIN_COMPONENTS:
        if code not in have:
            db.add(PayComponent(code=code, name=name, name_ne=name_ne, grp=grp, period=period, builtin=True, enabled=True, sort=sort, note=note))
    db.commit()


DEMO = [
    # code, name, name_ne, designation, profile, tax_status, gender, ssf, user, {component: amount as typed (monthly / yearly)}
    ("E001", "Ram Bahadur Thapa", "राम बहादुर थापा", "Manager", "8384", "single", "M", False, "manager",
     {"basic": 55000, "grade": 5000, "allowance": 8000, "dashain": 55000, "force_leave": 20000, "bonus": 60000, "leave_encashment": 25000, "life_insurance": 30000}),
    ("E002", "Sita Gurung", "सीता गुरुङ", "Receptionist", "8384", "single", "F", True, "reception",
     {"basic": 28000, "grade": 2000, "allowance": 3000, "dashain": 28000, "bonus": 30000, "life_insurance": 20000}),
    ("E003", "Hari Prasad Sharma", "हरि प्रसाद शर्मा", "Head cook", "8384", "single", "M", False, "kitchen",
     {"basic": 38000, "grade": 3000, "allowance": 4000, "dashain": 38000, "bonus": 40000, "force_leave": 12000, "leave_encashment": 10000, "life_insurance": 45000}),
    ("E004", "Maya Tamang", "माया तामाङ", "Waiter", "8384", "single", "F", True, "waiter",
     {"basic": 18000, "grade": 1000, "allowance": 2500, "dashain": 18000, "bonus": 18000}),
    ("E005", "Binod Karki", "बिनोद कार्की", "Accountant (Salary method)", "salary", "couple", "M", False, None,
     {"basic": 60000, "grade": 6000, "allowance": 10000, "dashain": 60000, "bonus": 70000, "force_leave": 20000, "leave_encashment": 30000, "total_contribution": 450000}),
    ("E006", "Kamala Rai", "कमला राई", "Housekeeper", "8384", "single", "F", False, "store",
     {"basic": 15000, "grade": 500, "allowance": 2000, "dashain": 15000, "bonus": 15000}),
]


def seed_demo(db: Session):
    """Once only. Demo rows are marked so they can be removed with one click in Payroll -> Setup."""
    if db.get(PaySetting, "demo_seeded"):
        return
    db.add(PaySetting(key="demo_seeded", value="1"))
    if db.query(PayEmployee).count():  # real data already there: add nothing
        db.commit()
        return
    comps = {c.code: c for c in db.query(PayComponent)}
    users = {u.username: u.id for u in db.query(User)}
    emps = []
    for code, name, name_ne, desig, prof, status, gender, ssf, uname, amounts in DEMO:
        e = PayEmployee(code=code, name=name, name_ne=name_ne, designation=desig, profile_code=prof, tax_status=status,
                        gender=gender, ssf_member=ssf, user_id=users.get(uname), is_demo=True, note="Demo data")
        db.add(e)
        db.flush()
        for ccode, amt in amounts.items():
            db.add(PayAmount(employee_id=e.id, component_id=comps[ccode].id, amount=amt, source="manual", updated_at=now()))
        emps.append(e)
    # ~60 days of check-in / check-out, a few absences, half days and a missing check-out
    batch = PayBatch(kind="attendance", filename="demo-attendance.csv", created_at=now(), note="") if False else PayBatch(
        kind="attendance", filename="demo-attendance.csv", created_at=now())
    db.add(batch)
    db.flush()
    rnd = random.Random(83)
    today = now().date()
    ok = 0
    for e in emps:
        for back in range(60, -1, -1):
            d = today - timedelta(days=back)
            if d.weekday() == 5:  # Saturday = weekly off
                continue
            roll = rnd.random()
            if roll < 0.05:
                continue  # absent
            cin = datetime.combine(d, time(8, 45)) + timedelta(minutes=rnd.randint(0, 40))
            if roll < 0.08:  # half day
                cout = cin + timedelta(hours=4, minutes=rnd.randint(0, 40))
            elif roll < 0.10:  # forgot to check out
                cout = None
            else:
                cout = cin + timedelta(hours=8, minutes=rnd.randint(0, 90))
            hours = round((cout - cin).total_seconds() / 3600, 2) if cout else 0.0
            db.add(PayAttendance(employee_id=e.id, work_date=d, check_in=cin, check_out=cout, hours=hours, source="csv", batch_id=batch.id))
            ok += 1
    batch.rows_ok = ok
    db.commit()


def ensure_payroll(db: Session):
    ensure_rules(db)
    seed_demo(db)
