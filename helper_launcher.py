"""Codex stdio launcher; connection choices live only in private gemma.ini."""

import os

from configure_helper import connection
from gemma_config import ROOT,setting


def main() -> None:
    settings=connection(setting('helper','ssh_host') or None,setting('helper','ssh_project') or None)
    os.chdir(ROOT)
    os.execv(settings['command'],[settings['command'],*settings['args']])


if __name__=='__main__':main()
