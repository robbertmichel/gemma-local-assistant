"""Keep one selected Gemma text runtime available to local/SSH helper clients."""

import signal
import threading

import local_gemma as gemma


def select_backend(backend):
    if backend is None:
        return
    if type(backend) is not str or backend not in ('llama', 'litert'):
        raise ValueError('Select llama or litert without changing installation settings')
    from inference_backends.selection import profile
    from model_profiles import active_profile
    selected = profile(active_profile(), backend=backend)
    gemma.PROFILE = selected
    gemma.TARGET = selected.target
    gemma.DRAFT = selected.directory/selected.draft if selected.draft else None
    gemma.MMPROJ = selected.directory/selected.projector if selected.projector else None


def main(backend=None) -> None:
    select_backend(backend)
    stopped = threading.Event()
    original = gemma._server_command
    def monitored(*, vision=False):
        return original(vision=vision) + ['--slots']
    gemma._server_command = monitored
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stopped.set())
    owned = None
    try:
        gemma.ensure_server(cancelled=stopped)
        owned = gemma._process
        print(f'Gemma helper host ready: {gemma.TARGET.name}, context{gemma.PROFILE.context}. '
              'MCP clients attach via stdio/SSH; model HTTP remains loopback only.', flush=True)
        while not stopped.wait(1):
            if gemma._managed_pid(vision=False) is None:
                raise RuntimeError('Text runtime stopped or switched modes; restart the helper host when available')
    finally:
        # A later app/vision worker must never be killed by this host's exit hook.
        with gemma.exclusive_model_runtime():
            if owned is not None and owned.poll() is None and gemma._managed_pid() == owned.pid:
                gemma.stop_server()
            else:
                gemma._process = None


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', choices=('llama', 'litert'))
    main(parser.parse_args().backend)
