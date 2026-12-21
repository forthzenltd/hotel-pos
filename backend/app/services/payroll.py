"""Payroll: loads rules / employees from the database and feeds the pure engine in payroll_engine.py."""
from __future__ import annotations

import calendar
import json
from datetime import date, timedelta

from sqlalchemy.orm import Session

from ..core import money, now
from ..models import (PayAmount, PayAttendance, PayComponent, PayEmployee, PayParam, PayProfile, PayRun, PayRunLine,
                      PaySetting, PaySlab)
from . import payroll_engine as eng

# ------------------------------------------------------------------ built-in rules and parts
# code, name, name_ne, group, period, sort, note, profiles that use it
BUILTIN_COMPONENTS = [
    ("basic", "Basic salary", "आधारभूत तलब", "earning", "monthly", 10, "Required - every salary starts here.", ("salary", "8384")),
    ("grade", "Grade", "ग्रेड", "earning", "monthly", 20, "", ("salary", "8384")),
    ("allowance", "Allowance", "भत्ता", "earning", "monthly", 30, "General monthly allowance.", ("salary", "8384")),
    ("dashain", "Dashain allowance", "दशैं भत्ता", "earning", "annual", 40, "Yearly amount.", ("salary", "8384")),
    ("force_leave", "Force leave", "फोर्स लिभ", "earning", "annual", 50, "Yearly amount.", ("salary", "8384")),
    ("bonus", "Staff bonus", "कर्मचारी बोनस", "earning", "annual", 60, "Yearly amount.", ("salary", "8384")),
    ("leave_encashment", "Leave encashment", "बिदा नगदीकरण", "earning", "annual", 70, "Yearly amount.", ("salary", "8384")),
    ("employer_pf", "Employer PF / SSF contribution", "रोजगारदाताको पीएफ / सामाजिक सुरक्षा", "contribution", "calc", 80,
     "Calculated from Basic + Grade. If you use SSF instead of PF, set the rates in Rules.", ("salary", "8384")),
    ("gratuity", "Gratuity", "उपदान", "contribution", "calc", 90, "Calculated from Basic + Grade.", ("salary", "8384")),
    ("medical", "Medical insurance (employer)", "चिकित्सा बिमा (रोजगारदाता)", "contribution", "calc", 100, "Calculated from Basic + Grade. 8384 method only.", ("8384",)),
    ("other_arf", "Other ARF contribution", "अन्य ARF योगदान", "contribution", "annual", 110, "Entered yearly amount. 8384 method only.", ("8384",)),
    ("total_contribution", "Total contribution (entered)", "जम्मा योगदान (प्रविष्ट)", "contribution", "annual", 120,
     "Entered / imported yearly amount (Salary method takes it from your audit workbook).", ("salary",)),
    ("life_insurance", "Life insurance premium", "जीवन बिमा प्रिमियम", "deduction", "annual", 130, "Entered yearly amount. 8384 method only.", ("8384",)),
    ("female_credit", "Female tax credit", "महिला कर छुट", "rule", "calc", 140, "10% of the tax for female staff (8384 method).", ("8384",)),
    ("ssf", "SSF membership (1% tax waiver)", "सामाजिक सुरक्षा कोष सदस्य", "rule", "calc", 150,
     "Staff who contribute to the Social Security Fund do not pay the 1% Social Security Tax.", ("salary", "8384")),
]
PROFILE_OF = {c[0]: c[7] for c in BUILTIN_COMPONENTS}

DEFAULT_SETTINGS = {
    "use_attendance": "1",     # pay follows check-in / check-out records
    "weekly_off": "5",         # 0=Mon ... 5=Sat, 6=Sun. Comma separated.
    "paid_weekly_off": "1",
    "required_daily_hours": "6",
    "full_day_hours": "6",     # worked at least this many hours = full day
    "half_day_hours": "3",     # worked at least this many hours = half day
    "default_profile": "8384",
}

