from datetime import date, timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import PolicyCase


@tagged("post_install", "-at_install")
class TestManaged(PolicyCase):
    def activate(self, **vals):
        p = self.policy(**vals)
        p.action_validate()
        p.action_activate()
        self.assertEqual(p.state, "active")
        return p

    def test_categories(self):
        for kind, journal, prefix in (("out_invoice", self.sale, "INV"), ("in_invoice", self.purchase, "BILL"),
                                      ("out_refund", self.sale, "CN"), ("in_refund", self.purchase, "VC")):
            p = self.activate(move_type=kind, journal_id=journal.id, prefix=prefix)
            m = self.invoice(kind, journal_id=journal)
            expected = f"AHM/{prefix}/2026/0001"
            self.assertEqual(m.gt_estimate, expected)
            m.action_post()
            self.assertEqual((m.name, m.gt_applied_id), (expected, p))

    def test_bulk(self):
        self.activate(start_number=99, padding=2)
        a, b = self.invoice(), self.invoice()
        for m in (a, b):
            self.assertEqual(m.gt_estimate, "AHM/INV/2026/99")
        (a | b).action_post()
        self.assertEqual([a.name, b.name], ["AHM/INV/2026/99", "AHM/INV/2026/100"])
        self.assertEqual(self.invoice(post=True).name, "AHM/INV/2026/101")

    def test_fiscal(self):
        self.company.write({"fiscalyear_last_month": "3", "fiscalyear_last_day": 31})
        self.activate(reset="fiscal")
        self.activate(reset="fiscal", journal_id=self.other_sale.id, branch_code="SRT")
        for day, journal, expected in (
            ("2027-03-31", self.sale, "AHM/INV/26-27/0001"),
            ("2027-04-01", self.sale, "AHM/INV/27-28/0001"),
            ("2027-04-01", self.other_sale, "SRT/INV/27-28/0001"),
            ("2028-02-29", self.sale, "AHM/INV/27-28/0002"),
            ("2027-03-25", self.sale, "AHM/INV/26-27/0002"),
        ):
            self.day = date.fromisoformat(day)
            m = self.invoice(journal_id=journal)
            for _ in range(2):
                m.invalidate_recordset()
                self.assertEqual(m.gt_estimate, expected)
                self.assertIn(m.name, (False, "/"))
            m.action_post()
            self.assertEqual(m.name, expected)

    def test_rollover(self):
        self.activate()
        self.activate(reset="never", journal_id=self.other_sale.id, branch_code=False, prefix="SALE")
        for i in (1, 2):
            self.day = date(2025 + i, 1, 1)
            self.assertEqual(self.invoice(post=True).name, f"AHM/INV/{self.day.year}/0001")
            self.assertEqual(self.invoice(post=True, journal_id=self.other_sale).name, f"SALE/000{i}")

    def test_history(self):
        old = self.invoice(name="AHM/INV/2026/0152", post=True)
        with self.assertRaises(UserError):
            self.activate(start_number=3)
        self.activate()
        self.assertEqual(self.invoice(post=True).name, "AHM/INV/2026/0153")
        self.assertEqual(old.name, "AHM/INV/2026/0152")

    def test_retirement(self):
        p = self.activate(date_to="2026-12-31")
        m = self.invoice(post=True)
        for action in (p.action_draft, p.unlink, lambda: p.write({"prefix": "EDIT"}),
                       lambda: m.write({"name": "/"}), lambda: m.write({"gt_applied_id": False})):
            with self.assertRaises(UserError):
                action()
        p.action_archive()
        self.day = date(2027, 1, 1)
        draft = self.invoice()
        with self.assertRaises(UserError):
            draft._post(soft=False)
        self.assertEqual(draft.state, "draft")
        self.activate(prefix="NEW", date_from=self.day)
        draft.action_post()
        self.assertEqual(draft.name, "AHM/NEW/2027/0001")
        self.day = date(2026, 4, 1)
        self.assertEqual(self.invoice(post=True).gt_applied_id, p)

    def test_security(self):
        manager = self.policy_user("account.group_account_manager")
        reader = self.policy_user("account.group_account_invoice")
        p = self.policy().with_user(manager)
        p.action_validate()
        with self.assertRaises(AccessError):
            p.with_user(reader).action_activate()
        p.action_activate()
        m = self.invoice().with_user(reader)
        for vals in ({"name": "MANUAL"}, {"state": "posted"}, {"gt_applied_id": p.id}):
            with self.assertRaises(UserError):
                m.with_context(_gt_posting=True, _gt_allocator=True).write(vals)
        with self.assertRaises(UserError):
            self.invoice(journal_id=self.other_sale, name="AHM/INV/2026/0001")
        m.action_post()
        self.assertEqual(m.name, "AHM/INV/2026/0001")

    def test_rollback(self):
        self.activate()
        m = self.invoice()
        with self.assertRaisesRegex(UserError, "controlled"):
            with self.env.cr.savepoint():
                m.action_post()
                self.assertEqual(m.name, "AHM/INV/2026/0001")
                raise UserError("controlled")
        self.assertEqual(m.state, "draft")
        self.assertFalse(m.gt_applied_id)
        m.action_post()
        self.assertEqual(m.name, "AHM/INV/2026/0001")

    def test_lifecycle(self):
        self.activate()
        self.activate(move_type="out_refund", prefix="CN")
        m = self.invoice(post=True)
        original = m.name
        rev = m._reverse_moves([{"date": self.day, "invoice_date": self.day}])
        rev.action_post()
        self.assertEqual((rev.name, rev.reversed_entry_id), ("AHM/CN/2026/0001", m))
        duplicate = m.copy()
        self.assertFalse(duplicate.gt_applied_id)
        self.assertIn(duplicate.name, (False, "/"))
        m.button_draft()
        m.action_post()
        self.assertEqual(m.name, original)
        m.button_draft()
        m.button_cancel()
        self.assertEqual(self.invoice(post=True).name, "AHM/INV/2026/0002")

    def test_deferred(self):
        self.activate()
        self.day = fields.Date.today() + timedelta(days=15)
        m = self.invoice()
        m._post()
        self.assertEqual(m.state, "draft")
        self.assertIn(m.name, (False, "/"))
        self.assertFalse(m.gt_applied_id)
        m.write({"invoice_date": fields.Date.today(), "date": fields.Date.today()})
        m._post()
        self.assertEqual(m.name, f"AHM/INV/{m.date.year}/0001")

    def test_payment(self):
        self.activate()
        m = self.invoice()
        amount = m.amount_total
        m.action_post()
        self.assertEqual(m.amount_total, amount)
        self.assertEqual(sum(m.line_ids.mapped("balance")), 0)
        self._register_payment(m)
        self.assertEqual(m.amount_residual, 0)
