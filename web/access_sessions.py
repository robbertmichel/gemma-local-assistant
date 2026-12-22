"""Bounded owner sessions and serialised password checks for the local web app."""

from collections import deque
import secrets
import threading
import time

from werkzeug.security import check_password_hash


class Sessions:
    def __init__(self) -> None:
        self.active: dict[str,float]={}
        self.lock=threading.Lock()

    def issue(self,seconds: float) -> str:
        with self.lock:
            now=time.monotonic()
            self.active={key:end for key,end in self.active.items() if end>now}
            if len(self.active)>=64:self.active.pop(next(iter(self.active)))
            identity=secrets.token_urlsafe(32)
            self.active[identity]=now+seconds
            return identity

    def valid(self,identity: str | None) -> bool:
        with self.lock:
            if not isinstance(identity,str):return False
            end=self.active.get(identity,0)
            if end<=time.monotonic():
                self.active.pop(identity,None)
                return False
            return True

    def revoke(self,identity: str | None) -> None:
        with self.lock:
            if isinstance(identity,str):self.active.pop(identity,None)


class PasswordChecks:
    def __init__(self) -> None:
        self.failures: deque[float]=deque()
        self.lock=threading.Lock()

    def check(self,password: str,stored_hash: str) -> bool | None:
        """None means rate-limited; hash verification runs one at a time."""
        with self.lock:
            now=time.monotonic()
            while self.failures and self.failures[0]<=now-60:self.failures.popleft()
            if len(self.failures)>=5:return None
            try:valid=len(password)<=512 and check_password_hash(stored_hash,password)
            except ValueError:valid=False
            if valid:self.failures.clear()
            else:self.failures.append(now)
            return valid
