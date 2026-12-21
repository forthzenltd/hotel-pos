"""Payroll calculation engine (Nepal) - pure functions, no database.

Two separate calculation profiles, exactly following the Excel workbook the owner supplied:

  * "salary"  - the *Salary* sheet: contribution is ENTERED, Single/Couple slabs, life insurance not subtracted.
  * "8384"    - the *8384* sheet: contributions are CALCULATED (PF x multiplier + gratuity + ARF + medical),
                one set of slabs, life insurance subtracted, female tax credit.

plus `audit_salary_tax` - the *Formula Auditor* sheet, an independent column-by-column re-calculation
(with the 39% column included, which the Excel SUM(E:I) leaves out).

Every percentage, threshold and slab comes from `cfg` (loaded from the database), never from this file.
Amounts are kept at full precision; rounding happens only on the final output figures.

cfg = {
  "profile": {"code", "kind", "name", "fiscal_year"},
  "params":  {key: float},
  "slabs":   {"single": [{"width","rate","label"}], "couple": [...], "all": [...]},   # width None = "and above"
  "enabled": {component codes that are switched on},
  "custom":  [{"code","name"}],        # extra allowance types the admin added (taxable earnings)
  "names":   {code: display name},
}
inp = annual amounts {"basic","grade","allowance","dashain","force_leave","bonus","leave_encashment","life_insurance",
                      "other_arf","total_contribution", "custom": {code: amount}} plus
      "tax_status" (single|couple), "gender" (M|F), "ssf_member" (bool).
sources = {component code: "manual" | "import"} - to label where each input came from.
"""
from __future__ import annotations


def attendance_salary(monthly_salary: float, calendar_days: int, required_daily_hours: float,
                      actual_working_hours: float, weekly_off_days: int, paid_weekly_off: bool,
                      pay_follows_attendance: bool) -> dict:
    """Calculate attendance-based salary without average hours or a fixed half-day amount."""
    monthly_salary = float(monthly_salary)
    required_daily_hours = float(required_daily_hours)
    calendar_days = int(calendar_days)
    hourly_rate = monthly_salary / (calendar_days * required_daily_hours) if calendar_days > 0 and required_daily_hours > 0 else 0.0
    actual = max(float(actual_working_hours), 0.0)
    paid_off = int(weekly_off_days) * required_daily_hours if paid_weekly_off else 0.0
    total = actual + paid_off
    final_salary = hourly_rate * total if pay_follows_attendance else monthly_salary
    return {
        "monthly_salary": round(monthly_salary, 2),
        "hourly_rate": round(hourly_rate, 4),
        "calendar_days": calendar_days,
        "required_daily_hours": required_daily_hours,
        "actual_working_hours": round(actual, 2),
        "paid_weekly_off_hours": round(paid_off, 2),
        "total_paid_hours": round(total, 2),
        "final_salary": round(final_salary, 2),
    }


def n(x: float) -> str:
    """12,345.5 style number for formula text."""
    s = f"{x:,.2f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def progressive(taxable: float, slabs: list[dict]) -> tuple[float, list[dict]]:
    """Tax band by band: each band's slice of income x that band's rate, then added up. Never one flat rate."""
    left = max(taxable, 0.0)
    start = 0.0
    total = 0.0
    rows = []
    for s in slabs:
        width = s.get("width")
        part = left if width is None else min(left, width)
        tax = part * s["rate"] / 100.0
        rows.append({"label": s.get("label") or f"{s['rate']:g}%", "rate": s["rate"], "from": start,
                     "to": None if width is None else start + width, "income_in_band": part, "tax": tax})
        total += tax
        left -= part
        if width is not None:
            start += width
    return total, rows


class _Steps:
    """Collects the calculation steps shown to the user: label, formula text, value, and where it came from."""

    def __init__(self):
        self.items: list[dict] = []

    def add(self, key, label, value, formula="", source="calculated", group="calc"):
        self.items.append({"key": key, "label": label, "value": value, "formula": formula, "source": source, "group": group})
        return value


