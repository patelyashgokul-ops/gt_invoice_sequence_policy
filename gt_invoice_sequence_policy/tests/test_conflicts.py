from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import PolicyCase


@tagged("post_install", "-at_install")
class TestConflicts(PolicyCase):
    def test_overlap(self):
        self.policy(date_to=self.day)
        for values in ({"prefix": "OTHER"}, {"journal_id": self.other_sale.id}):
            with self.assertRaises(ValidationError):
                self.policy(date_from=self.day, **values)
        self.policy(date_from="2026-03-02")
        self.policy(journal_id=self.other_sale.id, prefix="INVOICE")

    def test_history(self):
        ref = "AHM/INV/2026/0050"
        move = self.invoice(name=ref, post=True)
        policy = self.policy(date_from=self.day)
        self.assertEqual(policy._review(self.day)[3], "AHM/INV/2026/0051")
        policy.start_number = 3
        self.assertEqual(policy.status, "conflict")
        self.assertIn(policy, self.Policy.search([("status", "=", "conflict")]))
        with self.assertRaises(ValidationError):
            policy.action_validate()
        self.assertEqual(move.name, ref)
        policy.start_number = 1
        move.button_draft()
        self.assertEqual(policy._review(self.day)[3], "AHM/INV/2026/0051")
        move.button_cancel()
        self.assertEqual(policy._review(self.day)[3], "AHM/INV/2026/0051")

    def test_collision(self):
        self.invoice(journal_id=self.other_sale, name="AHM/INV/2026/0001", post=True)
        self.assertEqual(self.policy()._review(self.day)[0], "conflict")

    def test_incompatible(self):
        self.invoice(post=True)
        self.assertEqual(self.policy()._review(self.day)[0], "conflict")
