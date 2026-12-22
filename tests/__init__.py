"""Project regression tests; run discovery from the repository root."""

# Existing feature tests exercise their own boundary. Authentication tests
# explicitly turn this test-only bypass off and use synthetic credentials.
from web.app import app
app.config.update(TESTING=True,TEST_WEB_AUTH_BYPASS=True,PROPAGATE_EXCEPTIONS=False,
                  SECRET_KEY='synthetic-test-secret-never-used-by-the-running-app')
