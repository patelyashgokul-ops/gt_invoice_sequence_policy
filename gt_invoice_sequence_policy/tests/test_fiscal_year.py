from datetime import date

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import PolicyCase


@tagged("post_install", "-at_install")
class TestPeriods(PolicyCase):
    def test_calendar(self):
        policy = self.policy(start_number=27, padding=5, branch_code=False)
        for day in (date(2024, 2, 29), date(2026, 12, 31), date(2027, 1, 1)):
            self.assertEqual(policy._review(day)[3], f"INV/{day.year}/00027")
        policy.reset = "never"
        self.assertEqual(policy._review(self.day)[3], "INV/00027")
        self.assertEqual(policy._format(self.day, 123456)[-1], "INV/123456")
        with self.assertRaises(ValidationError):
            policy._format(self.day, 1000000000)

    def test_fiscal(self):
        self.company.write({"fiscalyear_last_month": "3", "fiscalyear_last_day": 31})
        policy = self.policy(reset="fiscal")
        for day, label in ((date(2027, 3, 31), "26-27"), (date(2027, 4, 1), "27-28"),
                           (date(2024, 2, 29), "23-24")):
            self.assertEqual(policy._review(day)[3], f"AHM/INV/{label}/0001")
        self.assertEqual(policy._review(date(2010, 6, 1))[0], "unsupported")
