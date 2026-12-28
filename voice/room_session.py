"""Unwired room-session prototype. No microphone, model, tools or persistence.

A single coordinator must tick, honour request identity and cancel invalid work.
Directed/follow-up labels are supplied by replay fixtures; this is not a speech
classifier or proof that real room listening is ready to enable.
"""

from collections import deque
from dataclasses import dataclass
import math
import time


@dataclass(frozen=True)
class AudioCommit:
    timestamp: float
    sequence: int
    text: str


@dataclass(frozen=True)
class Invitation:
    token: object
    command: str
    context: tuple[str, ...]
    context_truncated: bool
    committed: tuple[AudioCommit, ...] = ()


class RoomSession:
    TTL = 60
    FOLLOWUP = 15
    MAX_ENTRIES = 64
    MAX_CHARACTERS = 8000

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self._last = None
        self._reset('off')

    def _reset(self, mode):
        self.mode = mode
        self._entries = deque()
        self._committed = deque()
        self._next_chunk = 0
        self._characters = 0
        self._token = None
        self._request_until = self._followup_until = 0
        self._truncated = False
        self._last = None

    def _now(self):
        try:
            now = self.clock()
        except Exception:
            self._reset('off')
            raise ValueError('Clock unavailable; room state cleared') from None
        if (type(now) not in (int, float) or not 0 <= now <= 1e15
                or not math.isfinite(now) or (self._last is not None and now < self._last)):
            self._reset('off')
            raise ValueError('Invalid/backwards clock; room state cleared')
        self._last = now
        while self._entries and now-self._entries[0][0] >= self.TTL:
            self._characters -= len(self._entries.popleft()[1])
        while self._committed and now-self._committed[0].timestamp >= self.TTL:
            self._characters -= len(self._committed.popleft().text)
        if self._token is not None and now >= self._request_until:
            self._token = None
            self.mode = 'listening'
        return now

    def start(self, *, consent=False):
        if consent is not True:
            raise ValueError('Explicit room-session consent required')
        self._now()
        self._reset('listening')

    def status(self):
        self._now()
        return dict(mode=self.mode, entries=len(self._entries),
                    committed_chunks=len(self._committed),
                    characters=self._characters, context_truncated=self._truncated,
                    active_request=self._token is not None)

    def context(self):
        self._now()
        return tuple(text for _, text in self._entries)

    def committed_audio(self):
        """Only publication receipts; generated text is not spoken history."""
        self._now()
        return tuple(self._committed)

    def _bound_history(self):
        while (len(self._entries)+len(self._committed) > self.MAX_ENTRIES
               or self._characters > self.MAX_CHARACTERS):
            if self._entries and (not self._committed
                    or self._entries[0][0] <= self._committed[0].timestamp):
                text = self._entries.popleft()[1]
            else:
                text = self._committed.popleft().text
            self._characters -= len(text)
            self._truncated = True

    def commit_audio(self, token, sequence, text):
        """Future coordinator calls only after actual ordered publication."""
        if (type(sequence) is not int or sequence < 0 or type(text) is not str
                or not text.strip() or len(text) > 1000):
            raise ValueError('Bounded publication text and exact chunk sequence required')
        now = self._now()
        if (self.mode != 'speaking' or token is not self._token
                or sequence != self._next_chunk):
            return False
        self._committed.append(AudioCommit(now, sequence, text))
        self._characters += len(text)
        self._next_chunk += 1
        self._bound_history()
        return True

    def receive(self, text, *, directed=False, followup=False, quoted=False,
                own_voice=False, overlap=False):
        if (type(text) is not str or not text.strip() or len(text) > 1000
                or any(type(v) is not bool for v in
                       (directed, followup, quoted, own_voice, overlap))
                or (directed and followup)):
            raise ValueError('Bounded text and exact, unambiguous replay labels required')
        now = self._now()
        if self.mode != 'listening' or quoted or own_voice or overlap:
            return None
        self._entries.append((now, text))
        self._characters += len(text)
        self._bound_history()
        if not (directed or (followup and now < self._followup_until)):
            return None
        self.mode = 'responding'
        self._token = object()
        self._next_chunk = 0
        self._request_until = now+self.TTL
        return Invitation(self._token, text, self.context(), self._truncated,
                          self.committed_audio())

    def accepts(self, token):
        self._now()
        return token is not None and token is self._token

    def finish_text(self, token, *, speaking=False):
        if type(speaking) is not bool:
            raise ValueError('Exact playback flag required')
        now = self._now()
        if self.mode != 'responding' or token is not self._token:
            return False
        self.mode = 'speaking' if speaking else 'listening'
        if not speaking:
            self._token = None
            self._followup_until = now+self.FOLLOWUP
        return True

    def finish_audio(self, token):
        now = self._now()
        if self.mode != 'speaking' or token is not self._token:
            return False
        self._token = None
        self.mode = 'listening'
        self._followup_until = now+self.FOLLOWUP
        return True

    def interrupt(self):
        # Explicit Stop/mute must work even when clock sampling is unavailable.
        action = dict(cancel_reply=self.mode == 'responding',
                      cancel_speech=self.mode == 'speaking')
        self._token = None
        self._request_until = self._followup_until = 0
        if self.mode not in ('off', 'muted'):
            self.mode = 'listening'
        return action

    def mute(self):
        action = self.interrupt()
        self._reset('muted')
        return action

    def close(self):
        action = self.interrupt()
        self._reset('off')
        return action

    def tick(self):
        """The future coordinator must tick and cancel work whose token expires."""
        return self.status()
