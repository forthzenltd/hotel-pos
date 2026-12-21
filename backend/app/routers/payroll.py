"""Payroll dashboard API (owner only): staff salary set-up, tax rules, check-in/out CSV import, monthly runs, reports."""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core import get_settings, need, now, row, today
from ..db import get_db
from ..models import (PayAmount, PayAttendance, PayBatch, PayComponent, PayEmployee, PayParam, PayProfile, PayRun,
                      PayRunLine, PaySalaryHistory, PaySetting, PaySlab, User)
from ..services import payroll as svc
from ..services import payroll_engine as eng

router = APIRouter(prefix="/api/payroll", tags=["payroll"])
guard = need("payroll")


# ------------------------------------------------------------------ rule notes shown on the dashboard
RULE_NOTES = [
    {"title": "Slabs for FY 2083/84", "status": "updated",
     "text": "From 1 Shrawan 2083 individuals pay 1% (Social Security Tax) on the first Rs 10 lakh, 10% on the next Rs 5 lakh, 20% on the next "
             "Rs 10 lakh, 27% on the next Rs 15 lakh and 29% above Rs 40 lakh. Single and Couple now use the SAME slabs. "
             "These are exactly the slabs of your '8384' sheet, so the 8384 method is the one to use for this year."},
    {"title": "Your 'Salary' sheet slabs are last year's", "status": "check",
     "text": "The Salary sheet's Single (Rs 5 lakh) / Couple (Rs 6 lakh) slabs with a 39% top rate are the FY 2082/83 rules. They are kept as a "
             "separate method (labelled 2082/83) for old-year work and comparison, and can be edited in Rules."},
    {"title": "1% Social Security Tax waiver for SSF members", "status": "added",
     "text": "Staff who contribute to the Social Security Fund do not pay the 1% first-band tax. Your Excel does not have this. "
             "It only applies to staff you tick as 'SSF member', so by default results equal your Excel."},
    {"title": "Retirement contribution deduction", "status": "same",
     "text": "Eligible deduction = lowest of (assessible income ÷ 3, total contribution, Rs 5,00,000). This matches your Excel."},
    {"title": "Life insurance limit", "status": "changed",
     "text": "Your 8384 sheet subtracts the whole life insurance premium. The Income Tax Act allows a deduction only up to a yearly limit "
             "(Rs 40,000 in the sources checked). The limit is set to Rs 40,000 in Rules; set it to 0 to remove the limit and match your Excel exactly."},
    {"title": "Female tax credit", "status": "check",
     "text": "10% of the tax for a resident woman whose income is only from employment (not for joint couple filing). "
             "Software gives it to every staff member marked 'F' - confirm each person is eligible. It can be switched off in Setup."},
    {"title": "Formula Auditor fix", "status": "fixed",
     "text": "The Excel auditor adds only columns E:I and leaves out the 39% column (J). This software adds ALL bands. "
             "The Audit tab shows how much the Excel total would miss for each person."},
    {"title": "Employer PF counted twice", "status": "same",
     "text": "As in your 8384 sheet, 'Total contribution' counts employer PF twice (employer + employee share). The multiplier is editable in Rules."},
    {"title": "Please verify", "status": "check",
     "text": "These rules were checked against published summaries of the Finance Act 2083 and budget 2083/84, not the Gazette itself. "
             "Confirm the rates and limits with your accountant or the Inland Revenue Department before filing."},
]


# ------------------------------------------------------------------ serialisers
def comp_out(c: PayComponent) -> dict:
    return row(c, applies=list(svc.PROFILE_OF.get(c.code, ("salary", "8384"))))


def profile_out(p: PayProfile) -> dict:
    slabs: dict = {}
    for s in p.slabs:
        slabs.setdefault(s.grp, []).append({"id": s.id, "width": s.width, "rate": s.rate, "label": s.label})
    return {"id": p.id, "code": p.code, "kind": p.kind, "name": p.name, "fiscal_year": p.fiscal_year, "note": p.note,
            "params": [{"key": x.key, "label": x.label, "unit": x.unit, "note": x.note, "value": x.value} for x in p.params],
            "slabs": slabs}


def emp_out(db: Session, e: PayEmployee, users: dict, with_calc=True) -> dict:
    amounts = {}
    comps = {c.id: c.code for c in db.query(PayComponent)}
    monthly_salary = svc.configured_monthly_salary(db, e)
    for a in db.query(PayAmount).filter(PayAmount.employee_id == e.id):
        if a.component_id in comps:
            amounts[comps[a.component_id]] = {"amount": a.amount, "source": a.source}
    out = row(e, amounts=amounts, user_name=users.get(e.user_id, ""), monthly_salary=monthly_salary)
    if with_calc:
        try:
            r = svc.compute_employee(db, e)
            t = r["totals"]
            out["calc"] = {"assessable": t["assessable"], "taxable": t["taxable"], "annual_tax": t["balance_tax"], "monthly_tax": t["monthly_tax"]}
        except KeyError:
            out["calc"] = None
    return out


def users_map(db: Session) -> dict:
    return {u.id: u.name for u in db.query(User)}


