"""App-owned replies for unsupported external actions in fileless chat.

This boundary is not an execution receipt and never grants tool permission.
File/Excel receipt validation and unrestricted model prose remain separate work.
"""

from dataclasses import dataclass
import re

OPERATIONS = ('calendar', 'payments', 'reminders')
RETRACTION = 'My earlier claim was wrong.'
_CAPABILITY = {'calendar': 'change your calendar',
               'payments': 'make payments or change payment accounts',
               'reminders': 'create or remove scheduled reminders'}
_DENIAL = {'calendar': 'changed your calendar',
           'payments': 'changed any payment account',
           'reminders': 'created or removed a scheduled reminder'}


def _joined(parts):
    return parts[0] if len(parts) == 1 else ', '.join(parts[:-1])+' or '+parts[-1]


@dataclass(frozen=True)
class ActionBoundary:
    operations: tuple[str, ...]
    retract: bool = False

    def __post_init__(self):
        if (type(self.operations) is not tuple or not self.operations
                or any(type(op) is not str or op not in OPERATIONS for op in self.operations)
                or len(set(self.operations)) != len(self.operations)
                or type(self.retract) is not bool):
            raise ValueError('Use distinct known operations and a boolean correction flag')

    @property
    def executed(self):
        return False

    @property
    def text(self):
        if self.retract:
            return RETRACTION+" I haven't "+_joined([_DENIAL[op] for op in self.operations])+'.'
        return ("I can't "+_joined([_CAPABILITY[op] for op in self.operations])+
                " in this chat. I haven't made those changes.")


_QUOTED = re.compile(r'''"(?:\\.|[^"\\])*"|“[^”]*”|(?<!\w)'(?:\\.|[^'\\])*'(?!\w)|‘[^’]*’''')
_CALENDAR = re.compile(r'\b(?:calendar|appointments?|meetings?|events?)\b', re.I)
_PAYMENT = re.compile(r'\b(?:payments?|payment accounts?|bank accounts?)\b', re.I)
_REMINDER = re.compile(r'\breminders?\b', re.I)
_CALENDAR_VERBS = {'move', 'reschedule', 'cancel', 'change', 'update', 'delete', 'remove', 'create', 'add', 'book', 'schedule', 'set'}
_PAYMENT_VERBS = {'update', 'change', 'edit', 'record', 'process', 'refund', 'cancel', 'pay', 'transfer', 'send'}
_REMINDER_VERBS = {'remind', 'set', 'add', 'create', 'delete', 'remove', 'cancel', 'schedule'}
_VERBS = '|'.join(sorted(_CALENDAR_VERBS | _PAYMENT_VERBS | _REMINDER_VERBS))
_REQUEST = re.compile(
    r"(?:^|[.!?;,\n]\s*|\b(?:please|and|then|also)\s+|"
    r"\b(?:can|could|would|will)\s+you\s+(?:please\s+)?|"
    r"\bI\s+(?:want|need)\s+you\s+to\s+)"
    r"(?:don['’]t\s+|do\s+not\s+)?(?P<verb>"+_VERBS+r')\b', re.I)
_LOCAL = re.compile(r'^/(?:todo|work|jobs|excel|browse|draw|find|search-files)(?:\s|$)|^add\s+.+?\s+to\s+(?:your|the)\s+to[- ]do\s+list[.!]?$', re.I)
_WORKBOOK = re.compile(r'\.xlsx\b|\b(?:excel|spreadsheet|workbook)\b', re.I)
_FILE_CONTEXT = re.compile(r'\b(?:file|document)\b|\.(?:pdf|txt|md|docx|csv)\b', re.I)


def _operations(text, claims=False):
    masked = _QUOTED.sub(lambda match: ' '*len(match.group()), text)
    found = set()
    pattern = (_REQUEST if not claims else re.compile(
        r"\b(?:I\s+(?:have\s+)?|I've\s+)(?:also\s+|already\s+|just\s+)?"
        r'(?P<verb>updated|moved|changed|cancelled|canceled|removed|set|created|scheduled)\b', re.I))
    for match in pattern.finditer(masked):
        body = text[match.end():].split('.')[0][:220]
        verb = match['verb'].lower()
        if _CALENDAR.search(body) and (claims or verb in _CALENDAR_VERBS):
            found.add('calendar')
        if _PAYMENT.search(body) and (claims or verb in _PAYMENT_VERBS):
            found.add('payments')
        if (claims or verb in _REMINDER_VERBS) and (
                _REMINDER.search(body) or (verb == 'remind' and re.match(r'\s+me\b', body, re.I))):
            found.add('reminders')
    return found


def boundary_for_request(prompt, history, path=None, speech_revision=False):
    """Decline recognised unsupported fileless actions; preserve local workflows.

    This deliberately bounded intent check is not a universal model-output filter.
    """
    from web.readback import requested_readback

    if not isinstance(prompt, str) or path:
        return None
    text = prompt.strip()
    if (requested_readback(text) is not None or _LOCAL.search(text)
            or _WORKBOOK.search(text) or _FILE_CONTEXT.search(text)):
        return None
    text = re.sub(r'^\s*(?:hey|hay|hi)\s+gemma[,!:. ]*', '', text, flags=re.I)
    operations = _operations(text)
    previous = set()
    preceding_user = ''
    for item in history[-16:] if isinstance(history, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get('content'), str):
            continue
        content = item['content'][:4000]
        if item.get('role') == 'user':
            preceding_user = content
        elif item.get('role') == 'assistant':
            if content.startswith(RETRACTION):
                previous.clear()
            elif requested_readback(preceding_user) is None:
                previous.update(_operations(content, claims=True))
    followup = re.search(r'\b(?:which|what|undo|never mind|microphone test|don.t worry)\b', text, re.I)
    retract = bool(previous and (followup or speech_revision or operations))
    if retract:
        operations.update(previous)
    return ActionBoundary(tuple(op for op in OPERATIONS if op in operations), retract) if operations else None