def _inputs(cfg, inp, sources, st: _Steps):
    """Read the switched-on salary inputs. A switched-off component is zero and is not shown at all."""
    on = cfg["enabled"]
    names = cfg["names"]
    v = {}
    for code in ("basic", "grade", "allowance", "dashain", "force_leave", "bonus", "leave_encashment"):
        if code in on:
            v[code] = float(inp.get(code) or 0)
            st.add(code, names.get(code, code), v[code], "", sources.get(code, "manual"), "input")
        else:
            v[code] = 0.0
    custom_total = 0.0
    for c in cfg.get("custom", []):
        amt = float((inp.get("custom") or {}).get(c["code"]) or 0)
        custom_total += amt
        st.add("custom:" + c["code"], c["name"], amt, "", sources.get(c["code"], "manual"), "input")
    v["custom_total"] = custom_total
    return v


def _split_sst(rows, tax, params, ssf_member, st: _Steps):
    """The first band is the 1% Social Security Tax. Employees who contribute to the SSF do not pay it."""
    sst = rows[0]["tax"] if rows else 0.0
    waived = False
    if ssf_member and params.get("sst_waived_for_ssf", 1) and sst > 0:
        waived = True
        tax -= sst
        rows[0]["waived"] = sst
        rows[0]["tax"] = 0.0
        st.add("sst_waiver", "1% SST waived (SSF member)", -sst, f"First band tax {n(sst)} is not charged", "calculated")
        sst = 0.0
    return sst, tax, waived


def calc_salary(cfg, inp, sources=None) -> dict:
    """Salary sheet. Contribution is entered, slabs depend on Single/Couple, life insurance is NOT subtracted."""
    sources = sources or {}
    p, on = cfg["params"], cfg["enabled"]
    st = _Steps()
    v = _inputs(cfg, inp, sources, st)
    base = v["basic"] + v["grade"]
    pf_rate, gr_rate = p.get("employer_pf_rate", 10), p.get("gratuity_rate", 8.33)

    pf = base * pf_rate / 100 if "employer_pf" in on else 0.0
    if "employer_pf" in on:
        st.add("employer_pf", "Employer PF", pf, f"(Basic {n(v['basic'])} + Grade {n(v['grade'])}) × {pf_rate:g}%")
    grat = base * gr_rate / 100 if "gratuity" in on else 0.0
    if "gratuity" in on:
        st.add("gratuity", "Gratuity", grat, f"(Basic {n(v['basic'])} + Grade {n(v['grade'])}) × {gr_rate:g}%")

    assess = (v["basic"] + v["grade"] + v["allowance"] + v["custom_total"] + pf + grat
              + v["dashain"] + v["force_leave"] + v["bonus"] + v["leave_encashment"])
    st.add("assessable", "Assessible income", assess,
           "Basic + Grade + Allowances + Employer PF + Gratuity + Dashain + Force leave + Bonus + Leave encashment", group="total")

    contrib = float(inp.get("total_contribution") or 0) if "total_contribution" in on else 0.0
    if "total_contribution" in on:
        st.add("total_contribution", "Total contribution (entered / imported)", contrib,
               "Not calculated here - taken from your audit workbook", sources.get("total_contribution", "manual"), "input")
    frac, cap = p.get("deduction_fraction", 3), p.get("deduction_cap", 500000)
    a, b = assess / frac, contrib
    eligible = min(a, b, cap)
    binds = "one-third of assessible income" if eligible == a else "total contribution" if eligible == b else "the cap"
    st.add("eligible", "Eligible deduction", eligible,
           f"Lowest of: assessible ÷ {frac:g} = {n(a)}, contribution = {n(b)}, cap = {n(cap)}  → {binds}", group="total")
    taxable = assess - eligible
    st.add("taxable", "Taxable income", taxable, f"Assessible {n(assess)} − Eligible deduction {n(eligible)}  (life insurance is not subtracted in this method)", group="total")

    grp = "couple" if inp.get("tax_status") == "couple" else "single"
    tax, rows = progressive(taxable, cfg["slabs"][grp])
    sst, tax, waived = _split_sst(rows, tax, p, bool(inp.get("ssf_member")), st)
    # (the SST waiver shown above already removed the first band from `tax`)
    remaining = tax - sst
    annual = tax
    st.add("annual_tax", "Annual tax", annual, "Sum of every band below", group="total")
    return {
        "kind": "salary", "status_group": grp, "steps": st.items, "slabs": rows,
        "totals": {"assessable": assess, "contribution": contrib, "eligible": eligible, "taxable": taxable,
                   "annual_tax": annual, "credit": 0.0, "balance_tax": annual,
                   "monthly_tax": annual / 12, "monthly_sst": sst / 12, "monthly_remaining": remaining / 12,
                   "sst_waived": waived, "employer_pf": pf, "gratuity": grat, "medical": 0.0, "pf_base": base},
        "warnings": [],
    }


