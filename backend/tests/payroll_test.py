"""Checks the payroll engine against hand-worked figures that follow the owner's Excel workbook. Run: python tests/payroll_test.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services import payroll_engine as eng  # noqa: E402
from app.services.payroll import PARAM_DEFS, SLAB_DEFS  # noqa: E402

ALL = {"basic", "grade", "allowance", "dashain", "force_leave", "bonus", "leave_encashment", "employer_pf", "gratuity", "medical",
       "other_arf", "total_contribution", "life_insurance", "female_credit", "ssf"}
NAMES = {c: c for c in ALL}


def cfg(kind, enabled=ALL, params=None):
    p = {k: v for k, _, _, _, v in PARAM_DEFS[kind]}
    p.update(params or {})
    slabs = {"single": [], "couple": [], "all": []}
    for grp, rows in SLAB_DEFS[kind].items():
        slabs[grp] = [{"width": w, "rate": r, "label": l} for w, r, l in rows]
    return {"profile": {"code": kind, "kind": kind, "name": kind, "fiscal_year": ""}, "params": p, "slabs": slabs,
            "enabled": set(enabled), "custom": [], "names": NAMES}


def close(a, b, tol=0.01):
    assert abs(a - b) <= tol, f"{a} != {b}"


def main():
    # --- progressive tax is band by band
    t, rows = eng.progressive(5_000_000, cfg("8384")["slabs"]["all"])
    close(t, 955_000)  # 10,000 + 50,000 + 200,000 + 405,000 + 290,000
    t, _ = eng.progressive(6_000_000, cfg("salary")["slabs"]["single"])
    close(t, 1_855_000)
    t, _ = eng.progressive(6_000_000, cfg("salary")["slabs"]["couple"])
    close(t, 1_826_000)
    t, _ = eng.progressive(0, cfg("salary")["slabs"]["single"])
    close(t, 0)

    # --- 8384 method
    inp = {"basic": 600_000, "grade": 60_000, "allowance": 120_000, "dashain": 50_000, "bonus": 100_000, "leave_encashment": 40_000,
           "life_insurance": 30_000, "other_arf": 0, "gender": "M", "tax_status": "single", "custom": {}}
    r = eng.calculate(cfg("8384"), inp)
    T = r["totals"]
    close(T["employer_pf"], 66_000); close(T["gratuity"], 54_978); close(T["medical"], 11_022)
    close(T["assessable"], 1_102_000); close(T["contribution"], 198_000); close(T["eligible"], 198_000)
    close(T["taxable"], 874_000); close(T["annual_tax"], 8_740); close(T["monthly_tax"], 8_740 / 12)
    # the one-third rule binds for a small contribution
    r = eng.calculate(cfg("8384"), {**inp, "basic": 100_000, "grade": 0, "allowance": 3_000_000, "dashain": 0, "bonus": 0, "leave_encashment": 0})
    close(r["totals"]["eligible"], r["totals"]["contribution"])
    # the 500,000 cap binds for a big contribution
    r = eng.calculate(cfg("8384"), {**inp, "basic": 6_000_000, "grade": 0})
    close(r["totals"]["eligible"], 500_000)
    # life insurance limit: capped at 40,000 by default; 0 = no limit (matches the Excel)
    r = eng.calculate(cfg("8384"), {**inp, "life_insurance": 90_000}); close(r["totals"]["taxable"], 874_000 + 30_000 - 40_000)
    r = eng.calculate(cfg("8384", params={"life_insurance_cap": 0}), {**inp, "life_insurance": 90_000}); close(r["totals"]["taxable"], 874_000 + 30_000 - 90_000)
    # female credit = 10% of the tax; only for F; can be switched off
    big = {**inp, "basic": 3_000_000, "grade": 0, "allowance": 0}
    m = eng.calculate(cfg("8384"), big)["totals"]
    f = eng.calculate(cfg("8384"), {**big, "gender": "F"})["totals"]
    close(f["credit"], m["annual_tax"] * 0.10); close(f["balance_tax"], m["annual_tax"] * 0.90); close(m["credit"], 0)
    off = eng.calculate(cfg("8384", enabled=ALL - {"female_credit"}), {**big, "gender": "F"})["totals"]
    close(off["credit"], 0)
    # SSF member: the 1% first band is waived; only when SSF is switched on
    s = eng.calculate(cfg("8384"), {**inp, "ssf_member": True})["totals"]
    close(s["annual_tax"], 0); assert s["sst_waived"]
    s = eng.calculate(cfg("8384"), {**big, "ssf_member": True})["totals"]
    close(s["annual_tax"], m["annual_tax"] - 10_000)

    # --- switching a part off removes it everywhere (value counts as zero, step not shown)
    r = eng.calculate(cfg("8384", enabled=ALL - {"bonus", "medical"}), inp)
    keys = {s["key"] for s in r["steps"]}
    assert "bonus" not in keys and "medical" not in keys
    close(r["totals"]["assessable"], 1_102_000 - 100_000 - 11_022)
    close(r["totals"]["contribution"], 66_000 * 2 + 54_978)
    r = eng.calculate(cfg("8384", enabled=ALL - {"employer_pf", "gratuity", "medical"}), inp)
    close(r["totals"]["contribution"], 0); close(r["totals"]["eligible"], 0)
    r = eng.calculate(cfg("8384", params={"pf_multiplier": 1}), inp); close(r["totals"]["contribution"], 66_000 + 54_978 + 11_022)

    # --- Salary method: contribution entered, Single/Couple, life insurance NOT subtracted
    sal = {"basic": 700_000, "grade": 50_000, "allowance": 100_000, "dashain": 60_000, "bonus": 80_000, "total_contribution": 300_000,
           "life_insurance": 40_000, "tax_status": "single", "custom": {}}
    r = eng.calculate(cfg("salary"), sal); T = r["totals"]
    close(T["assessable"], 1_127_475); close(T["eligible"], 300_000); close(T["taxable"], 827_475)
    close(T["annual_tax"], 50_495); close(T["monthly_sst"], 5_000 / 12); close(T["monthly_remaining"], 45_495 / 12)
    close(T["monthly_sst"] + T["monthly_remaining"], T["monthly_tax"])
    c = eng.calculate(cfg("salary"), {**sal, "tax_status": "couple"})["totals"]
    close(c["annual_tax"], 6_000 + 20_000 + (827_475 - 800_000) * 0.20)  # couple: first band is 600,000

    # --- Formula Auditor includes the 39% column the Excel leaves out
    a = eng.audit_salary_tax(6_000_000, "single", cfg("salary")["slabs"]["single"])
    close(a["total"], 1_855_000); close(a["excel_total_without_last"], 1_465_000); close(a["omitted_by_excel"], 390_000)
    a = eng.audit_salary_tax(4_000_000, "single", cfg("salary")["slabs"]["single"]); close(a["omitted_by_excel"], 0)
    print("PAYROLL ENGINE TESTS PASSED")


main()
