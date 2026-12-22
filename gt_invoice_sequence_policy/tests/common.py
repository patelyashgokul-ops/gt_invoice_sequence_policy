from datetime import date

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests.common import new_test_user


class PolicyCase(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.sale = cls.company_data["default_journal_sale"]
        cls.purchase = cls.company_data["default_journal_purchase"]
        cls.other_sale = cls.sale.copy({"name": "Other Sales", "code": "OTHS"})
        cls.other_purchase = cls.purchase.copy({"name": "Other Bills", "code": "OTHB"})
        cls.Policy = cls.env["gt.invoice.sequence.policy"]
        cls.day = date(2026, 3, 1)

    @classmethod
    def policy_user(cls, group):
        return new_test_user(cls.env, login="gt159_" + group, groups=group,
                             company_id=cls.company.id, company_ids=[(6, 0, cls.company.ids)])

    def policy(self, **values):
        return self.Policy.create({
            "name": "Ahmedabad Sales", "journal_id": self.sale.id, "company_id": self.company.id,
            "prefix": "INV", "branch_code": "AHM", "date_from": date(2024, 1, 1),
            "move_type": "out_invoice", **values,
        })

    def invoice(self, kind="out_invoice", **values):
        return self._create_invoice(
            move_type=kind, partner_id=self.partner_a, invoice_date=self.day,
            invoice_line_ids=[self._prepare_invoice_line(name="Service", price_unit=100)],
            **values,
        )
