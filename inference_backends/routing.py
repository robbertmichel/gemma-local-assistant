"""Opt-in single-model task routing; no model-based intent classifier or replay."""

from contextlib import contextmanager
from contextvars import ContextVar
import re

from gemma_config import setting
from model_profiles import active_profile
from inference_backends import selection

_current=ContextVar('gemma_task_backend',default=None)
_WORK=re.compile(r'\b(?:files?|documents?|pdfs?|workbooks?|spreadsheets?|bookkeeping|accounting|accounts?|ledgers?|invoices?|reconcil\w*|csv|xlsx|docx|code|coding|programming|debug(?:ging)?|functions?|algorithms?|scripts?|refactor\w*|implement\w*|python|javascript|typescript|rust|sql)\b|\bc\+\+|\.(?:py|pyi|js|mjs|cjs|ts|tsx|jsx|rs|c|h|cpp|swift|json|ini|md|txt|pdf|xlsx|csv|docx)\b',re.I)
_FOLLOWUP=re.compile(
    r'^(?:(?:hey|hi|hay) gemma[,!]?\s+)?(?:please\s+)?(?:(?:can|could|would) you\s+)?'
    r'(?:and\b|also\b|then\b|try again\b|continue\b|(?:it|that|this) still\b|'
    r'that did not work\b|that didn[’\x27]t work\b|fix (?:it|that)\b|what about\b|'
    r'make (?:it|that)\b|do (?:it|that)\b|tell me more\b|explain (?:it|that)\b|'
    r'(?:ok(?:ay)?|confirmed|approved|why|how so)[.!?]*$)',re.I)
_LITERAL=re.compile(r'^(?:(?:hey|hi|hay) gemma[,!]?\s+)?(?:please\s+)?(?:say|repeat|read aloud)\b',re.I)


def current():
    return _current.get()


def decision(prompt='',path=None,history=(),*,work=False):
    configured=setting('chat','work_backend')
    if not configured:return None
    if path or work:return configured
    text=prompt.split('\n\nSpeech-recognition evidence for this request',1)[0].strip()
    if not _LITERAL.match(text) and _WORK.search(text):return configured
    if _FOLLOWUP.match(text):
        previous=next((m.get('content','') for m in reversed(history) if isinstance(m,dict) and m.get('role')=='user'), '')
        if isinstance(previous,str) and not _LITERAL.match(previous) and _WORK.search(previous):return configured
    return setting('chat','backend')


def resident(gemma):
    """Report an owned text-capable worker, without starting or switching it."""
    pid=gemma._managed_pid(vision=False)
    if pid:return {'pid':pid,'model':gemma.TARGET.name,'backend':'litert' if gemma.TARGET==selection.target() else 'llama','context':gemma.PROFILE.context}
    if setting('chat','work_backend')=='litert':
        pid=gemma._managed_pid(selection.target(),vision=False)
        if pid:return {'pid':pid,'model':selection.target().name,'backend':'litert','context':16384}
    return None


@contextmanager
def scope(prompt='',path=None,history=(),*,work=False,cancelled=None,attach_only=False):
    backend=decision(prompt,path,history,work=work)
    if backend is None:
        yield None;return
    import local_gemma as gemma
    with gemma.exclusive_model_runtime(cancelled=cancelled):
        if attach_only and (resident(gemma) is None or not gemma._healthy(cancelled=cancelled)):
            raise RuntimeError('Start helper_host.py first; no inactive model was loaded')
        profile=selection.profile(active_profile(),backend=backend)
        previous={name:getattr(gemma,name) for name in ('PROFILE','TARGET','DRAFT','MMPROJ')}
        token=_current.set(backend)
        gemma.PROFILE=profile;gemma.TARGET=profile.target
        gemma.DRAFT=profile.directory/profile.draft if profile.draft else None
        gemma.MMPROJ=profile.directory/profile.projector if profile.projector else None
        try:
            if attach_only:gemma.ensure_server(cancelled=cancelled)
            yield backend
        finally:
            for name,value in previous.items():setattr(gemma,name,value)
            _current.reset(token)


def message_task(messages):
    """Use user task text/images, never a generic system persona or tool output."""
    for index in range(len(messages)-1,-1,-1):
        message=messages[index]
        if not isinstance(message,dict) or message.get('role')!='user':continue
        content=message.get('content','');image=bool(message.get('images'))
        if isinstance(content,list):
            image=image or any(isinstance(p,dict) and p.get('type')=='image_url' for p in content)
            content='\n'.join(p.get('text','') for p in content if isinstance(p,dict) and p.get('type')=='text' and isinstance(p.get('text'),str))
        return content if isinstance(content,str) else '', 'image' if image else None, messages[:index]
    return '',None,[]
