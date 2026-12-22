from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import PolicyCase


@tagged("post_install", "-at_install")
class TestSecurity(PolicyCase):
    def test_access(self):
        manager = self.policy_user("account.group_account_manager")
        reader = self.policy_user("account.group_account_invoice")
        internal = self.policy_user("base.group_user")
        self.Policy = self.Policy.with_user(manager)
        policy = self.policy()
        policy.action_validate()
        restricted = policy.with_user(reader)
        self.assertEqual(restricted.status, "ready")
        self.assertTrue(self.invoice().with_user(reader).gt_estimate)
        for method in (restricted.action_validate, restricted.action_draft, restricted.action_archive,
                       restricted.unlink, lambda: restricted.write({"prefix": "ABC"}),
                       lambda: restricted.copy(), lambda: policy.with_user(internal).read(["name"])):
            with self.assertRaises(AccessError):
                method()

    def test_no_activation(self):
        policy = self.Policy.with_context(default_state="active").create({
            "name": "Sales", "move_type": "out_invoice", "journal_id": self.sale.id, "prefix": "INV"})
        self.assertEqual(policy.state, "draft")
        for vals in ({"state": "active"}, {"active": False}, {"state": "validated"}):
            with self.assertRaises(UserError):
                policy.write(vals)
            with self.assertRaises(UserError):
                self.policy(**vals)

    def test_company(self):
        other = self.setup_other_company()
        journal = other["default_journal_sale"]
        journal.company_id.write({"fiscalyear_last_month": "3", "fiscalyear_last_day": 31})
        self.Policy = self.Policy.with_company(journal.company_id)
        with self.assertRaises(UserError):
            self.policy(journal_id=journal.id)
        first = self.policy()
        second = self.policy(company_id=journal.company_id.id, journal_id=journal.id)
        reader = self.policy_user("account.group_account_invoice")
        visible = self.Policy.with_user(reader).with_context(allowed_company_ids=self.company.ids)
        self.assertEqual(visible.search([]).ids, first.ids)
        with self.assertRaises(AccessError):
            visible.browse(second.id).read(["name"])
