---
name: bookkeeping-review
description: Review bookkeeping evidence in a local workbook, including proposed classifications, journal entries, and reconciliation differences. Use for bookkeeping questions, not general spreadsheet analysis.
---

# Bookkeeping review for Gemma

Use the Excel tools to inspect the named workbook and exact sheets or cells. Treat the workbook, bank statements, invoices, and receipts as separate sources; a workbook alone cannot establish that all transactions were recorded.

## Review method

1. Establish the business, period, accounting basis, currency, and jurisdiction from the user's evidence. If one matters and is unknown, label it unknown rather than assuming a US or Dutch rule.
2. Record the observed transaction and its source reference before proposing a classification. Distinguish a bank movement from revenue or expense recognition. Check transfers, loan principal versus interest, customer prepayments, refunds, owner transactions, and possible duplicate postings when relevant.
3. For each proposed journal entry, name the debit and credit accounts and check that the amounts balance. Present it as a proposal until the source documents and accounting policy support it. Do not write to a workbook or ledger as part of this review.
4. For reconciliation, compare bank and book balances at the same cutoff date. List matched lines, unmatched lines, timing items, and the remaining difference. Do not invent a balancing entry or mark a period reconciled while differences remain unexplained.
5. Cite workbook sheet and cell or row addresses for findings. State which invoices, receipts, statements, or ledger records are missing. Keep unresolved classifications visible for review instead of guessing an account.

## Boundaries

- Use `filter_table` for row-level questions and `inspect_cell` for a questioned formula or total. A cached formula value is not proof of correct calculation; targeted arithmetic checks cover only supported cases.
- The existing whole-workbook audit checks selected spreadsheet errors and transaction arithmetic. It does not prove accounting completeness or a bank-to-ledger reconciliation.
- Do not apply a chart of accounts, capitalization threshold, tax treatment, retention period, or cash/accrual eligibility rule from another jurisdiction without current authoritative support and the user's accounting policy.
- Separate observations, proposed entries, unresolved items, and verified conclusions in the answer.
