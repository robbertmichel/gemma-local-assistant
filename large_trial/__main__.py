"""Explicit preparation and execution for a fresh, isolated Large checkout."""
import argparse
import os
from pathlib import Path
import sys

from large_trial.core import ROOT,admission,facts


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--preflight',action='store_true',help='No downloads, builds or models')
    group.add_argument('--setup',action='store_true',help='Build locally and download pinned models')
    group.add_argument('--setup-run',action='store_true',help='Prepare, then run with the isolated interpreter')
    group.add_argument('--run',action='store_true',help='Run the prepared coding/Stop trial')
    group.add_argument('--package',type=Path,help='Build a source-only ZIP for another Mac')
    parser.add_argument('--output',type=Path,help='New results directory, or blocked preflight ZIP')
    args=parser.parse_args(argv);os.umask(0o077)
    if args.package:
        if args.output:parser.error('--package takes its own destination')
        from large_trial.package import build
        files=build(args.package);print('Source package prepared:',len(files),'allowlisted files')
        return 0
    from large_trial.preflight import inspect
    if args.preflight:return 0 if inspect(output=args.output) is None else 2
    reason=admission(facts())
    if reason:
        inspect(output=args.output if args.output and args.output.suffix=='.zip' else None)
        return 2
    if sys.version_info[:2]<(3,13):
        parser.error('Use Python 3.13 or newer for isolated setup')
    if args.setup or args.setup_run:
        if args.setup and args.output:parser.error('--setup does not use --output')
        if args.setup_run and args.output is None:parser.error('--setup-run requires a NEW --output directory')
        from large_trial.setup import install
        install()
        if args.setup_run:
            interpreter=str(ROOT/'.venv-large-test/bin/python')
            os.execv(interpreter,[interpreter,'-m','large_trial','--run','--output',str(args.output)])
        print('Setup finished. Run the trial with .venv-large-test/bin/python -m large_trial --run --output NEW_DIRECTORY')
        return 0
    if sys.prefix==sys.base_prefix or Path(sys.prefix).resolve()!=ROOT/'.venv-large-test':
        parser.error('Run with this package’s .venv-large-test/bin/python')
    if args.output is None:parser.error('--run requires a NEW --output directory')
    from large_trial.run import run
    run(args.output);return 0


if __name__=='__main__':raise SystemExit(main())
