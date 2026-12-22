# Invoice Sequence Policy by Journal

Golok Technology · Odoo 20 Community · OPL-1 · patelyash.gokul@gmail.com

## Quick start

Keep sales and purchase journals distinguishable when branches issue documents in parallel. Policies assign the internal accounting move number. Enter the supplier's own bill number in the usual **Bill Reference** field. It remains separate.

1. Place `gt_invoice_sequence_policy` on the server addons path, restart Odoo 20 Community, update the Apps list, clear the Apps filter and install Invoice Sequence Policy by Journal. It requires Invoicing (`account`).
2. As an accounting manager open Invoicing → Configuration → Invoice Sequence Policies. The Invoice Sequence Policy tab on the journal also lists its rules.
3. Choose the document company, journal and category. Configure customer invoices, customer credit notes, vendor bills and vendor credit notes separately.
4. Enter the effective date, branch, document prefix, reset method, padding and start number.
5. Click **Validate**. Compare the estimate at the start date with the last retained reference.
6. Click **Activate** after resolving conflicts. Repeat for each company and journal.
7. As an invoicing user, create a draft in that journal.
8. Check Sequence Preview for the policy, branch, period and estimate.
9. Post through the usual invoice or bill action.
10. Check the final reference at the top of the posted document.

For a March close and four digits starting at 1, Ahmedabad Sales can issue AHM/INV/26-27/0001 on 31 March 2027 and AHM/INV/27-28/0001 on 1 April. Surat Sales can issue SRT/INV/27-28/0001 independently. Give Ahmedabad credits a separate prefix such as CN. Continuous numbering omits the period and continues across year ends.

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

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Missing preview | Match the selected company, journal, category and accounting date to the effective dates and policy state. Look for archived coverage. |
| Shared series | Compare branch, prefix and period across journals. Change the unused draft or choose a new series at a period boundary. Preserve existing invoices. |
| Unexpected year | Check the accounting date and company year end. A March close puts January through March in the year that began last April. |
| Different final number | Another posting can advance the series. Also check the final accounting date. |
| Cannot continue | Compare width, separators, category and retained numbers with the native format. Use 1 for automatic continuation. Investigate conflicting history before activation. |
| Unexpected credit series | Check the journal's dedicated credit note sequence and the separate refund policy. |
| Older period blocked | Review native lock dates with your accountant. Use a permitted date with policy coverage. |
| Cannot edit | Only managers edit drafts. Return an unused policy to draft or retire a used policy and configure its successor. |
| Localization rejected | Ask your implementer to review local numbering rules and journal overrides in staging. Leave incompatible journals unmanaged. |
| Another numbering extension | Inventory installed modules that change sequence allocation. Test together on a copy before activation. Keep other extensions installed until the implementer reviews dependencies. |

## Upgrade and removal

Back up the database and filestore. Test the upgrade on a copy first. Replace the module, restart, upgrade it in Apps and compare active and retired periods, existing references and a new draft against your records. Verify a sample posting before reopening access.

Uninstalling removes policy configuration, audit history, move links and enforcement. Existing accounting names remain. Native numbering resumes and may interpret the series differently. Stop posting, retain an export of settings and history, and test the next invoice and refund in each journal on a copy before switching. Reinstallation starts without policies. Recreate and validate coverage against retained names before resuming managed posting. Restore the backup if audit links must be preserved.

## Support

Email patelyash.gokul@gmail.com with your Odoo build, module version, localization, category, reset method, fiscal year end, anonymized sample format, steps and exact sanitized error. Keep credentials, databases and private accounting information out of support emails.
