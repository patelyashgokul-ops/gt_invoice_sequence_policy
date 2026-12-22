from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = "account.journal"

    gt_policy_ids = fields.One2many(
        "gt.invoice.sequence.policy", "journal_id", string="Invoice Sequence Policies",
        groups="account.group_account_invoice", readonly=True,
    )
