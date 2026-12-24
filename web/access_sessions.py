"""Owner-controlled sessions and serialised password checks for the local web app."""

from collections import deque
import secrets
import threading
import time

from flask.sessions import SecureCookieSessionInterface
from itsdangerous import BadSignature
from werkzeug.security import check_password_hash


class Sessions:
    """No elapsed-time lock; sign-out, server restart or capacity eviction revokes."""
    def __init__(self) -> None:
        self.active: dict[str, None]={}
        self.lock=threading.Lock()

    def issue(self) -> str:
        with self.lock:
            if len(self.active)>=64:self.active.pop(next(iter(self.active)))
            identity=secrets.token_urlsafe(32)
            self.active[identity]=None
            return identity

    def valid(self,identity: str | None) -> bool:
        with self.lock:
            return isinstance(identity,str) and identity in self.active

    def revoke(self,identity: str | None) -> None:
        with self.lock:
            if isinstance(identity,str):self.active.pop(identity,None)


class NoTimeoutCookieSession(SecureCookieSessionInterface):
    """Keep Flask's signature verification without its default 31-day age limit."""
    def open_session(self,app,request):
        serializer=self.get_signing_serializer(app)
        if serializer is None:return None
        value=request.cookies.get(self.get_cookie_name(app))
        if not value:return self.session_class()
        try:return self.session_class(serializer.loads(value))
        except BadSignature:return self.session_class()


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
