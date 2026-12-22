from odoo import _, fields, models
from odoo.exceptions import ValidationError


class AccountJournal(models.Model):
    _inherit = "account.journal"

    gt_policy_ids = fields.One2many(
        "gt.invoice.sequence.policy", "journal_id", string="Invoice Sequence Policies",
        groups="account.group_account_invoice", readonly=True,
    )

    def write(self, vals):
        keys = {"refund_sequence", "sequence_override_regex", "is_self_billing", "type", "company_id", "active"}
        if keys & vals.keys():
            self.env["gt.sequence.fence"]._touch([f"config/{c.id}" for c in self.company_id])
            for journal in self:
                if (any(journal._fields[k].convert_to_write(journal[k], journal) != vals[k]
                        for k in keys & vals.keys())
                        and self.env["gt.invoice.sequence.policy"].sudo().with_context(active_test=False).search_count(
                            [("journal_id", "=", journal.id), ("activated", "=", True)], limit=1)):
                    raise ValidationError(_("This change would invalidate the journal's managed numbering history."))
        return super().write(vals)


class Company(models.Model):
    _inherit = "res.company"

    def write(self, vals):
        keys = {"fiscalyear_last_day", "fiscalyear_last_month"} & vals.keys()
        if keys:
            self.env["gt.sequence.fence"]._touch([f"config/{c.id}" for c in self])
            for company in self:
                if (any(str(company[k]) != str(vals[k]) for k in keys)
                        and self.env["gt.invoice.sequence.policy"].sudo().with_context(active_test=False).search_count([
                            ("company_id", "=", company.id), ("reset", "=", "fiscal"), ("activated", "=", True)
                        ], limit=1)):
                    raise ValidationError(_("Changing the financial year would invalidate managed periods."))
        return super().write(vals)
