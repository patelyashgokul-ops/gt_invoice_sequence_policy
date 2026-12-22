from datetime import date

from odoo.tests import tagged

from .common import PolicyCase


@tagged("post_install", "-at_install")
class TestPreview(PolicyCase):
    def test_repeat(self):
        policy = self.policy()
        moves = self.invoice() | self.invoice()
        original = moves.mapped("name")

        def counters():
            return [self.env[model].sudo().search_read([], ["number_next_actual"])
                    for model in ("ir.sequence", "ir.sequence.date_range")]

        before = counters()
        for _ in range(2):
            moves.invalidate_recordset()
            for move in moves:
                self.assertEqual(move.gt_policy_id, policy)
                self.assertEqual(move.gt_estimate, "AHM/INV/2026/0001")
        self.assertEqual(moves.mapped("name"), original)
        self.assertEqual(counters(), before)

    def test_changes(self):
        self.policy()
        self.policy(journal_id=self.other_sale.id, branch_code="SRT")
        move = self.invoice()
        self.assertEqual(move.gt_estimate, "AHM/INV/2026/0001")
        move.journal_id = self.other_sale
        self.assertEqual(move.gt_estimate, "SRT/INV/2026/0001")
        move.date = date(2025, 3, 1)
        self.assertEqual(move.gt_estimate, "SRT/INV/2025/0001")
        move.date = date(2022, 1, 1)
        self.assertEqual(move.gt_status, "incomplete")
        self.assertFalse(move.gt_estimate)

    def test_categories(self):
        for kind, journal, prefix in (("out_invoice", self.sale, "INV"), ("out_refund", self.sale, "CN"),
                                      ("in_invoice", self.purchase, "BILL"), ("in_refund", self.purchase, "VC")):
            policy = self.policy(move_type=kind, journal_id=journal.id, prefix=prefix)
            self.assertEqual(self.invoice(kind, journal_id=journal).gt_policy_id, policy)

    def test_native_post(self):
        self.policy().action_validate()
        for journal in (self.sale, self.other_sale):
            move = self.invoice(journal_id=journal)
            self.assertEqual(bool(move.gt_estimate), journal == self.sale)
            move.action_post()
            self.assertTrue(move.name.startswith(journal.code + "/"))
            self.assertFalse(move.gt_estimate)