def get_emp(db: Session, eid: int) -> PayEmployee:
    e = db.get(PayEmployee, eid)
    if not e:
        raise HTTPException(404, "Employee not found")
    return e


# ------------------------------------------------------------------ overview + rules
@router.get("/meta")
def meta(db: Session = Depends(get_db), user: User = Depends(guard)):
    return {
        "fiscal_year": get_settings(db)["fiscal_year"],
        "today": today().isoformat(),
        "profiles": [profile_out(p) for p in db.query(PayProfile).order_by(PayProfile.id)],
        "components": [comp_out(c) for c in db.query(PayComponent).order_by(PayComponent.sort, PayComponent.id)],
        "settings": svc.pay_settings(db),
        "rule_notes": RULE_NOTES,
        "demo_rows": db.query(PayEmployee).filter(PayEmployee.is_demo).count(),
    }


class ParamsIn(BaseModel):
    values: dict[str, float]


@router.put("/profiles/{pid}/params")
def set_params(pid: int, body: ParamsIn, db: Session = Depends(get_db), user: User = Depends(guard)):
    p = db.get(PayProfile, pid)
    if not p:
        raise HTTPException(404)
    have = {x.key: x for x in p.params}
    for k, v in body.values.items():
        if k not in have:
            raise HTTPException(400, f"Unknown rule {k}")
        if v < 0:
            raise HTTPException(400, "Rules cannot be negative")
        if k == "deduction_fraction" and v <= 0:
            raise HTTPException(400, "The divisor must be more than zero")
        have[k].value = v
    db.commit()
    return profile_out(p)


class SlabIn(BaseModel):
    width: float | None = Field(default=None, gt=0)
    rate: float = Field(ge=0, le=100)
    label: str = ""


class SlabsIn(BaseModel):
    group: str
    slabs: list[SlabIn]


@router.put("/profiles/{pid}/slabs")
def set_slabs(pid: int, body: SlabsIn, db: Session = Depends(get_db), user: User = Depends(guard)):
    p = db.get(PayProfile, pid)
    if not p:
        raise HTTPException(404)
    if body.group not in ("single", "couple", "all"):
        raise HTTPException(400, "Bad group")
    if not body.slabs:
        raise HTTPException(400, "Add at least one band")
    for i, s in enumerate(body.slabs):
        if s.width is None and i != len(body.slabs) - 1:
            raise HTTPException(400, "Only the last band can be 'and above'")
    db.query(PaySlab).filter(PaySlab.profile_id == pid, PaySlab.grp == body.group).delete()
    for i, s in enumerate(body.slabs):
        db.add(PaySlab(profile_id=pid, grp=body.group, seq=i, width=s.width, rate=s.rate, label=s.label.strip() or f"{s.rate:g}%"))
    db.commit()
    db.refresh(p)
    return profile_out(p)


@router.put("/settings")
def set_pay_settings(body: dict, db: Session = Depends(get_db), user: User = Depends(guard)):
    for k, v in body.items():
        if k not in svc.DEFAULT_SETTINGS:
            continue
        if k == "default_profile" and not db.query(PayProfile).filter(PayProfile.code == str(v)).first():
            raise HTTPException(400, "Unknown profile")
        r = db.get(PaySetting, k)
        if r:
            r.value = str(v)
        else:
            db.add(PaySetting(key=k, value=str(v)))
    db.commit()
    return svc.pay_settings(db)


# ------------------------------------------------------------------ salary parts (allowance types, on/off)
class CompIn(BaseModel):
    name: str
    name_ne: str = ""
    period: str = "monthly"
    note: str = ""


def _slug(name: str) -> str:
    return "c_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:24]


@router.post("/components")
def comp_add(body: CompIn, db: Session = Depends(get_db), user: User = Depends(guard)):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Name is required")
    if body.period not in ("monthly", "annual"):
        raise HTTPException(400, "Period must be monthly or annual")
    if db.query(PayComponent).filter(func.lower(PayComponent.name) == name.lower()).first():
        raise HTTPException(400, f'"{name}" already exists')
    code, k = _slug(name), 1
    while db.query(PayComponent).filter(PayComponent.code == code).first():
        k += 1
        code = f"{_slug(name)}_{k}"
    c = PayComponent(code=code, name=name, name_ne=body.name_ne.strip(), grp="earning", period=body.period, builtin=False,
                     enabled=True, sort=(db.query(func.max(PayComponent.sort)).scalar() or 100) + 10, note=body.note.strip())
    db.add(c)
    db.commit()
    return comp_out(c)


class CompEdit(BaseModel):
    name: str | None = None
    name_ne: str | None = None
    enabled: bool | None = None
    note: str | None = None
    period: str | None = None