def calc_8384(cfg, inp, sources=None) -> dict:
    """8384 sheet. Contributions are calculated, life insurance is subtracted, female credit applies."""
    sources = sources or {}
    p, on = cfg["params"], cfg["enabled"]
    st = _Steps()
    v = _inputs(cfg, inp, sources, st)
    base = v["basic"] + v["grade"]
    pf_rate, gr_rate, md_rate = p.get("employer_pf_rate", 10), p.get("gratuity_rate", 8.33), p.get("medical_rate", 1.67)
    basis = f"(Basic {n(v['basic'])} + Grade {n(v['grade'])})"

    pf = base * pf_rate / 100 if "employer_pf" in on else 0.0
    if "employer_pf" in on:
        st.add("employer_pf", "Employer PF", pf, f"{basis} × {pf_rate:g}%")
    grat = base * gr_rate / 100 if "gratuity" in on else 0.0
    if "gratuity" in on:
        st.add("gratuity", "Gratuity", grat, f"{basis} × {gr_rate:g}%")
    med = base * md_rate / 100 if "medical" in on else 0.0
    if "medical" in on:
        st.add("medical", "Medical insurance (employer)", med, f"{basis} × {md_rate:g}%")

    assess = (v["basic"] + v["grade"] + v["allowance"] + v["custom_total"] + pf + grat + med
              + v["dashain"] + v["force_leave"] + v["bonus"] + v["leave_encashment"])
    st.add("assessable", "Assessible income", assess,
           "Basic + Grade + Allowances + Employer PF + Gratuity + Medical + Dashain + Force leave + Bonus + Leave encashment", group="total")

    arf = float(inp.get("other_arf") or 0) if "other_arf" in on else 0.0
    if "other_arf" in on:
        st.add("other_arf", "Other ARF contribution", arf, "", sources.get("other_arf", "manual"), "input")
    mult = p.get("pf_multiplier", 2)
    contrib = pf * mult + grat + arf + med
    st.add("total_contribution", "Total contribution", contrib,
           f"Employer PF {n(pf)} × {mult:g} + Gratuity {n(grat)} + Other ARF {n(arf)} + Medical {n(med)}", group="total")
    frac, cap = p.get("deduction_fraction", 3), p.get("deduction_cap", 500000)
    a, b = assess / frac, contrib
    eligible = min(a, b, cap)
    binds = "one-third of assessible income" if eligible == a else "total contribution" if eligible == b else "the cap"
    st.add("eligible", "Eligible deduction", eligible,
           f"Lowest of: assessible ÷ {frac:g} = {n(a)}, contribution = {n(b)}, cap = {n(cap)}  → {binds}", group="total")

    life_raw = float(inp.get("life_insurance") or 0) if "life_insurance" in on else 0.0
    life_cap = p.get("life_insurance_cap", 0)
    life = min(life_raw, life_cap) if life_cap and life_cap > 0 else life_raw
    if "life_insurance" in on:
        st.add("life_insurance", "Life insurance premium (entered)", life_raw, "", sources.get("life_insurance", "manual"), "input")
        if life_cap and life_raw > life_cap:
            st.add("life_deduction", "Life insurance deduction (capped)", life,
                   f"Premium {n(life_raw)} is more than the limit {n(life_cap)}. (Your Excel has no limit - see Rules & notes.)")
        else:
            st.add("life_deduction", "Life insurance deduction", life, f"Allowed up to {n(life_cap)}" if life_cap else "No limit set")
    taxable = assess - eligible - life
    st.add("taxable", "Taxable income", taxable, f"Assessible {n(assess)} − Eligible deduction {n(eligible)} − Life insurance {n(life)}", group="total")

    tax, rows = progressive(taxable, cfg["slabs"]["all"])
    sst, tax, waived = _split_sst(rows, tax, p, bool(inp.get("ssf_member")), st)
    st.add("annual_tax", "Total annual tax", tax, "Sum of every band below", group="total")

    credit = 0.0
    if "female_credit" in on and inp.get("gender") == "F":
        rate = p.get("female_credit_rate", 10)
        credit = tax * rate / 100
        st.add("female_credit", "Female tax credit", credit, f"Total annual tax {n(tax)} × {rate:g}%")
    balance = tax - credit
    st.add("balance_tax", "Balance tax liability", balance, f"Annual tax {n(tax)} − Credit {n(credit)}", group="total")
    return {
        "kind": "8384", "status_group": "all", "steps": st.items, "slabs": rows,
        "totals": {"assessable": assess, "contribution": contrib, "eligible": eligible, "taxable": taxable,
                   "annual_tax": tax, "credit": credit, "balance_tax": balance,
                   "monthly_tax": balance / 12, "monthly_sst": (sst * (1 - (credit / tax if tax else 0))) / 12,
                   "monthly_remaining": ((tax - sst) * (1 - (credit / tax if tax else 0))) / 12,
                   "sst_waived": waived, "employer_pf": pf, "gratuity": grat, "medical": med, "pf_base": base},
        "warnings": [],
    }


