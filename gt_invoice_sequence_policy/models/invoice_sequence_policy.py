import re
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


DOCUMENTS = [
    ("out_invoice", "Customer Invoice"), ("out_refund", "Customer Credit Note"),
    ("in_invoice", "Vendor Bill"), ("in_refund", "Vendor Credit Note"),
]
STATUS = [
    ("ready", "Ready for Phase 2 integration"), ("warning", "Warning"),
    ("conflict", "Conflict"), ("incomplete", "Incomplete configuration"),
    ("unsupported", "Unsupported configuration"),
]


class InvoiceSequencePolicy(models.Model):
    _name = "gt.invoice.sequence.policy"
    _description = "Invoice Sequence Policy"
    _check_company_auto = True

    name = fields.Char(required=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    journal_id = fields.Many2one("account.journal", required=True, check_company=True,
                                 ondelete="restrict", index=True)
    move_type = fields.Selection(DOCUMENTS, required=True, string="Document Category")
    branch_code = fields.Char(help="Optional. Use up to 12 uppercase letters.")
    prefix = fields.Char(required=True, string="Document Prefix", help="Use 1 to 12 uppercase letters.")
    reset = fields.Selection([("year", "Calendar year (YYYY)"), ("fiscal", "Company financial year"),
                              ("never", "Continuous")], required=True, default="year", string="Reset Method")
    padding = fields.Integer(required=True, default=4)
    start_number = fields.Integer(required=True, default=1, help="For unused series only. Use 1 for automatic continuation.")
    date_from = fields.Date(required=True, default=fields.Date.context_today, string="Effective From")
    date_to = fields.Date(string="Effective Through")
    active = fields.Boolean(default=True, readonly=True)
    state = fields.Selection([("draft", "Draft"), ("validated", "Validated"), ("active", "Active"),
                              ("archived", "Archived")], default="draft", required=True, readonly=True)
    status = fields.Selection(STATUS, compute="_compute_status", search="_search_status")
    message = fields.Char(compute="_compute_status")
    estimate = fields.Char(compute="_compute_status", string="Estimate at Start Date")

    def _manager(self):
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(_("Only accounting managers can configure sequence policies."))
        self.check_access("write")

    @api.model_create_multi
    def create(self, vals_list):
        self._manager()
        for vals in vals_list:
            if vals.get("state", "draft") != "draft" or not vals.get("active", True):
                raise ValidationError(_("Create a draft policy first."))
            vals.update(state="draft", active=True)
        records = super().create(vals_list)
        records._check_configuration()
        return records

    def write(self, vals):
        self._manager()
        if {"state", "active"} & vals.keys() or any(p.state != "draft" for p in self):
            raise ValidationError(_("Only drafts can be edited. Use the policy actions to change state."))
        result = super().write(vals)
        self._check_configuration()
        return result

    def _transition(self, allowed, target):
        self._manager()
        if any(p.state not in allowed for p in self):
            raise ValidationError(_("This policy cannot change state."))
        if target != "archived":
            self._check_configuration()
        super().write({"state": target, "active": target != "archived"})
        return True

    def action_validate(self):
        self._manager()
        for policy in self:
            status, message, *_ = policy._review(policy.date_from)
            if status not in ("ready", "warning"):
                raise ValidationError(message)
        return self._transition(("draft",), "validated")

    def action_draft(self):
        return self._transition(("validated",), "draft")

    def action_archive(self):
        return self._transition(("draft", "validated"), "archived")

    def action_unarchive(self):
        self._manager()
        raise ValidationError(_("Archived policies are retained for audit. Create a new draft."))

    def _check_configuration(self):
        for policy in self:
            if policy.company_id not in self.env.companies:
                raise AccessError(_("Select an authorized accounting company."))
            if not (policy.name or "").strip() or not policy._valid_codes():
                raise ValidationError(_("Enter a name and use 1–12 uppercase letters for each code."))
            if not 1 <= policy.padding <= 9 or not 1 <= policy.start_number <= 999999999:
                raise ValidationError(_("Use padding from 1 to 9 and a positive start of at most nine digits."))
            if policy.date_to and policy.date_to < policy.date_from:
                raise ValidationError(_("The end date must be on or after the start date."))
            policy._format(policy.date_from, policy.start_number)
            if policy.date_to:
                policy._format(policy.date_to, policy.start_number)
            if policy._overlap():
                raise ValidationError(_("An overlapping policy uses this journal category or numbering namespace."))

    def _valid_codes(self):
        return bool(re.fullmatch("[A-Z]{1,12}", self.prefix or "") and
                    (not self.branch_code or re.fullmatch("[A-Z]{1,12}", self.branch_code)))

    def _overlap(self):
        domain = [("company_id", "=", self.company_id.id), ("active", "=", True),
                  ("id", "!=", self._origin.id or 0), ("date_from", "<=", self.date_to or date.max),
                  "|", ("date_to", "=", False), ("date_to", ">=", self.date_from)]
        same_scope = [("journal_id", "=", self.journal_id.id), ("move_type", "=", self.move_type)]
        resets = [self.reset]
        if self.reset != "never" and (self.company_id.fiscalyear_last_month, self.company_id.fiscalyear_last_day) == ("12", 31):
            resets = ["year", "fiscal"]
        namespace = [("branch_code", "=", self.branch_code or False), ("prefix", "=", self.prefix),
                     ("reset", "in", resets)]
        return any(self.search(domain + conditions, limit=1) for conditions in (same_scope, namespace))

    def _format(self, day, number):
        self.ensure_one()
        if not self._valid_codes() or not 1 <= self.padding <= 9:
            raise ValidationError(_("Use uppercase letters for codes and padding from 1 to 9."))
        journal = self.journal_id
        company = self.company_id
        expected = "sale" if self.move_type.startswith("out_") else "purchase"
        if journal.company_id != company or journal.type != expected or not journal.active:
            raise ValidationError(_("Select an active journal of the correct type in the same company."))
        if journal.sequence_override_regex or journal.is_self_billing or not journal.refund_sequence:
            raise ValidationError(_("Use separate credit note sequences without self-billing or a custom sequence regex."))
        if not 1 <= number <= 999999999:
            raise ValidationError(_("The native nine-digit sequence limit has been reached."))
        reset = self.reset
        period = ""
        first, last = date.min, date.max
        if reset == "fiscal":
            if not company.fiscalyear_last_month or not company.fiscalyear_last_day:
                raise ValidationError(_("Configure the company financial year first."))
            bounds = company.compute_fiscalyear_dates(day)
            first, last = bounds.get("date_from"), bounds.get("date_to")
            if not first or not last or not first <= day <= last:
                raise ValidationError(_("Cannot resolve the company financial year."))
            reset = "year" if first.year == last.year else "year_range"
            period = f"{first:%y}-{last:%y}"
        if reset == "year":
            first, last = date(day.year, 1, 1), date(day.year, 12, 31)
            period = str(day.year)
        stem = "/".join(filter(None, (self.branch_code, self.prefix, period))) + "/"
        name = stem + str(number).zfill(self.padding)
        probe = self.env["account.move"].with_company(company).new({
            "journal_id": journal.id, "date": day, "company_id": company.id,
            "move_type": self.move_type, "name": name,
        })
        fmt, parts = probe._get_sequence_format_param(name)
        if (probe._deduce_sequence_number_reset(name) != reset or parts["seq"] != number
                or fmt.format(**parts) != name or not probe._sequence_matches_date()):
            raise ValidationError(_("Odoo cannot parse this period safely. Choose calendar or continuous numbering."))
        return stem, period or _("Continuous"), first, last, name

    def _history(self, stem, first, last):
        # Aggregate inside PostgreSQL. Never return move IDs or names to the caller.
        self.check_access("read")
        if self.company_id not in self.env.companies:
            raise AccessError(_("Select the accounting company first."))
        # Use persisted history only. Flushing pending move computations can assign names.
        self.env.cr.execute("""
            SELECT max(sequence_number),
                   bool_or(journal_id <> %s OR move_type <> %s OR date NOT BETWEEN %s AND %s
                           OR sequence_prefix IS DISTINCT FROM %s OR sequence_number IS NULL
                           OR sequence_number < 1 OR name <> %s || lpad(sequence_number::text,
                               greatest(%s, length(sequence_number::text)), '0'))
              FROM account_move
             WHERE company_id = %s AND name IS NOT NULL AND name NOT IN ('', '/')
               AND (sequence_prefix = %s OR name ~ %s OR
                    (journal_id = %s AND date BETWEEN %s AND %s
                     AND (move_type IN ('out_refund','in_refund')) = %s))
        """, (self.journal_id.id, self.move_type, first, last, stem, stem, self.padding,
              self.company_id.id, stem, "^" + stem + "[0-9]+$", self.journal_id.id,
              first, last, self.move_type.endswith("_refund")))
        return self.env.cr.fetchone()

    def _review(self, day):
        self.ensure_one()
        self.check_access("read")
        if not all((day, self.company_id, self.journal_id, self.prefix, self.move_type,
                    self.date_from, self.reset, self.padding, self.start_number)):
            return "incomplete", _("Supply the accounting date, journal and policy details."), False, False
        try:
            stem, period, first, last, name = self._format(day, self.start_number)
            if self._overlap():
                return "conflict", _("Resolve overlapping policies first."), period, False
            high, incompatible = self._history(stem, first, last)
            if incompatible:
                return "conflict", _("Incompatible numbering history or shared series. Review the journal and prefix."), period, False
            if high:
                visible = self.env["account.move"].search([
                    ("company_id", "=", self.company_id.id), ("journal_id", "=", self.journal_id.id),
                    ("sequence_prefix", "=", stem), ("sequence_number", "=", high),
                ], limit=1)
                if not visible:
                    return "conflict", _("Ask an accounting manager to review restricted numbering history."), period, False
                if self.start_number != 1 and self.start_number != high + 1:
                    return "conflict", _("Use 1 for automatic continuation of the existing series."), period, False
                name = self._format(day, high + 1)[-1]
                return "warning", _("Existing series found. The estimate continues its highest retained number."), period, name
            return "ready", _("Unused series. Posting still uses standard Odoo numbering."), period, name
        except ValidationError as exc:
            return "unsupported", str(exc), False, False

    @api.depends("company_id", "journal_id", "move_type", "prefix", "branch_code", "reset",
                 "padding", "start_number", "date_from", "date_to", "state",
                 "journal_id.refund_sequence", "journal_id.sequence_override_regex",
                 "company_id.fiscalyear_last_day", "company_id.fiscalyear_last_month")
    def _compute_status(self):
        for policy in self:
            policy.status, policy.message, _, policy.estimate = policy._review(policy.date_from)

    def _search_status(self, operator, value):
        if operator != "in":
            return NotImplemented
        matched = []
        last = 0
        while batch := self.search([("id", ">", last)], order="id", limit=100):
            matched.extend(batch.filtered(lambda p: p.status in value).ids)
            last = batch[-1].id
        return [("id", "in", matched)]
