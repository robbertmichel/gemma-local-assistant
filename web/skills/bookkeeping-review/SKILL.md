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

## Structured facts before conclusions

- Before classifying or reconciling, identify the supported party, amount, currency, date/period and source row/document. Keep unknown fields unknown; missing evidence is not a zero balance. Preserve the observed wording separately from proposed interpretation.
- Keep rejected alternatives and negation attached to their source. “Paid 17, not 70” supplies one asserted amount and one rejected alternative; it does not establish two payments. Do not silently drop “not”, reverse a sign or treat two mentioned amounts as two transactions.
- An entity extractor such as GLiNER can propose labelled spans; it is not an arithmetic checker, proof of a relationship or permission to write. Require source references and exact text/positions for extracted facts when supplied. A confidence score cannot establish that an invoice was paid, that a transaction belongs to a period or that a reminder exists.
- Derive conclusions only from supported relationships and independently checked arithmetic. If a necessary relationship is ambiguous, keep the alternatives visible and ask a focused question. Do not use an extraction model to reconstruct words absent from a transcript.

## Mandatory validation and repair

- Before accepting a result, check the relevant source rows and documents, period/cutoff, currency, amount types, missing values, signs, duplicates and formula inputs. Independently recompute supported totals and debit/credit equality with deterministic tools; tool success or a cached total alone is insufficient. Report the exact checks performed and what remains unverified. Keep source records intact.
- If a check fails, identify expected versus actual behaviour with sheet/cell/row or document references, propose the smallest correction, and validate it against the original evidence and relevant neighbouring totals. Allow at most three proposals per bounded task unless the owner sets another limit. Preserve attempts and stop at the limit with unresolved differences visible; never manufacture a balancing entry or mark an unverified result reconciled.
- Validation is mandatory; a repair cycle is required when validation fails, not when checks already pass. Use reproducible source-based checks rather than claiming tests were executed without tools. Treat missing evidence or unavailable tools as an explicit incomplete check. Proposals remain read-only: do not write corrections to a workbook or ledger without separate authorisation.

## Boundaries

- Use `filter_table` for row-level questions and `inspect_cell` for a questioned formula or total. A cached formula value is not proof of correct calculation; targeted arithmetic checks cover only supported cases.
- The existing whole-workbook audit checks selected spreadsheet errors and transaction arithmetic. It does not prove accounting completeness or a bank-to-ledger reconciliation.
- Do not apply a chart of accounts, capitalization threshold, tax treatment, retention period, or cash/accrual eligibility rule from another jurisdiction without current authoritative support and the user's accounting policy.
- Separate observations, proposed entries, unresolved items, and verified conclusions in the answer.