def calculate(cfg, inp, sources=None) -> dict:
    """Pick the calculation sequence of the profile. The two profiles are never mixed."""
    kind = cfg["profile"]["kind"]
    out = calc_8384(cfg, inp, sources) if kind == "8384" else calc_salary(cfg, inp, sources)
    out["profile"] = dict(cfg["profile"])
    return out


# ------------------------------------------------------------------ Formula Auditor
def audit_salary_tax(taxable: float, group: str, slabs: list[dict]) -> dict:
    """Independent re-calculation, one column per band (SST, 10%, 20%, 30%, 36%, 39%) written the way the
    Excel auditor does it:  MAX(MIN(T, upper) - lower, 0) x rate.  The total adds EVERY column (E:J).
    `excel_total_without_last` is what the Excel SUM(E:I) gives - it leaves the last band out."""
    cols, lower = [], 0.0
    for i, s in enumerate(slabs):
        upper = None if s.get("width") is None else lower + s["width"]
        amount = max((taxable if upper is None else min(taxable, upper)) - lower, 0) * s["rate"] / 100
        cols.append({"label": s.get("label") or f"{s['rate']:g}%", "rate": s["rate"], "from": lower, "to": upper, "tax": amount})
        if upper is not None:
            lower = upper
    total = sum(c["tax"] for c in cols)
    without_last = sum(c["tax"] for c in cols[:-1])
    return {"group": group, "columns": cols, "total": total, "excel_total_without_last": without_last,
            "omitted_by_excel": total - without_last}
