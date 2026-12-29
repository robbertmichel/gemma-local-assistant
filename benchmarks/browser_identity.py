"""Identify live main browsers separately from their replaceable helper processes."""

import subprocess

_MAIN = ('/Contents/MacOS/Google Chrome', '/Contents/MacOS/Chromium')


def parse_snapshot(text):
    if type(text) is not str:
        raise ValueError('Browser process snapshot must be text')
    result = {}
    for line in text.splitlines():
        if not line.strip().endswith(_MAIN):
            continue
        fields = line.strip().split(None, 7)
        if len(fields) != 8 or not fields[7].startswith('/') or not fields[7].endswith(_MAIN):
            raise ValueError('Incomplete browser process identity')
        pid, state = fields[:2]
        executable = fields[7]
        if state.startswith('Z'):
            continue
        if not pid.isdecimal() or int(pid) <= 0 or str(int(pid)) != pid or pid in result:
            raise ValueError('Invalid or duplicate browser process identity')
        result[pid] = {'started': ' '.join(fields[2:7]), 'executable': executable}
    return result


def snapshot():
    return parse_snapshot(subprocess.check_output(
        ['/bin/ps', '-wwaxo', 'pid=,state=,lstart=,comm='], text=True, timeout=5))


def missing(before, after):
    return [pid for pid, identity in before.items() if after.get(pid) != identity]
