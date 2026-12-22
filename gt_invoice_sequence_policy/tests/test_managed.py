from datetime import date, timedelta

from unittest.mock import patch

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
        with patch.object(type(self.env["ir.cron"]), "_commit_progress", return_value=60):
            self.env["account.move"]._autopost_draft_entries()
        self.assertEqual(m.state, "posted")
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

    def test_config(self):
        p = self.policy(reset="fiscal")
        p.action_validate()
        self.sale.refund_sequence = False
        with self.assertRaises(UserError):
            p.action_activate()
        self.sale.refund_sequence = True
        p.action_activate()
        p.action_draft()
        p.action_validate()
        p.action_activate()
        for rec, vals in ((self.sale, {"refund_sequence": False}), (self.sale, {"sequence_override_regex": "^.*$"}),
                          (self.company, {"fiscalyear_last_month": "3"})):
            with self.assertRaises(UserError):
                rec.write(vals)
        with self.assertRaises(UserError):
            self.policy(prefix="OTHER")
        with self.assertRaises(UserError):
            self.policy(journal_id=self.other_sale.id, reset="fiscal")

    def test_companies(self):
        other = self.setup_other_company()
        j = other["default_journal_sale"]
        c = j.company_id
        c.write({"fiscalyear_last_month": "3", "fiscalyear_last_day": 31})
        self.Policy = self.Policy.with_company(c)
        self.activate()
        self.activate(journal_id=j.id, company_id=c.id)
        first = self.invoice(post=True)
        second = self.env["account.move"].with_company(c).create({
            "partner_id": self.partner_a.id, "move_type": "out_invoice",
            "company_id": c.id, "journal_id": j.id,
            "invoice_date": self.day, "date": self.day,
            "invoice_line_ids": [self._prepare_invoice_line(name="Service", price_unit=50,
                account_id=other["default_account_revenue"])]})
        second.action_post()
        self.assertEqual(first.name, "AHM/INV/2026/0001")
        self.assertEqual(second.name, first.name)
        for data, period in ((self.company_data, "2026"), (other, "25-26")):
            journal = data["default_journal_purchase"]
            company = journal.company_id
            self.activate(company_id=company.id, journal_id=journal.id, move_type="in_invoice",
                          prefix="BILL", reset="fiscal")
            bill = self.env["account.move"].with_company(company).create({
                "move_type": "in_invoice", "journal_id": journal.id, "partner_id": self.partner_a.id,
                "invoice_date": self.day, "date": self.day,
                "invoice_line_ids": [self._prepare_invoice_line(name="Service", price_unit=50,
                                                                account_id=data["default_account_expense"])]})
            bill.action_post()
            self.assertEqual(bill.name, f"AHM/BILL/{period}/0001")

    def test_secure(self):
        self.sale.restrict_mode_hash_table = True
        self.activate()
        m = self.invoice()
        m._post(soft=False)
        self.assertTrue(m.inalterable_hash)
        with self.assertRaises(UserError):
            m.button_draft()
        self.assertEqual(m.state, "posted")

    def test_lock(self):
        self.activate()
        self.company.fiscalyear_lock_date = date(2024, 12, 31)
        self.day = date(2024, 2, 29)
        m = self.invoice()
        m.action_post()
        self.assertGreater(m.date, self.company.fiscalyear_lock_date)
        self.assertEqual(m.name, f"AHM/INV/{m.date.year}/0001")
        self.assertTrue(m._sequence_matches_date())

    def test_conflict(self):
        self.activate()
        m = self.invoice()
        # Simulate inconsistent migrated configuration unreachable via policy actions.
        other = self.activate(journal_id=self.other_sale.id, branch_code="SRT")
        self.env.cr.execute("UPDATE gt_invoice_sequence_policy SET journal_id=%s WHERE id=%s",
                            (self.sale.id, other.id))
        other.invalidate_recordset()
        with self.assertRaisesRegex(UserError, "conflicting"):
            m.action_post()
        self.assertEqual(m.state, "draft")
        self.assertFalse(m.gt_applied_id)

    def test_tax_and_misc(self):
        self.activate()
        m = self.invoice()
        m.invoice_line_ids.tax_ids = self.tax_sale_a
        self.assertGreater(m.amount_tax, 0)
        expected = m.amount_total, m.amount_tax
        m.action_post()
        self.assertEqual((m.amount_total, m.amount_tax), expected)
        journal = self.company_data["default_journal_misc"]
        entry = self.env["account.move"].create({
            "journal_id": journal.id, "date": self.day,
            "line_ids": [self._prepare_entry_line(self.company_data["default_account_revenue"], credit=50),
                         self._prepare_entry_line(self.company_data["default_account_expense"], debit=50)],
        })
        entry.action_post()
        self.assertTrue(entry.name.startswith(journal.code))
        self.assertFalse(entry.gt_applied_id)

    def test_history_guard(self):
        old = self.invoice(name="AHM/INV/2026/0009", post=True)
        self.activate()
        old.button_draft()
        with self.assertRaises(UserError):
            old.write({"name": "/"})
        old.action_post()
        self.assertEqual(old.name, "AHM/INV/2026/0009")
        self.assertEqual(self.invoice(post=True).name, "AHM/INV/2026/0010")

    def test_mixed_bulk(self):
        self.activate()
        self.activate(journal_id=self.other_sale.id, branch_code="SRT")
        a, b = self.invoice(), self.invoice(journal_id=self.other_sale)
        (b | a).action_post()
        self.assertEqual([a.name, b.name], ["AHM/INV/2026/0001", "SRT/INV/2026/0001"])

    def test_native_collision(self):
        self.activate(branch_code=False, prefix="OTHS")
        other = self.invoice(journal_id=self.other_sale)
        with self.assertRaisesRegex(UserError, "protected"):
            other.action_post()
        self.assertEqual(other.state, "draft")
        self.assertFalse(other.gt_applied_id)



    def test_history_combined_write(self):
        old = self.invoice(name="AHM/INV/2026/0009", post=True)
        self.activate()
        old.button_draft()
        with self.assertRaisesRegex(UserError, "Preserve existing"):
            old.write({"state": "posted", "name": "/", "date": date(2023, 1, 1)})
        self.assertEqual(old.name, "AHM/INV/2026/0009")

    def test_supplier_reference(self):
        self.activate(move_type="in_invoice", journal_id=self.purchase.id, prefix="BILL")
        bill = self.invoice("in_invoice", journal_id=self.purchase)
        bill.ref = "Supplier-998"
        before = (bill.currency_id, bill.invoice_payment_term_id, bill.amount_untaxed,
                  bill.amount_total, bill.invoice_date, bill.date, bill.company_id, bill.journal_id)
        bill.action_post()
        self.assertEqual((bill.name, bill.ref), ("AHM/BILL/2026/0001", "Supplier-998"))
        self.assertEqual(before, (bill.currency_id, bill.invoice_payment_term_id, bill.amount_untaxed,
                                  bill.amount_total, bill.invoice_date, bill.date, bill.company_id, bill.journal_id))
        self.assertTrue(bill.currency_id.is_zero(sum(bill.line_ids.mapped("balance"))))
        self.assertIn("liability_payable", bill.line_ids.account_id.mapped("account_type"))

    def test_external_access(self):
        policy = self.activate()
        for user in (self.env.ref("base.public_user"), self.policy_user("base.group_portal")):
            restricted = policy.with_user(user)
            for action in (lambda: restricted.read(["name"]), restricted.action_archive, restricted.unlink):
                with self.assertRaises(AccessError):
                    action()
