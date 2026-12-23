"""Conservative English completion-claim checks for read-only model prose.

Verified tool paths render their own receipts and do not use this function.
This lexical boundary is deliberately not a universal semantic verifier.
"""

import re

UNVERIFIED = ("I can't confirm that any external change was made. "
              "This reply has no verified execution receipt; inspect any saved outputs before retrying.")
_ACTIONS = (r'saved|updated|edited|modified|changed|moved|rescheduled|cancelled|canceled|'
            r'removed|deleted|created|scheduled|booked|set|sent|emailed|paid|transferred|'
            r'refunded|processed|installed|executed|ran|tested|deployed|pushed|committed|'
            r'uploaded|downloaded|written|wrote|completed|finished|done|fixed|repaired')
_CLAIM = re.compile(
    r"\b(?:I|we)(?:['’]ve|\s+(?:have|had))?\s+"
    r'(?:(?:also|already|just|successfully|now)\s+)*(?:'+_ACTIONS+r')\b|'
    r"\b(?:I|we)(?:['’]ve|\s+have)?\s+made\s+(?:the|those|these|your|all)\s+(?:changes|updates|edits|payments)\b|"
    r'\b(?:your|the|that)\s+(?:\w+[ -]){0,5}'
    r'(?:file|workbook|spreadsheet|appointment|meeting|reminder|payment|account|changes|tests)\s+'
    r'(?:has\s+been|have\s+been|was|were|is|are)\s+(?:successfully\s+)?(?:'+_ACTIONS+r')\b|'
    r'^\s*(?:done|all\s+(?:done|set)|completed|changes\s+saved)[.!\s]*$', re.I)


def checked_reply(text: str) -> str:
    """Never promote a detected model assurance into an execution receipt."""
    if type(text) is not str:
        raise ValueError('Model reply must be text')
    if _CLAIM.search(text):
        from web.execution_scope import current_execution
        execution = current_execution()
        if not execution.started:
            execution.status = 'unverified'
        return UNVERIFIED
    return text