# key, label, unit, note
PARAM_DEFS = {
    "8384": [
        ("employer_pf_rate", "Employer PF rate", "%", "Of Basic + Grade", 10),
        ("gratuity_rate", "Gratuity rate", "%", "Of Basic + Grade", 8.33),
        ("medical_rate", "Medical insurance rate", "%", "Of Basic + Grade", 1.67),
        ("pf_multiplier", "Employer PF multiplier in 'Total contribution'", "x", "Your Excel counts employer PF twice (employee + employer share)", 2),
        ("deduction_fraction", "Eligible deduction: assessible income ÷", "x", "Eligible deduction = lowest of (assessible ÷ this), contribution, cap", 3),
        ("deduction_cap", "Eligible deduction: yearly cap", "Rs", "Retirement-fund contribution limit", 500000),
        ("life_insurance_cap", "Life insurance: yearly limit (0 = no limit)", "Rs", "Your Excel has no limit; the Finance Act limit is Rs 40,000 (verify)", 40000),
        ("female_credit_rate", "Female tax credit rate", "%", "Of the total annual tax", 10),
        ("sst_waived_for_ssf", "1% SST is waived for SSF members (1 = yes, 0 = no)", "", "Only for staff ticked as SSF members", 1),
        ("employee_pf_rate", "Employee's own PF deduction from pay", "%", "Of Basic + Grade, taken from monthly pay", 10),
    ],
    "salary": [
        ("employer_pf_rate", "Employer PF rate", "%", "Of Basic + Grade", 10),
        ("gratuity_rate", "Gratuity rate", "%", "Of Basic + Grade", 8.33),
        ("deduction_fraction", "Eligible deduction: assessible income ÷", "x", "Eligible deduction = lowest of (assessible ÷ this), contribution, cap", 3),
        ("deduction_cap", "Eligible deduction: yearly cap", "Rs", "Retirement-fund contribution limit", 500000),
        ("sst_waived_for_ssf", "1% SST is waived for SSF members (1 = yes, 0 = no)", "", "Only for staff ticked as SSF members", 1),
        ("employee_pf_rate", "Employee's own PF deduction from pay", "%", "Of Basic + Grade, taken from monthly pay", 10),
    ],
}
SLAB_DEFS = {
    "8384": {"all": [(1000000, 1, "1% SST"), (500000, 10, "10%"), (1000000, 20, "20%"), (1500000, 27, "27%"), (None, 29, "29%")]},
    "salary": {
        "single": [(500000, 1, "1% SST"), (200000, 10, "10%"), (300000, 20, "20%"), (1000000, 30, "30%"), (3000000, 36, "36%"), (None, 39, "39%")],
        "couple": [(600000, 1, "1% SST"), (200000, 10, "10%"), (300000, 20, "20%"), (900000, 30, "30%"), (3000000, 36, "36%"), (None, 39, "39%")],
    },
}


def r2(x: float) -> float:
    return money(x)


def configured_monthly_salary(db: Session, emp: PayEmployee) -> float:
    """Use the explicit configured salary, or derive it from existing monthly salary components."""
    configured = float(emp.monthly_salary or 0)
    if configured > 0:
        return configured
    components = {c.code: c for c in db.query(PayComponent).filter(PayComponent.period == "monthly",
                                                                   PayComponent.grp == "earning")}
    total = 0.0
    for code in ("basic", "grade", "allowance"):
        component = components.get(code)
        if not component:
            continue
        amount = db.query(PayAmount).filter(PayAmount.employee_id == emp.id,
                                            PayAmount.component_id == component.id).first()
        if amount:
            total += float(amount.amount or 0)
    return total


# ------------------------------------------------------------------ settings and rules
def pay_settings(db: Session) -> dict:
    s = dict(DEFAULT_SETTINGS)
    for r in db.query(PaySetting):
        if r.key in DEFAULT_SETTINGS:
            s[r.key] = r.value
    return s


def load_cfg(db: Session, code: str) -> dict:
    p = db.query(PayProfile).filter(PayProfile.code == code).first()
    if not p:
        raise KeyError(code)
    comps = db.query(PayComponent).order_by(PayComponent.sort, PayComponent.id).all()
    slabs: dict[str, list] = {}
    for s in p.slabs:
        slabs.setdefault(s.grp, []).append({"width": s.width, "rate": s.rate, "label": s.label})
    return {
        "profile": {"code": p.code, "kind": p.kind, "name": p.name, "fiscal_year": p.fiscal_year},
        "params": {x.key: x.value for x in p.params},
        "slabs": {"single": slabs.get("single", []), "couple": slabs.get("couple", []), "all": slabs.get("all", [])},
        "enabled": {c.code for c in comps if c.enabled},
        "custom": [{"code": c.code, "name": c.name, "period": c.period} for c in comps if not c.builtin and c.enabled and c.grp == "earning"],
        "names": {c.code: c.name for c in comps},
    }


