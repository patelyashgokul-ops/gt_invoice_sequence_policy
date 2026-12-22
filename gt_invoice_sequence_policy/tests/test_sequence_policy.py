from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import PolicyCase


@tagged("post_install", "-at_install")
class TestPolicy(PolicyCase):
    def test_lifecycle(self):
        policy = self.policy()
        policy.action_validate()
        self.assertEqual(policy.state, "validated")
        with self.assertRaises(ValidationError):
            policy.write({"prefix": "ABC"})
        policy.action_draft()
        policy.action_archive()
        self.assertFalse(policy.active)
        self.assertEqual(policy.state, "archived")

    def test_invalid(self):
        for values in ({"prefix": "INV.*"}, {"branch_code": "A/B"}, {"padding": 0},
                       {"padding": 10}, {"start_number": -1}, {"date_to": "2023-01-01"},
                       {"journal_id": self.purchase.id}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                self.policy(**values)

    def test_unsupported(self):
        self.sale.refund_sequence = False
        with self.assertRaises(ValidationError):
            self.policy()
        self.sale.refund_sequence = True
        self.sale.sequence_override_regex = "^.*$"
        with self.assertRaises(ValidationError):
            self.policy()

    def test_views(self):
        for model, xml_id, field in (
            (self.Policy, "gt_invoice_sequence_policy.policy_form", "estimate"),
            (self.Policy, "gt_invoice_sequence_policy.policy_list", "status"),
            (self.Policy, "gt_invoice_sequence_policy.policy_search", "conflict"),
            (self.sale, "account.view_account_journal_form", "gt_policy_ids"),
            (self.env["account.move"], "account.view_move_form", "gt_estimate"),
        ):
            view = self.env.ref(xml_id)
            self.assertIn(field, model.get_view(view.id, view.type)["arch"])