@router.put("/components/{cid}")
def comp_edit(cid: int, body: CompEdit, db: Session = Depends(get_db), user: User = Depends(guard)):
    c = db.get(PayComponent, cid)
    if not c:
        raise HTTPException(404)
    if body.enabled is not None:
        if c.code == "basic" and not body.enabled:
            raise HTTPException(400, "Basic salary is required and cannot be switched off")
        c.enabled = body.enabled
    if body.name is not None and body.name.strip():
        if db.query(PayComponent).filter(func.lower(PayComponent.name) == body.name.strip().lower(), PayComponent.id != c.id).first():
            raise HTTPException(400, "Another part already has this name")
        c.name = body.name.strip()
    if body.name_ne is not None:
        c.name_ne = body.name_ne.strip()
    if body.note is not None:
        c.note = body.note.strip()
    if body.period is not None and not c.builtin:
        if body.period not in ("monthly", "annual"):
            raise HTTPException(400, "Period must be monthly or annual")
        if body.period != c.period:  # keep the yearly value the same when the way of entering changes
            for a in db.query(PayAmount).filter(PayAmount.component_id == c.id):
                a.amount = a.amount / 12 if body.period == "monthly" else a.amount * 12
            c.period = body.period
    db.commit()
    return comp_out(c)


@router.delete("/components/{cid}")
def comp_delete(cid: int, db: Session = Depends(get_db), user: User = Depends(guard)):
    c = db.get(PayComponent, cid)
    if not c:
        raise HTTPException(404)
    if c.builtin:
        raise HTTPException(400, "Built-in parts cannot be deleted - switch them off instead")
    used = db.query(func.count(PayAmount.id)).filter(PayAmount.component_id == c.id, PayAmount.amount != 0).scalar()
    if used:
        raise HTTPException(400, f"{used} staff have an amount here. Switch it off instead, or clear those amounts first.")
    db.query(PayAmount).filter(PayAmount.component_id == c.id).delete()
    db.delete(c)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ employees
class EmpIn(BaseModel):
    code: str
    name: str
    name_ne: str = ""
    user_id: int | None = None
    designation: str = ""
    monthly_salary: float = Field(default=0, ge=0)
    required_daily_hours: float = Field(default=6, gt=0)
    profile_code: str = "8384"
    tax_status: str = "single"
    gender: str = "M"
    ssf_member: bool = False
    track_attendance: bool = True
    active: bool = True
    note: str = ""


def _emp_clean(db: Session, body: EmpIn, current: PayEmployee | None = None) -> dict:
    d = body.model_dump()
    d["code"], d["name"] = body.code.strip(), body.name.strip()
    if not d["code"] or not d["name"]:
        raise HTTPException(400, "Employee ID and name are required")
    if body.tax_status not in ("single", "couple") or body.gender not in ("M", "F"):
        raise HTTPException(400, "Bad tax status or gender")
    if not db.query(PayProfile).filter(PayProfile.code == body.profile_code).first():
        raise HTTPException(400, "Unknown calculation method")
    clash = db.query(PayEmployee).filter(func.lower(PayEmployee.code) == d["code"].lower())
    if current:
        clash = clash.filter(PayEmployee.id != current.id)
    if clash.first():
        raise HTTPException(400, f'Employee ID "{d["code"]}" already exists')
    if body.user_id and not db.get(User, body.user_id):
        raise HTTPException(400, "Unknown user")
    return d


@router.get("/employees")
def employees(db: Session = Depends(get_db), user: User = Depends(guard)):
    um = users_map(db)
    return [emp_out(db, e, um) for e in db.query(PayEmployee).order_by(PayEmployee.code)]


@router.post("/employees")
def emp_add(body: EmpIn, db: Session = Depends(get_db), user: User = Depends(guard)):
    e = PayEmployee(**_emp_clean(db, body))
    db.add(e)
    db.flush()
    if body.monthly_salary:
        basic = db.query(PayComponent).filter(PayComponent.code == "basic").first()
        if basic:
            db.add(PayAmount(employee_id=e.id, component_id=basic.id, amount=body.monthly_salary, source="manual", updated_at=now()))
    db.commit()
    return emp_out(db, e, users_map(db))


@router.put("/employees/{eid}")
def emp_edit(eid: int, body: EmpIn, db: Session = Depends(get_db), user: User = Depends(guard)):
    e = get_emp(db, eid)
    salary_changed = abs(float(e.monthly_salary or 0) - body.monthly_salary) > 0.005
    hours_changed = abs(float(e.required_daily_hours or 6) - body.required_daily_hours) > 0.005
    for k, v in _emp_clean(db, body, e).items():
        setattr(e, k, v)
    if body.monthly_salary:
        basic = db.query(PayComponent).filter(PayComponent.code == "basic").first()
        if basic:
            a = db.query(PayAmount).filter(PayAmount.employee_id == e.id, PayAmount.component_id == basic.id).first()
            if a:
                a.amount, a.source, a.updated_at = body.monthly_salary, "manual", now()
            else:
                db.add(PayAmount(employee_id=e.id, component_id=basic.id, amount=body.monthly_salary, source="manual", updated_at=now()))
    if salary_changed or hours_changed:
        db.add(PaySalaryHistory(employee_id=e.id, effective_date=now().date(), monthly_salary=body.monthly_salary,
                                required_daily_hours=body.required_daily_hours))
    db.commit()
    return emp_out(db, e, users_map(db))