def cfg_dump(cfg: dict) -> dict:
    return {**cfg, "enabled": sorted(cfg["enabled"])}


def cfg_load(d: dict) -> dict:
    return {**d, "enabled": set(d["enabled"])}


# ------------------------------------------------------------------ one employee
def employee_inputs(db: Session, emp: PayEmployee, cfg: dict) -> tuple[dict, dict, dict]:
    """Annual figures for the engine, where each came from, and the raw typed values (as typed, monthly or annual)."""
    comps = {c.id: c for c in db.query(PayComponent)}
    inp: dict = {"custom": {}, "tax_status": emp.tax_status, "gender": emp.gender,
                 "ssf_member": bool(emp.ssf_member) and "ssf" in cfg["enabled"]}
    sources: dict = {}
    raw: dict = {}
    for a in db.query(PayAmount).filter(PayAmount.employee_id == emp.id):
        c = comps.get(a.component_id)
        if not c:
            continue
        annual = a.amount * 12 if c.period == "monthly" else a.amount
        raw[c.code] = a.amount
        sources[c.code] = a.source
        if c.builtin:
            inp[c.code] = annual
        else:
            inp["custom"][c.code] = annual
    return inp, sources, raw


def compute_employee(db: Session, emp: PayEmployee, cfg: dict | None = None) -> dict:
    cfg = cfg or load_cfg(db, emp.profile_code)
    inp, sources, raw = employee_inputs(db, emp, cfg)
    out = eng.calculate(cfg, inp, sources)
    out["inputs_annual"] = inp
    out["inputs_raw"] = raw
    out["employee"] = {"id": emp.id, "code": emp.code, "name": emp.name, "profile": emp.profile_code,
                       "tax_status": emp.tax_status, "gender": emp.gender, "ssf_member": emp.ssf_member}
    return out


def audit_employee(res: dict, cfg: dict) -> dict:
    """Formula Auditor: recompute the tax of this employee independently and compare."""
    t = res["totals"]
    grp = res["status_group"]
    a = eng.audit_salary_tax(t["taxable"], grp, cfg["slabs"][grp])
    expected = a["total"]
    # the engine's annual tax already excludes the SST when the employee is an SSF member
    waived = res["totals"].get("sst_waived")
    if waived:
        expected -= a["columns"][0]["tax"]
    expected_balance = expected - (t["credit"] if res["kind"] == "8384" else 0)
    diff = (t["annual_tax"]) - expected
    return {**a, "engine_annual_tax": t["annual_tax"], "audit_annual_tax": expected,
            "difference": diff, "matches": abs(diff) < 0.005, "sst_waived": bool(waived),
            "note": "Both methods give the same tax." if abs(diff) < 0.005 else "The two methods differ - check the slabs."}


# ------------------------------------------------------------------ attendance
def day_credit(hours: float, has_both: bool, S: dict) -> tuple[float, str]:
    if not has_both:
        return 0.0, "incomplete"
    if hours >= float(S["full_day_hours"]):
        return 1.0, "full"
    if hours >= float(S["half_day_hours"]):
        return 0.5, "half"
    return 0.0, "short"


def attendance_summary(db: Session, emp: PayEmployee, start: date, end: date, S: dict) -> dict:
    days = (end - start).days + 1
    off = {int(x) for x in str(S["weekly_off"]).split(",") if x.strip() != ""}
    offs = sum(1 for i in range(days) if (start + timedelta(days=i)).weekday() in off)
    working = days - offs
    rows = db.query(PayAttendance).filter(PayAttendance.employee_id == emp.id, PayAttendance.work_date >= start,
                                          PayAttendance.work_date <= end).all()
    present = half = short = incomplete = 0
    hours = 0.0
    flagged = []
    for r in rows:
        c, kind = day_credit(r.hours, bool(r.check_in and r.check_out), S)
        present += c
        hours += r.hours
        if kind == "half":
            half += 1
        elif kind in ("short", "incomplete"):
            short += kind == "short"
            incomplete += kind == "incomplete"
            flagged.append({"date": r.work_date.isoformat(), "problem": kind})
    used = emp.track_attendance and S["use_attendance"] == "1"
    absent = 0.0
    warn = []
    if incomplete:
        warn.append(f"{incomplete} day(s) have a check-in but no check-out (not counted).")
    paid = days - absent
    return {"used": used, "days": days, "weekly_offs": offs, "working_days": working, "records": len(rows),
            "present": present, "half_days": half, "short_days": short, "incomplete": incomplete,
            "hours": round(hours, 2), "absent": absent, "paid_days": paid, "factor": paid / days if days else 1.0,
            "flagged": flagged[:10], "warnings": warn}


