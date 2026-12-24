"""Project regression tests; run discovery from the repository root."""

# Standard unittest runs must not inherit the owner's backend/work policy.
# Direct optional hardware/browser/audio entry points keep their real config.
import atexit
import os
from pathlib import Path
import sys
import tempfile

_invocation=Path(sys.argv[0])
if sys.argv[0].endswith(' -m unittest') or (_invocation.name=='__main__.py' and _invocation.parent.name=='unittest'):
    _configuration=tempfile.TemporaryDirectory(prefix='gemma-unit-config-')
    atexit.register(_configuration.cleanup)
    os.environ['GEMMA_CONFIG']=str(Path(_configuration.name)/'synthetic.ini')

# Existing feature tests exercise their own boundary. Authentication tests
# explicitly turn this test-only bypass off and use synthetic credentials.
from web.app import app
app.config.update(TESTING=True,TEST_WEB_AUTH_BYPASS=True,PROPAGATE_EXCEPTIONS=False,
                  SECRET_KEY='synthetic-test-secret-never-used-by-the-running-app')