@router.delete("/employees/{eid}")
def emp_delete(eid: int, db: Session = Depends(get_db), user: User = Depends(guard)):
    e = get_emp(db, eid)
    if db.query(PayRunLine).filter(PayRunLine.employee_id == e.id).first():
        e.active = False  # pay history must keep its staff
        db.commit()
        return {"ok": True, "deactivated": True}
    db.query(PayAmount).filter(PayAmount.employee_id == e.id).delete()
    db.query(PayAttendance).filter(PayAttendance.employee_id == e.id).delete()
    db.delete(e)
    db.commit()
    return {"ok": True, "deactivated": False}


class AmountsIn(BaseModel):
    amounts: dict[str, float | None]


@router.put("/employees/{eid}/amounts")
def emp_amounts(eid: int, body: AmountsIn, db: Session = Depends(get_db), user: User = Depends(guard)):
    e = get_emp(db, eid)
    comps = {c.code: c for c in db.query(PayComponent)}
    for code, val in body.amounts.items():
        c = comps.get(code)
        if not c or c.period == "calc" or c.grp == "rule":
            raise HTTPException(400, f"{code} is not a salary input")
        a = db.query(PayAmount).filter(PayAmount.employee_id == e.id, PayAmount.component_id == c.id).first()
        if val is None:
            if a:
                db.delete(a)
            continue
        if val < 0:
            raise HTTPException(400, "Amounts cannot be negative")
        if a:
            a.amount, a.source, a.updated_at = val, "manual", now()
        else:
            db.add(PayAmount(employee_id=e.id, component_id=c.id, amount=val, source="manual", updated_at=now()))
        if code == "basic":
            e.monthly_salary = float(val)
    db.commit()
    return emp_out(db, e, users_map(db))


@router.get("/employees/{eid}/calc")
def emp_calc(eid: int, db: Session = Depends(get_db), user: User = Depends(guard)):
    e = get_emp(db, eid)
    cfg = svc.load_cfg(db, e.profile_code)
    res = svc.compute_employee(db, e, cfg)
    return {"calc": res, "audit": svc.audit_employee(res, cfg),
            "config": {"params": cfg["params"], "slabs": cfg["slabs"]}}


