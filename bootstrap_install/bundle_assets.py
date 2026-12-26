"""Portable source-bootstrap bundle inventory and non-executed launcher templates."""

MODULES=('__init__.py','__main__.py','manifest.py','plan.py','prepare.py',
         'commands.py','ownership.py','fetch.py','bundle_assets.py','bundle.py','launch.py')
EXECUTABLE='Contents/MacOS/GemmaBootstrap'
LAUNCHER='''#!/bin/sh
set -eu
resources=$(CDPATH= cd "$(dirname "$0")/../Resources" && pwd -P)
exec /usr/bin/osascript "$resources/open-terminal.applescript" "$resources"
'''
APPLESCRIPT='''on run argv
    set resources to item 1 of argv
    tell application "Terminal"
        activate
        do script "/bin/sh " & quoted form of (resources & "/run-bootstrap.sh")
    end tell
end run
'''
RUN='''#!/bin/sh
set -eu
resources=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
cd "$resources"
if ! /usr/bin/xcode-select -p >/dev/null 2>&1; then
    echo "Install Apple's Command Line Tools with xcode-select --install, then reopen this app."
    exit 1
fi
exec /usr/bin/python3 -B -m bootstrap_install.launch
'''
SCRIPT_FILES={EXECUTABLE:LAUNCHER,
              'Contents/Resources/open-terminal.applescript':APPLESCRIPT,
              'Contents/Resources/run-bootstrap.sh':RUN}
FILES=tuple('Contents/Resources/bootstrap_install/'+name for name in MODULES)+tuple(SCRIPT_FILES)+(
       'Contents/Resources/gemma-bootstrap.json','Contents/Info.plist')
