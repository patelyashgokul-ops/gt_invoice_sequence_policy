# Invoice Sequence Policy by Journal

Golok Technology · Odoo 20 Community · OPL-1 · patelyash.gokul@gmail.com

## Using a policy

In Invoicing → Configuration → Invoice Sequence Policies, create a draft for one company, journal and document category. Use a sales journal for customer documents and a purchase journal for vendor documents. The branch code is a label for that journal's series. Select the exact company of the accounting move, including for a branch. Parent journals shared across companies are excluded.

Enter an optional branch code and a required prefix using 1–12 uppercase ASCII letters per component. Dates are inclusive. Padding is a minimum width from 1 to 9. Numbers grow past the padding, up to Odoo's nine-digit split limit. A new series starts at the configured positive integer. For existing history use 1 for automatic continuation or the exact next value. Other start values on a used series block validation.

| Reset | Example | Period |
| --- | --- | --- |
| Calendar | AHM/INV/2026/0001 | January through December |
| Company financial year | SRT/CN/26-27/0001 | April 2026 through March 2027 for a March 31 close |
| Company financial year | BILL/2026/00001 | December 31 close |
| Continuous | INV/000001 | All accounting dates |

Odoo 20 compares year widths in its fiscal range parser. The mixed-width 2026-27 fails native validation. This module uses the native short range and checks every estimate with Odoo. Some ranges such as 10-11 resemble months and are rejected. Separate credit note numbering must be enabled. Self-billing and journal regex overrides are unsupported.

## Reading the check

Validation checks configuration and history at the effective start. A warning indicates continuation. Review the estimate again on the actual draft, where the accounting date determines the period. The invoice date is the commercial document date. Odoo can select a different accounting date, for example after a lock date. A change of accounting date or journal recomputes the estimate.

Estimated next number. Final number is assigned when the invoice is posted.

**Phase 1 leaves standard posting in control.** The proposed number may differ from the posted number. No number is reserved. Two drafts can show the same estimate. Reload to see changes made by another user. History checks use saved references including cancelled and draft entries retaining names. They cannot recover references erased before installation. Different series in the same native journal stream and period require review. A shared prefix with the same period in a different journal of this company also blocks continuation.

Accounting managers can validate drafts, return validated policies to draft and permanently archive unused policies. No policy can be activated or used for allocation in this version. Standard creation and last-edit metadata are retained. Invoicing users have read access in selected companies. No guarantee of statutory compliance or gap-free numbering is made.

## Tests

From the project root, run the following with a fresh disposable database created by the local test harness. The first command installs the module. The second includes native regression tests on installed modules.

```powershell
.venv/Scripts/python .test/gt159/db.py
$db = Get-Content .test/gt159/db.txt
$odoo = @("odoo-20.0/odoo-bin", "-c", "odoo-20.0/odoo.conf", "-d", $db, "--max-cron-threads=0", "--stop-after-init", "--http-interface=127.0.0.1", "--http-port=25180")
.venv/Scripts/python @odoo -i gt_invoice_sequence_policy
.venv/Scripts/python @odoo "--test-tags=/gt_invoice_sequence_policy:TestSecurity,/gt_invoice_sequence_policy:TestPreview,/gt_invoice_sequence_policy:TestPolicy,/gt_invoice_sequence_policy:TestPeriods,/gt_invoice_sequence_policy:TestConflicts,/account:TestSequenceMixin.test_journal_sequence,/account:TestSequenceMixin.test_sequence_staggered_year,/account:TestSequenceMixin.test_sequence_draft_change_date"
```

The optional harness and evidence live outside the add-on in the development project's .test/gt159 directory. For a standalone checkout supply your own new database and adjust paths.