# ------------------------------------------------------------------ CSV reading
def _read_csv(text: str) -> list[dict]:
    text = text.lstrip("\ufeff")
    if not text.strip():
        raise HTTPException(400, "The file is empty")
    try:
        dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rdr = csv.reader(io.StringIO(text), dialect)
    rows = [r for r in rdr if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise HTTPException(400, "The file needs a header line and at least one row")
    head = [re.sub(r"[\s\-\.]+", "_", h.strip().lower()) for h in rows[0]]
    out = []
    for i, r in enumerate(rows[1:], start=2):
        d = {head[k]: (r[k].strip() if k < len(r) else "") for k in range(len(head))}
        d["_line"] = i
        out.append(d)
    return out


def _pick(d: dict, *names: str) -> str:
    for n in names:
        if d.get(n):
            return d[n]
    return ""


def _parse_date(s: str) -> date:
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%d-%m-%Y", "%Y.%m.%d"):
        try:
            d = datetime.strptime(s, fmt).date()
            break
        except ValueError:
            continue
    else:
        raise ValueError(f'Cannot read the date "{s}" (use YYYY-MM-DD)')
    if d.year >= 2070:
        raise ValueError(f'"{s}" looks like a Nepali (BS) date. Use English (AD) dates, e.g. 2026-12-20')
    return d


def _parse_time(s: str, day: date) -> datetime | None:
    s = s.strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M:%S %p", "%I:%M%p"):
        try:
            t = datetime.strptime(s.upper(), fmt).time()
            return datetime.combine(day, t)
        except ValueError:
            pass
    raise ValueError(f'Cannot read the time "{s}" (use HH:MM, e.g. 09:05 or 5:30 PM)')


class ImportIn(BaseModel):
    csv_text: str
    filename: str = ""
    commit: bool = False


@router.post("/attendance/import")
def attendance_import(body: ImportIn, db: Session = Depends(get_db), user: User = Depends(guard)):
    """Check-in / check-out records from a CSV. commit=false only checks the file and shows what would happen."""
    rows = _read_csv(body.csv_text)
    emps = db.query(PayEmployee).all()
    by_code = {e.code.lower(): e for e in emps}
    by_name = {e.name.lower(): e for e in emps}
    result, good = [], []
    seen = {}
    for d in rows:
        item = {"line": d["_line"], "employee": "", "date": "", "check_in": "", "check_out": "", "hours": 0, "ok": False, "message": ""}
        try:
            key = _pick(d, "employee_id", "emp_id", "employee_code", "code", "id", "employee", "employee_name", "name")
            if not key:
                raise ValueError("No employee ID or name")
            e = by_code.get(key.lower()) or by_name.get(key.lower())
            if not e:
                raise ValueError(f'Employee "{key}" not found')
            item["employee"] = f"{e.code} · {e.name}"
            day = _parse_date(_pick(d, "date", "work_date", "day", "attendance_date"))
            item["date"] = day.isoformat()
            cin = _parse_time(_pick(d, "check_in", "checkin", "in", "time_in", "clock_in", "in_time"), day)
            cout = _parse_time(_pick(d, "check_out", "checkout", "out", "time_out", "clock_out", "out_time"), day)
            if not cin and not cout:
                raise ValueError("Neither check-in nor check-out time")
            existing = db.query(PayAttendance).filter(PayAttendance.employee_id == e.id,
                                                       PayAttendance.work_date == day).first()
            if existing and existing.source == "csv":
                raise ValueError("Duplicate attendance import: this employee and date already exists")
            hours = 0.0
            if cin and cout:
                if cout <= cin:
                    cout += timedelta(days=1)  # night shift
                hours = round((cout - cin).total_seconds() / 3600, 2)
                if hours > 20:
                    raise ValueError(f"{hours} hours between check-in and check-out - please check the times")
            item.update(check_in=cin.strftime("%H:%M") if cin else "", check_out=cout.strftime("%H:%M") if cout else "", hours=hours, ok=True)
            if not (cin and cout):
                item["message"] = "Missing check-in or check-out: will not count as a worked day"
            key = (e.id, day)
            if key in seen:
                old = seen[key]
                intervals = []
                if old[2] and old[3]:
                    intervals.append((old[2], old[3]))
                if cin and cout:
                    intervals.append((cin, cout))
                intervals.sort(key=lambda x: x[0])
                merged = []
                for start, end in intervals:
                    if merged and start <= merged[-1][1]:
                        merged[-1] = (merged[-1][0], max(merged[-1][1], end))
                    else:
                        merged.append((start, end))
                first_in = min((x[0] for x in merged), default=cin)
                last_out = max((x[1] for x in merged), default=cout)
                combined = round(sum((b - a).total_seconds() / 3600 for a, b in merged), 2)
                old = (e, day, first_in, last_out, combined)
                seen[key] = old
                for i, g in enumerate(good):
                    if g[0].id == e.id and g[1] == day:
                        good[i] = old
                        break
                item.update(check_in=first_in.strftime("%H:%M"), check_out=last_out.strftime("%H:%M"), hours=combined,
                            message="Combined with another session for this employee and date")
            else:
                seen[key] = (e, day, cin, cout, hours)
                good.append((e, day, cin, cout, hours))
        except ValueError as ex:
            item["message"] = str(ex)
        result.append(item)
    summary = {"rows": len(result), "ok": len(good), "bad": len(result) - len(good), "committed": False, "batch_id": None}
    if body.commit and good:
        batch = PayBatch(kind="attendance", filename=body.filename[:120], rows_ok=len(good), rows_bad=len(result) - len(good),
                         created_by=user.id, created_at=now())
        db.add(batch)
        db.flush()
        for e, day, cin, cout, hours in good:
            a = db.query(PayAttendance).filter(PayAttendance.employee_id == e.id, PayAttendance.work_date == day).first()
            if a:
                a.check_in, a.check_out, a.hours, a.source, a.batch_id = cin, cout, hours, "csv", batch.id
            else:
                db.add(PayAttendance(employee_id=e.id, work_date=day, check_in=cin, check_out=cout, hours=hours, source="csv", batch_id=batch.id))
        db.commit()
        summary.update(committed=True, batch_id=batch.id)
    return {"summary": summary, "rows": result[:500]}


@router.get("/attendance/batches")
def attendance_batches(db: Session = Depends(get_db), user: User = Depends(guard)):
    names = users_map(db)
    out = []
    for b in db.query(PayBatch).filter(PayBatch.kind == "attendance").order_by(PayBatch.id.desc()).limit(30):
        recs = db.query(PayAttendance).filter(PayAttendance.batch_id == b.id)
        out.append(row(b, by=names.get(b.created_by, ""), records=recs.count(),
                       first=(db.query(func.min(PayAttendance.work_date)).filter(PayAttendance.batch_id == b.id).scalar() or None),
                       last=(db.query(func.max(PayAttendance.work_date)).filter(PayAttendance.batch_id == b.id).scalar() or None)))
    return out


@router.delete("/attendance/batches/{bid}")
def attendance_batch_undo(bid: int, db: Session = Depends(get_db), user: User = Depends(guard)):
    b = db.get(PayBatch, bid)
    if not b:
        raise HTTPException(404)
    n = db.query(PayAttendance).filter(PayAttendance.batch_id == bid).delete()
    db.delete(b)
    db.commit()
    return {"ok": True, "removed": n}


@router.get("/attendance")
def attendance_list(employee_id: int | None = None, start: str | None = None, end: str | None = None,
                    db: Session = Depends(get_db), user: User = Depends(guard)):
    q = db.query(PayAttendance, PayEmployee).join(PayEmployee, PayEmployee.id == PayAttendance.employee_id)
    if employee_id:
        q = q.filter(PayAttendance.employee_id == employee_id)
    if start:
        q = q.filter(PayAttendance.work_date >= date.fromisoformat(start))
    if end:
        q = q.filter(PayAttendance.work_date <= date.fromisoformat(end))
    S = svc.pay_settings(db)
    out = []
    for a, e in q.order_by(PayAttendance.work_date.desc(), PayEmployee.code).limit(600):
        credit, kind = svc.day_credit(a.hours, bool(a.check_in and a.check_out), S)
        out.append(row(a, employee=e.name, code=e.code, credit=credit, kind=kind,
                       check_in=a.check_in.strftime("%H:%M") if a.check_in else "", check_out=a.check_out.strftime("%H:%M") if a.check_out else ""))
    return out


@router.get("/attendance/export")
def attendance_export(employee_id: int | None = None, start: str | None = None, end: str | None = None,
                      db: Session = Depends(get_db), user: User = Depends(guard)):
    q = db.query(PayAttendance, PayEmployee).join(PayEmployee, PayEmployee.id == PayAttendance.employee_id)
    if employee_id:
        q = q.filter(PayAttendance.employee_id == employee_id)
    if start:
        q = q.filter(PayAttendance.work_date >= date.fromisoformat(start))
    if end:
        q = q.filter(PayAttendance.work_date <= date.fromisoformat(end))
    S = svc.pay_settings(db)
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["Employee ID", "Employee Name", "Designation", "Date", "Check-in", "Check-out", "Working Hours", "Attendance Status"])
    for a, e in q.order_by(PayAttendance.work_date.desc(), PayEmployee.code):
        _, kind = svc.day_credit(a.hours, bool(a.check_in and a.check_out), S)
        status = {"full": "Full Day", "half": "Half Day", "short": "Short Attendance", "incomplete": "Incomplete",
                  "absent": "Absent"}.get(kind, "Absent")
        writer.writerow([e.code, e.name, e.designation, a.work_date.isoformat(),
                         a.check_in.strftime("%H:%M") if a.check_in else "",
                         a.check_out.strftime("%H:%M") if a.check_out else "",
                         round(a.hours, 2), status])
    stream.seek(0)
    return StreamingResponse(io.BytesIO(stream.getvalue().encode("utf-8-sig")),
                             media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="attendance.csv"'})


class AttIn(BaseModel):
    employee_id: int
    work_date: str
    check_in: str = ""
    check_out: str = ""


@router.post("/attendance")
def attendance_manual(body: AttIn, db: Session = Depends(get_db), user: User = Depends(guard)):
    e = get_emp(db, body.employee_id)
    try:
        day = _parse_date(body.work_date)
        cin, cout = _parse_time(body.check_in, day), _parse_time(body.check_out, day)
    except ValueError as ex:
        raise HTTPException(400, str(ex))
    if not cin and not cout:
        raise HTTPException(400, "Give a check-in or check-out time")
    if cin and cout and cout <= cin:
        cout += timedelta(days=1)
    hours = round((cout - cin).total_seconds() / 3600, 2) if cin and cout else 0.0
    a = db.query(PayAttendance).filter(PayAttendance.employee_id == e.id, PayAttendance.work_date == day).first()
    if a:
        a.check_in, a.check_out, a.hours, a.source, a.batch_id = cin, cout, hours, "manual", None
    else:
        db.add(PayAttendance(employee_id=e.id, work_date=day, check_in=cin, check_out=cout, hours=hours, source="manual"))
    db.commit()
    return {"ok": True, "hours": hours}


@router.delete("/attendance/{aid}")
def attendance_delete(aid: int, db: Session = Depends(get_db), user: User = Depends(guard)):
    a = db.get(PayAttendance, aid)
    if not a:
        raise HTTPException(404)
    db.delete(a)
    db.commit()
    return {"ok": True}


@router.get("/attendance/summary")
def attendance_summary(start: str, end: str, db: Session = Depends(get_db), user: User = Depends(guard)):
    d1, d2 = date.fromisoformat(start), date.fromisoformat(end)
    if d2 < d1:
        raise HTTPException(400, "End date is before start date")
    S = svc.pay_settings(db)
    return [{"employee_id": e.id, "code": e.code, "name": e.name, **svc.attendance_summary(db, e, d1, d2, S)}
            for e in db.query(PayEmployee).filter(PayEmployee.active).order_by(PayEmployee.code)]


# ------------------------------------------------------------------ salary CSV import
@router.post("/employees/import")
def employees_import(body: ImportIn, db: Session = Depends(get_db), user: User = Depends(guard)):
    """Staff and salary figures from a CSV. Columns: code, name, method, tax_status, gender, ssf + one column per salary part."""
    rows = _read_csv(body.csv_text)
    comps = db.query(PayComponent).filter(PayComponent.period != "calc", PayComponent.grp != "rule").all()
    cols = {}
    for c in comps:
        cols[c.code] = c
        cols[re.sub(r"[\s\-\.]+", "_", c.name.lower())] = c
    result, plan = [], []
    for d in rows:
        item = {"line": d["_line"], "code": d.get("code", ""), "name": d.get("name", ""), "ok": False, "message": "", "amounts": 0}
        try:
            code = _pick(d, "code", "employee_id", "emp_id", "id")
            name = d.get("name", "")
            e = db.query(PayEmployee).filter(func.lower(PayEmployee.code) == code.lower()).first() if code else None
            if not code or (not e and not name):
                raise ValueError("Employee ID and name are required for a new person")
            item.update(code=code, name=name or (e.name if e else ""))
            profile = d.get("method") or d.get("profile") or (e.profile_code if e else svc.pay_settings(db)["default_profile"])
            if not db.query(PayProfile).filter(PayProfile.code == profile).first():
                raise ValueError(f'Unknown method "{profile}" (use 8384 or salary)')
            status = (d.get("tax_status") or (e.tax_status if e else "single")).lower()
            if status not in ("single", "couple"):
                raise ValueError("tax_status must be single or couple")
            gender = (d.get("gender") or (e.gender if e else "M")).upper()[:1]
            if gender not in ("M", "F"):
                raise ValueError("gender must be M or F")
            ssf = (d.get("ssf") or d.get("ssf_member") or "").lower() in ("1", "yes", "y", "true") if ("ssf" in d or "ssf_member" in d) else (e.ssf_member if e else False)
            amts = {}
            for k, v in d.items():
                c = cols.get(k)
                if c and v != "":
                    try:
                        val = float(v.replace(",", ""))
                    except ValueError:
                        raise ValueError(f'"{v}" in column {k} is not a number')
                    if val < 0:
                        raise ValueError(f"{k} cannot be negative")
                    amts[c.id] = val
            item.update(ok=True, amounts=len(amts), message="new employee" if not e else "update")
            plan.append((e, code, name, profile, status, gender, ssf, amts))
        except ValueError as ex:
            item["message"] = str(ex)
        result.append(item)
    summary = {"rows": len(result), "ok": len(plan), "bad": len(result) - len(plan), "committed": False}
    if body.commit and plan:
        db.add(PayBatch(kind="employees", filename=body.filename[:120], rows_ok=len(plan), rows_bad=len(result) - len(plan),
                        created_by=user.id, created_at=now()))
        for e, code, name, profile, status, gender, ssf, amts in plan:
            if not e:
                e = PayEmployee(code=code, name=name)
                db.add(e)
            e.profile_code, e.tax_status, e.gender, e.ssf_member = profile, status, gender, ssf
            if name:
                e.name = name
            db.flush()
            for cid, val in amts.items():
                a = db.query(PayAmount).filter(PayAmount.employee_id == e.id, PayAmount.component_id == cid).first()
                if a:
                    a.amount, a.source, a.updated_at = val, "import", now()
                else:
                    db.add(PayAmount(employee_id=e.id, component_id=cid, amount=val, source="import", updated_at=now()))
        db.commit()
        summary["committed"] = True
    return {"summary": summary, "rows": result[:500]}


@router.post("/demo/clear")
def demo_clear(db: Session = Depends(get_db), user: User = Depends(guard)):
    ids = [e.id for e in db.query(PayEmployee).filter(PayEmployee.is_demo)]
    if ids:
        db.query(PayAmount).filter(PayAmount.employee_id.in_(ids)).delete(synchronize_session=False)
        db.query(PayAttendance).filter(PayAttendance.employee_id.in_(ids)).delete(synchronize_session=False)
        used = {i for (i,) in db.query(PayRunLine.employee_id).filter(PayRunLine.employee_id.in_(ids))}
        db.query(PayEmployee).filter(PayEmployee.id.in_([i for i in ids if i not in used])).delete(synchronize_session=False)
        db.query(PayEmployee).filter(PayEmployee.id.in_(list(used))).update({"active": False, "is_demo": False}, synchronize_session=False)
    db.query(PayBatch).filter(PayBatch.filename == "demo-attendance.csv").delete()
    db.commit()
    return {"ok": True, "removed": len(ids)}


# ------------------------------------------------------------------ monthly runs
class RunIn(BaseModel):
    label: str
    period_start: str
    period_end: str


def run_out(r: PayRun, lines=False) -> dict:
    out = row(r, totals=json.loads(r.totals_json or "{}"))
    out.pop("config_json", None)
    out.pop("totals_json", None)
    if lines:
        out["lines"] = []
        for ln in r.lines:
            d = json.loads(ln.detail_json)
            out["lines"].append(row(ln, detail=d, detail_json=None))
    return out


@router.post("/runs")
def run_create(body: RunIn, db: Session = Depends(get_db), user: User = Depends(guard)):
    try:
        d1, d2 = date.fromisoformat(body.period_start), date.fromisoformat(body.period_end)
    except ValueError:
        raise HTTPException(400, "Bad dates")
    if d2 < d1 or (d2 - d1).days > 40:
        raise HTTPException(400, "A pay period is one month: end date must be after the start date, within about 31 days")
    same = db.query(PayRun).filter(PayRun.period_start == d1, PayRun.period_end == d2)
    if same.filter(PayRun.status == "final").first():
        raise HTTPException(400, "This month is already finalised")
    for old in same.filter(PayRun.status == "draft"):
        db.delete(old)  # re-calculating replaces the draft
    db.flush()
    run = svc.run_month(db, body.label.strip() or f"{d1} to {d2}", d1, d2, user.id, get_settings(db)["fiscal_year"])
    return run_out(run, lines=True)


@router.get("/runs")
def runs(db: Session = Depends(get_db), user: User = Depends(guard)):
    return [run_out(r) for r in db.query(PayRun).order_by(PayRun.period_start.desc(), PayRun.id.desc()).limit(60)]


def get_run(db: Session, rid: int) -> PayRun:
    r = db.get(PayRun, rid)
    if not r:
        raise HTTPException(404, "Payroll not found")
    return r


@router.get("/runs/{rid}")
def run_get(rid: int, db: Session = Depends(get_db), user: User = Depends(guard)):
    return run_out(get_run(db, rid), lines=True)


@router.get("/runs/{rid}/export")
def run_export(rid: int, employee_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(guard)):
    run = get_run(db, rid)
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["Employee ID", "Employee Name", "Designation", "Monthly Salary", "Hourly Rate", "Working Days",
                     "Full Days", "Half Days", "Short Attendance", "Absent Days", "Weekly Off Days",
                     "Actual Working Hours", "Paid Weekly Off Hours", "Total Paid Hours", "Final Salary"])
    for ln in run.lines:
        if employee_id and ln.employee_id != employee_id:
            continue
        emp = db.get(PayEmployee, ln.employee_id)
        detail = json.loads(ln.detail_json)
        pay = detail.get("attendance_pay", {})
        writer.writerow([emp.code if emp else ln.employee_id, ln.employee_name, emp.designation if emp else "",
                         pay.get("monthly_salary", 0), pay.get("hourly_rate", 0),
                         pay.get("working_days", 0), pay.get("full_days", 0), pay.get("half_days", 0),
                         pay.get("short_days", 0), pay.get("absent_days", 0), pay.get("weekly_off_days", 0),
                         pay.get("actual_working_hours", 0), pay.get("paid_weekly_off_hours", 0),
                         pay.get("total_paid_hours", 0), pay.get("final_salary", ln.gross)])
    stream.seek(0)
    return StreamingResponse(io.BytesIO(stream.getvalue().encode("utf-8-sig")),
                             media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="payroll-{rid}.csv"'})


@router.post("/runs/{rid}/finalize")
def run_finalize(rid: int, db: Session = Depends(get_db), user: User = Depends(guard)):
    r = get_run(db, rid)
    r.status = "final"
    db.commit()
    return run_out(r)


@router.delete("/runs/{rid}")
def run_delete(rid: int, db: Session = Depends(get_db), user: User = Depends(guard)):
    r = get_run(db, rid)
    if r.status == "final":
        raise HTTPException(400, "A finalised payroll cannot be deleted")
    db.delete(r)
    db.commit()
    return {"ok": True}


@router.post("/runs/{rid}/verify")
def run_verify(rid: int, db: Session = Depends(get_db), user: User = Depends(guard)):
    return svc.verify_run(db, get_run(db, rid))


# ------------------------------------------------------------------ reports + dashboard
@router.get("/reports/annual")
def report_annual(db: Session = Depends(get_db), user: User = Depends(guard)):
    fy = get_settings(db)["fiscal_year"]
    deducted = dict(db.query(PayRunLine.employee_id, func.sum(PayRunLine.tax))
                    .join(PayRun, PayRun.id == PayRunLine.run_id).filter(PayRun.fiscal_year == fy, PayRun.status == "final")
                    .group_by(PayRunLine.employee_id).all())
    out, tot = [], {"assessable": 0.0, "eligible": 0.0, "taxable": 0.0, "annual_tax": 0.0, "credit": 0.0, "balance_tax": 0.0, "deducted": 0.0}
    for e in db.query(PayEmployee).filter(PayEmployee.active).order_by(PayEmployee.code):
        r = svc.compute_employee(db, e)
        t = r["totals"]
        ded = svc.r2(deducted.get(e.id, 0) or 0)
        line = {"id": e.id, "code": e.code, "name": e.name, "profile": e.profile_code,
                **{k: svc.r2(t[k]) for k in ("assessable", "eligible", "taxable", "annual_tax", "credit", "balance_tax")},
                "monthly_tax": svc.r2(t["monthly_tax"]), "deducted": ded, "remaining": svc.r2(t["balance_tax"] - ded), "sst_waived": t["sst_waived"]}
        out.append(line)
        for k in tot:
            tot[k] += line[k]
    return {"fiscal_year": fy, "rows": out, "totals": {k: svc.r2(v) for k, v in tot.items()}}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(guard)):
    fy = get_settings(db)["fiscal_year"]
    ann = report_annual(db, user)
    last = db.query(PayRun).order_by(PayRun.period_end.desc(), PayRun.id.desc()).first()
    emps = db.query(PayEmployee).filter(PayEmployee.active).all()
    no_pay = [e.name for e in emps if not db.query(PayAmount).filter(PayAmount.employee_id == e.id).first()]
    att_last = db.query(func.max(PayAttendance.work_date)).scalar()
    return {"fiscal_year": fy, "employees": len(emps), "annual": ann["totals"], "last_run": run_out(last) if last else None,
            "no_salary": no_pay, "attendance_until": att_last.isoformat() if att_last else None,
            "attendance_records": db.query(PayAttendance).count()}
