from odoo import _, api, fields, models

from .invoice_sequence_policy import DOCUMENTS, STATUS


PREVIEW = {"compute": "_compute_gt_preview", "groups": "account.group_account_invoice"}


class AccountMove(models.Model):
    _inherit = "account.move"

    gt_policy_id = fields.Many2one("gt.invoice.sequence.policy", string="Policy", **PREVIEW)
    gt_period = fields.Char(string="Period", **PREVIEW)
    gt_estimate = fields.Char(string="Estimated Next Number", **PREVIEW)
    gt_status = fields.Selection(STATUS, string="Policy Check", **PREVIEW)
    gt_message = fields.Char(string="Details", **PREVIEW)
    gt_branch = fields.Char(string="Branch Code", **PREVIEW)

    @api.depends("date", "journal_id", "company_id", "move_type", "state",
                 "journal_id.gt_policy_ids", "journal_id.gt_policy_ids.write_date")
    @api.depends_context("uid", "company")
    def _compute_gt_preview(self):
        for move in self:
            move.gt_policy_id = move.gt_period = move.gt_estimate = False
            move.gt_status = move.gt_message = move.gt_branch = False
            if move.state != "draft" or move.move_type not in dict(DOCUMENTS):
                continue
            if not move.journal_id or not move.date or not move.company_id:
                move.gt_status = "incomplete"
                move.gt_message = _("Select a company, journal and accounting date.")
                continue
            if move.company_id not in self.env.companies:
                continue
            policies = self.env["gt.invoice.sequence.policy"].search([
                ("active", "=", True), ("company_id", "=", move.company_id.id),
                ("journal_id", "=", move.journal_id.id), ("move_type", "=", move.move_type),
                ("date_from", "<=", move.date), "|", ("date_to", "=", False), ("date_to", ">=", move.date),
            ], limit=2)
            if not policies:
                move.gt_status = "incomplete"
                move.gt_message = _("No applicable policy. Standard Odoo numbering applies.")
            elif len(policies) > 1:
                move.gt_status = "conflict"
                move.gt_message = _("Resolve overlapping journal policies.")
            else:
                move.gt_policy_id = policies
                move.gt_branch = policies.branch_code
                move.gt_status, move.gt_message, move.gt_period, move.gt_estimate = policies._review(move.date)