# ------------------------------------------------------------------ a month
def monthly_amounts(db: Session, emp: PayEmployee, cfg: dict, inp: dict) -> dict:
    """Recurring monthly pay (cash) of an employee, only from switched-on parts."""
    comps = {c.code: c for c in db.query(PayComponent)}
    on = cfg["enabled"]
    parts = {}
    for code in ("basic", "grade", "allowance"):
        c = comps.get(code)
        if code in on and c and c.period == "monthly":
            parts[code] = (inp.get(code) or 0) / 12
    for c in cfg["custom"]:
        if c["period"] == "monthly":
            parts[c["code"]] = (inp["custom"].get(c["code"]) or 0) / 12
    gross = sum(parts.values())
    annual_items = sum((inp.get(k) or 0) for k in ("dashain", "force_leave", "bonus", "leave_encashment") if k in on)
    annual_items += sum((inp["custom"].get(c["code"]) or 0) for c in cfg["custom"] if c["period"] != "monthly")
    return {"parts": parts, "gross": gross, "annual_items": annual_items}


def attendance_month_salary(db: Session, emp: PayEmployee, start: date, end: date, S: dict) -> dict:
    """Proportional salary from actual attendance hours, as required by the attendance payroll rules."""
    monthly_salary = configured_monthly_salary(db, emp)

    required = float(emp.required_daily_hours or float(S.get("required_daily_hours", 6)))
    required = required if required > 0 else 6.0
    calendar_days = (end - start).days + 1
    hourly_rate = monthly_salary / (calendar_days * required) if calendar_days and required else 0.0

    off_weekdays = {int(x) for x in str(S["weekly_off"]).split(",") if x.strip() != ""}
    weekly_off_days = sum(1 for i in range(calendar_days) if (start + timedelta(days=i)).weekday() in off_weekdays)

    actual_hours = 0.0
    full_days = half_days = short_days = incomplete = 0
    rows = db.query(PayAttendance).filter(PayAttendance.employee_id == emp.id,
                                           PayAttendance.work_date >= start,
                                           PayAttendance.work_date <= end).all()
    for r in rows:
        day = r.work_date
        if day.weekday() in off_weekdays:
            continue
        if not r.check_in or not r.check_out:
            incomplete += 1
            continue
        hours = min(float(r.hours or 0), required)
        actual_hours += max(hours, 0.0)
        if hours >= float(S["full_day_hours"]):
            full_days += 1
        elif hours >= float(S["half_day_hours"]):
            half_days += 1
        elif hours > 0:
            short_days += 1

    paid_weekly_off_hours = weekly_off_days * required if S["paid_weekly_off"] == "1" else 0.0
    total_paid_hours = actual_hours + paid_weekly_off_hours
    follows_attendance = emp.track_attendance and S["use_attendance"] == "1"
    formula = eng.attendance_salary(monthly_salary, calendar_days, required, actual_hours, weekly_off_days,
                                    S["paid_weekly_off"] == "1", follows_attendance)
    final_salary = formula["final_salary"]

    return {
        "monthly_salary": formula["monthly_salary"],
        "hourly_rate": formula["hourly_rate"],
        "required_daily_hours": required,
        "calendar_days": calendar_days,
        "working_days": calendar_days - weekly_off_days,
        "full_days": full_days,
        "half_days": half_days,
        "short_days": short_days,
        "incomplete": incomplete,
        "absent_days": 0,
        "weekly_off_days": weekly_off_days,
        "actual_working_hours": r2(actual_hours),
        "paid_weekly_off_hours": r2(paid_weekly_off_hours),
        "total_paid_hours": r2(total_paid_hours),
        "final_salary": r2(final_salary),
        "pay_follows_attendance": follows_attendance,
    }


