"""Selected native model + actual frontend/Kokoro, synthetic storage, owned Chrome.

Run only under the exclusive model controller and an outer host-resource guard.
The loopback fixture has no owner authentication/session or personal data.
"""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import signal
import subprocess
import threading
from unittest.mock import patch

import local_gemma as gemma
from benchmarks.inference_runtime import Runtime
from benchmarks.litert_app_qualification import isolated_app
from browser_agent.ownership import browser_environment

ROOT = Path(__file__).resolve().parents[1]


def run(output):
    from werkzeug.serving import make_server
    from voice.retention import release_idle
    artifacts = (output, output.with_name(output.stem+'-browser.json'),
                 output.with_suffix('.browser.log'))
    if any(path.exists() for path in artifacts):
        raise FileExistsError('Preserve earlier workflow results')
    if any(gemma._managed_pid(profile.target) for profile in gemma.PROFILES.values()):
        raise RuntimeError('Use the exclusive model controller first')
    report = {'status': 'running', 'model': gemma.TARGET.name,
        'scope': 'Isolated real handlers/HTML/JS, native model and Chrome/Kokoro with an explicit silent processing sink. No physical output-device, microphone, owner data, energy or security qualification. Group memory includes automation; shared pages can overlap.'}
    def save():
        output.write_text(json.dumps(report, indent=2)+'\n')
        output.chmod(0o600)
    def interrupted(*args):
        raise KeyboardInterrupt('Workflow interrupted')
    signal.signal(signal.SIGTERM, interrupted)
    save()
    with Runtime(http_timeout=5) as runtime, ExitStack() as stack:
        browser = server = None
        try:
            report['load'] = runtime.start()
            fixtures = runtime.store/'browser-fixtures'
            library = fixtures/'library'
            library.mkdir(parents=True)
            for name, value in [('web.storage.UPLOADS', fixtures/'uploads'),
                ('web.library.FOLDER', library), ('web.routes_files.FOLDER', library),
                ('web.task_store.TASKS_FILE', fixtures/'tasks.json'),
                ('web.custom_actions.ACTION_FILE', fixtures/'actions.json'),
                ('web.work_area.WORK', library/'work')]:
                stack.enter_context(patch(name, value))
            app = isolated_app()
            app.add_url_rule('/qualification/slots', endpoint='qualification_slots',
                             view_func=lambda: runtime.get('/slots'))
            server = make_server('127.0.0.1', 0, app, threaded=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            result = output.with_name(output.stem+'-browser.json')
            command = [str(ROOT/'.venv-stagehand315/bin/python'), '-m',
                'benchmarks.browser_voice_probe', '--url',
                f'http://127.0.0.1:{server.server_port}', '--output', str(result)]
            with browser_environment(os.environ) as environment:
                with output.with_suffix('.browser.log').open('w') as log:
                    browser = subprocess.Popen(command, cwd=ROOT, env=environment,
                        stdout=log, stderr=subprocess.STDOUT)
                    try:
                        code = browser.wait(timeout=480)
                    finally:
                        if browser.poll() is None:
                            browser.terminate()
                            try:
                                browser.wait(timeout=10)
                            except subprocess.TimeoutExpired:
                                browser.kill()
                                browser.wait(timeout=5)
            report['browser'] = json.loads(result.read_text()) if result.exists() else {'status': 'missing'}
            if code or report['browser']['status'] != 'complete':
                raise RuntimeError('Browser workflow failed; see private browser report')
            report['status'] = 'complete'
        except BaseException as error:
            report.update(status='failed', error=type(error).__name__+': '+str(error))
            raise
        finally:
            if server:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)
            release_idle()
            report['resources'] = runtime.summary()
            save()
    report['resources'] = runtime.summary()
    if report['resources'].get('guard_stop_reason'):
        report.update(status='failed', error=report['resources']['guard_stop_reason'])
    save()
    if report['status'] != 'complete':
        raise RuntimeError(report['error'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args().output)
