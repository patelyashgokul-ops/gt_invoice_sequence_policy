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

**Validate, then Activate** as an accounting manager. Validation alone leaves native posting unchanged. A policy must pass history checks again at activation. Activated policies control the final reference on first posting. The estimate can change before posting. No number is reserved. Two drafts can show the same estimate. Reload to see changes made by another user. History checks use saved references including cancelled and draft entries retaining names. They cannot recover references erased before installation. Different series in the same native journal stream and period require review. A shared prefix with the same period in a different journal of this company also blocks continuation.

## Retirement and corrections

An unused active policy can return to draft. After posting, keep its reference, date and journal intact. Use a reversal for corrections. Cancellation and reset retain the number. A managed reference cannot be erased or reassigned. Archive / Retire keeps historical coverage through the configured inclusive end date. For an open-ended policy it uses today or the latest managed date, whichever is later. For a future unused policy, return to draft first. Create a successor starting the next day. A gap after management starts blocks new posting. Choose a period boundary when changing prefixes. Retired coverage still applies to backdated moves.

For a conflict, check existing names including cancelled moves, the journal category and prefixes in other journals. Use separate credit note sequences. Keep the company year end and journal configuration stable. An installed override of the accounting numbering methods requires a compatibility review. Native locks, secure entries and permissions still apply. Invoicing users can read policies in selected companies. No guarantee of statutory compliance or gap-free numbering is made.

## Operations

The standard move name remains authoritative. The add-on passes a checked format to the native locked increment and records the applied policy on the move. Concurrent transactions may require Odoo's normal request retry. Custom integrations that manage their own database cursors must retry the entire transaction after a serialization failure. Never reuse an estimate as a manual reference.

## Tests

From the project root, run the following with a fresh disposable database created by the local test harness. The first command installs the module. The second includes native regression tests on installed modules.

```powershell
.venv/Scripts/python .test/gt159/db.py
$db = Get-Content .test/gt159/db.txt
$odoo = @("odoo-20.0/odoo-bin", "-c", "odoo-20.0/odoo.conf", "-d", $db, "--max-cron-threads=0", "--stop-after-init", "--http-interface=127.0.0.1", "--http-port=25180")
.venv/Scripts/python @odoo -i gt_invoice_sequence_policy
.venv/Scripts/python @odoo "--test-tags=/gt_invoice_sequence_policy:TestSecurity,/gt_invoice_sequence_policy:TestPreview,/gt_invoice_sequence_policy:TestPolicy,/gt_invoice_sequence_policy:TestPeriods,/gt_invoice_sequence_policy:TestConflicts,/account:TestSequenceMixin.test_journal_sequence,/account:TestSequenceMixin.test_sequence_staggered_year,/account:TestSequenceMixin.test_sequence_draft_change_date,/gt_invoice_sequence_policy:TestManaged,/account:TestAccountMoveDateAlgorithm.test_out_invoice_date_with_lock_date,/account:TestSequenceMixin.test_journal_sequence_multiple_type,/account:TestSequenceMixin.test_sequence_change_date"
```

The optional harness and evidence live outside the add-on in the development project's .test/gt159 and .test/gt159p2 directories. For a standalone checkout supply your own new database and adjust paths.
