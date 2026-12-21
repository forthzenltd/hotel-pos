import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.payroll_engine import attendance_salary


def close(a, b):
    assert abs(a - b) < 0.011, (a, b)


def test_five_attendance_payroll_examples():
    close(attendance_salary(80000, 30, 6, 156, 4, True, True)["final_salary"], 80000)
    close(attendance_salary(80000, 30, 6, 143, 4, True, True)["final_salary"], 74222.22)
    close(attendance_salary(80000, 28, 6, 132, 4, True, True)["final_salary"], 74285.71)
    close(attendance_salary(80000, 31, 6, 156, 5, True, True)["final_salary"], 80000)
    close(attendance_salary(80000, 30, 6, 0, 4, True, False)["final_salary"], 80000)