def run_month(db: Session, label: str, start: date, end: date, user_id: int | None, fiscal_year: str) -> PayRun:
    S = pay_settings(db)
    cfgs: dict[str, dict] = {}
    run = PayRun(fiscal_year=fiscal_year, label=label, period_start=start, period_end=end, status="draft",
                 created_at=now(), created_by=user_id)
    db.add(run)
    db.flush()
    tot = {k: 0.0 for k in ("gross", "employee_pf", "tax", "net", "tax_sst", "tax_remaining", "pf_employer", "gratuity", "medical", "annual_items")}
    count = 0
    for emp in db.query(PayEmployee).filter(PayEmployee.active).order_by(PayEmployee.code):
        cfg = cfgs.get(emp.profile_code) or cfgs.setdefault(emp.profile_code, load_cfg(db, emp.profile_code))
        res = compute_employee(db, emp, cfg)
        inp = res["inputs_annual"]
        m = monthly_amounts(db, emp, cfg, inp)
        att = attendance_summary(db, emp, start, end, S)
        attendance_pay = attendance_month_salary(db, emp, start, end, S)
        factor = attendance_pay["final_salary"] / attendance_pay["monthly_salary"] if attendance_pay["monthly_salary"] else 1.0
        t = res["totals"]
        gross = attendance_pay["final_salary"]
        epf_rate = cfg["params"].get("employee_pf_rate", 0)
        emp_pf = (t["pf_base"] / 12) * epf_rate / 100 * factor if "employer_pf" in cfg["enabled"] else 0.0
        tax = t["monthly_tax"]
        net = gross - emp_pf - tax
        split = {"to_staff": r2(net), "tax_sst": r2(t["monthly_sst"]), "tax_remaining": r2(t["monthly_remaining"]),
                 "pf_employee": r2(emp_pf), "pf_employer": r2(t["employer_pf"] / 12), "gratuity": r2(t["gratuity"] / 12),
                 "medical": r2(t["medical"] / 12)}
        warnings = list(att["warnings"])
        if net < 0:
            warnings.append("Take-home pay is negative: monthly tax is more than the pay after absence.")
        detail = {"attendance": att, "attendance_pay": attendance_pay, "monthly_parts": {k: r2(v) for k, v in m["parts"].items()}, "gross_full_month": r2(m["gross"]),
                  "annual_items": r2(m["annual_items"]), "split": split, "calc": res, "warnings": warnings,
                  "employee": res["employee"]}
        db.add(PayRunLine(run_id=run.id, employee_id=emp.id, employee_name=emp.name, profile_code=emp.profile_code,
                          gross=r2(gross), employee_pf=r2(emp_pf), tax=r2(tax), net=r2(net), detail_json=json.dumps(detail)))
        tot["gross"] += r2(gross); tot["employee_pf"] += r2(emp_pf); tot["tax"] += r2(tax); tot["net"] += r2(net)
        tot["tax_sst"] += split["tax_sst"]; tot["tax_remaining"] += split["tax_remaining"]
        tot["pf_employer"] += split["pf_employer"]; tot["gratuity"] += split["gratuity"]; tot["medical"] += split["medical"]
        tot["annual_items"] += r2(m["annual_items"] / 12)
        count += 1
    tot = {k: r2(v) for k, v in tot.items()}
    tot["employees"] = count
    tot["pf_total"] = r2(tot["employee_pf"] + tot["pf_employer"])
    run.config_json = json.dumps({"profiles": {k: cfg_dump(v) for k, v in cfgs.items()}, "settings": S})
    run.totals_json = json.dumps(tot)
    db.commit()
    return run


def verify_run(db: Session, run: PayRun) -> dict:
    """Recompute every line from the rules saved with the run and compare - proves an old month can be reproduced."""
    snap = json.loads(run.config_json)
    cfgs = {k: cfg_load(v) for k, v in snap["profiles"].items()}
    bad = []
    for ln in run.lines:
        d = json.loads(ln.detail_json)
        c = d["calc"]
        cfg = cfgs[ln.profile_code]
        again = eng.calculate(cfg, c["inputs_annual"], {})
        if abs(again["totals"]["annual_tax"] - c["totals"]["annual_tax"]) > 0.005:
            bad.append({"employee": ln.employee_name, "saved": c["totals"]["annual_tax"], "recomputed": again["totals"]["annual_tax"]})
    return {"lines": len(run.lines), "mismatches": bad, "reproduced": not bad}


def days_in_month(y: int, m: int) -> int:
    return calendar.monthrange(y, m)[1]
