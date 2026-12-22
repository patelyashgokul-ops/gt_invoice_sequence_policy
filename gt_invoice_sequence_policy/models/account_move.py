import re

from odoo.exceptions import ValidationError
from odoo import _, api, fields, models

from .invoice_sequence_policy import DOCUMENTS, STATUS


_POSTING = object()
_ALLOCATING = object()
_NAMESPACE = re.compile(r"(?:(?P<branch>[A-Z]{1,12})/)?(?P<prefix>[A-Z]{1,12})/(?:(?P<period>[0-9]{4}|[0-9]{2}-[0-9]{2})/)?[0-9]+")

PREVIEW = {"compute": "_compute_gt_preview", "groups": "account.group_account_invoice"}


class AccountMove(models.Model):
    _inherit = "account.move"

    _gt_series_idx = models.Index("(company_id, sequence_prefix, sequence_number DESC) WHERE name NOT IN ('', '/')")
    gt_applied_id = fields.Many2one("gt.invoice.sequence.policy", readonly=True, copy=False,
                                    ondelete="restrict", index="btree_not_null", string="Applied Policy")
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
            if move.gt_applied_id:
                move.gt_policy_id = move.gt_applied_id
                move.gt_message = _("Reposting retains the existing reference.")
                continue
            try:
                managed = self.env["gt.invoice.sequence.policy"]._resolve(move)
            except ValidationError as exc:
                move.gt_status, move.gt_message = "conflict", str(exc)
                continue
            policies = managed.with_env(self.env) or self.env["gt.invoice.sequence.policy"].search([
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
                if not managed:
                    move.gt_message = _("Policy not activated. %s", move.gt_message)
                else:
                    move.gt_message = _("Managed period. %s", move.gt_message)

    def _gt_lock_streams(self):
        self.env["gt.sequence.fence"]._touch({
            f"j/{m.journal_id.id}/{m.move_type}" for m in self if m.move_type in dict(DOCUMENTS)
        })

    def _sequence_matches_date(self):
        if (self.company_id and self.company_id != self.env.company and self.move_type in dict(DOCUMENTS)
                and self.env["gt.invoice.sequence.policy"]._resolve(self)):
            return super(AccountMove, self.with_company(self.company_id))._sequence_matches_date()
        return super()._sequence_matches_date()

    def _gt_reserved(self, name):
        """Also protect native assignments and manual names from unrelated journals."""
        match = _NAMESPACE.fullmatch(name or "")
        if not match:
            return False
        branch, prefix, period = match.groups()
        self.env["gt.sequence.fence"]._touch([f"n/{self.company_id.id}/{branch or ''}/{prefix}"])
        domain = [("company_id", "=", self.company_id.id), ("activated", "=", True),
                  ("branch_code", "=", branch or False), ("prefix", "=", prefix)]
        if not period:
            domain.append(("reset", "=", "never"))
        elif "-" in period:
            domain.append(("reset", "=", "fiscal"))
        else:
            resets = ["year"]
            if (self.company_id.fiscalyear_last_month, self.company_id.fiscalyear_last_day) == ("12", 31):
                resets.append("fiscal")
            domain.append(("reset", "in", resets))
        if period and "-" not in period:
            year = int(period)
            if year == 0:
                return False
            domain.extend([("date_from", "<=", f"{year:04}-12-31"),
                           "|", ("date_to", "=", False), ("date_to", ">=", f"{year:04}-01-01")])
        elif period:
            # Native two-digit ranges repeat every century.
            start, end = map(int, period.split("-"))
            if end != (start + 1) % 100:
                return False
            year = self.date.year - (self.date.year - start) % 100
            if year < self.date.year - 50:
                year += 100
            bounds = self.company_id.compute_fiscalyear_dates(fields.Date.to_date(f"{year:04}-12-31"))
            domain.extend([("date_from", "<=", bounds["date_to"]),
                           "|", ("date_to", "=", False), ("date_to", ">=", bounds["date_from"])])
        return self.env["gt.invoice.sequence.policy"].sudo().with_context(active_test=False).search_count(
            domain, limit=1)

    def _get_next_sequence_format(self):
        if self.env.context.get("_gt_allocator") is _ALLOCATING:
            fmt, values = self._get_sequence_format_param(self.env.context["_gt_candidate"])
            values["seq"] -= 1
            return fmt, values
        return super()._get_next_sequence_format()

    def _set_next_sequence(self):
        self.ensure_one()
        self._gt_lock_streams()
        policy = self.env["gt.invoice.sequence.policy"]._resolve(self)
        if not policy:
            result = super()._set_next_sequence()
            if self._gt_reserved(self.name):
                raise ValidationError(_("This series is protected. Choose a different journal prefix."))
            return result
        if self.state != "posted" or self.gt_applied_id:
            raise ValidationError(_("Only a first posting can allocate a managed reference."))
        policy._serialize_post()
        if policy._overlap():
            raise ValidationError(_("Resolve overlapping numbering policies before posting."))
        status, message, _period, candidate = policy._review(self.date)
        if status not in ("ready", "warning"):
            raise ValidationError(message)
        if status == "warning":
            stem = candidate.rsplit("/", 1)[0] + "/"
            previous = self.with_company(self.company_id)._get_last_sequence(relaxed=True, with_prefix=stem)
            if not previous or int(previous[len(stem):]) + 1 != int(candidate[len(stem):]):
                raise ValidationError(_("Native history differs from the managed series. Review the journal."))
        move = self.with_company(self.company_id).with_context(_gt_allocator=_ALLOCATING, _gt_candidate=candidate)
        super(AccountMove, move)._set_next_sequence()
        if self.name != candidate or not move._sequence_matches_date():
            raise ValidationError(_("Unexpected accounting sequence. Check the series and retry posting."))
        super(AccountMove, self).write({"gt_applied_id": policy.id})
        self.flush_recordset(["sequence_prefix", "sequence_number", "name", "date"])

    def _post(self, soft=True):
        # Only the native posted transition has a final date. Deferred moves stay drafts.
        posted = super(AccountMove, self.with_context(_gt_posting=_POSTING))._post(soft=soft)
        return posted.with_env(self.env)

    @api.model_create_multi
    def create(self, vals_list):
        if any(v.get("gt_applied_id") for v in vals_list):
            raise ValidationError(_("The applied policy is assigned by posting."))
        moves = super().create([dict(v, gt_applied_id=False) for v in vals_list])
        for move in moves:
            if (move.name and move.name != "/") or move.state == "posted":
                move._gt_check_manual()
        return moves

    def _gt_check_manual(self):
        self._gt_lock_streams()
        if self._gt_reserved(self.name) or self.env["gt.invoice.sequence.policy"]._resolve(self):
            raise ValidationError(_("Clear the manual number and use standard posting for managed documents."))

    def write(self, vals):
        if "gt_applied_id" in vals:
            raise ValidationError(_("The applied policy cannot be changed."))
        if self.env.context.get("_gt_allocator") is _ALLOCATING:
            return super().write(vals)
        identity = {"company_id", "journal_id", "move_type", "date", "name", "posted_before"} & vals.keys()
        posting = vals.get("state") == "posted"
        if posting:
            self._gt_lock_streams()
            # Acquire namespace keys in stable order before a mixed-journal batch.
            if len(self) > 1:
                policies = [self.env["gt.invoice.sequence.policy"]._resolve(m) for m in self]
                self.env["gt.sequence.fence"]._touch({
                    f"n/{p.company_id.id}/{p.branch_code or ''}/{p.prefix}" for p in policies if p
                })
        if {"sequence_prefix", "sequence_number"} & vals.keys():
            for move in self:
                if move.gt_applied_id or move._gt_reserved(move.name):
                    raise ValidationError(_("The sequence is derived from the accounting reference."))
        if "invoice_date" in vals:
            for move in self.filtered("gt_applied_id"):
                if fields.Date.to_date(vals["invoice_date"]) != move.invoice_date:
                    raise ValidationError(_("Preserve the invoice date of a managed reference."))
        retained = set()
        for move in self if identity or posting else ():
            if identity and not posting and not move.gt_applied_id and move.name and move.name != "/" and move._gt_reserved(move.name):
                if any(move._fields[k].convert_to_write(move[k], move) != vals[k] for k in identity):
                    raise ValidationError(_("Preserve existing references in managed series."))
            if move.gt_applied_id:
                if any(move._fields[k].convert_to_write(move[k], move) != vals[k] for k in identity):
                    raise ValidationError(_("Managed references and their accounting dates must be retained."))
            if posting:
                if move.posted_before and move.name and move.name != "/":
                    retained.add(move.id)
                policy = self.env["gt.invoice.sequence.policy"]._resolve(move)
                if policy and (self.env.context.get("_gt_posting") is not _POSTING
                               or (move.name and move.name != "/" and not move.gt_applied_id and not move.posted_before)):
                    raise ValidationError(_("Use standard posting without a manual invoice number."))
        result = super().write(vals)
        for move in self if identity or posting else ():
            if posting and move.move_type in dict(DOCUMENTS):
                name = move.name  # force native computation before leaving the posting transition
                policy = self.env["gt.invoice.sequence.policy"]._resolve(move)
                if policy and (self.env.context.get("_gt_posting") is not _POSTING or not name or name == "/"
                               or (move.gt_applied_id != policy and move.id not in retained)):
                    raise ValidationError(_("Managed posting did not produce a valid reference."))
            elif identity and move.name and move.name != "/" and not move.gt_applied_id:
                move._gt_check_manual()
        return result

    @api.ondelete(at_uninstall=False)
    def _gt_keep_reference(self):
        if any(m.gt_applied_id or m._gt_reserved(m.name) for m in self):
            raise ValidationError(_("Cancel managed documents to preserve their references."))
