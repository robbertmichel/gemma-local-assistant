"""One fixed frontend/Kokoro workload, under external ownership/power guards."""

import argparse
from pathlib import Path
from unittest.mock import patch

from benchmarks.browser_voice_workflow import run
from helper_host import select_backend


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend',choices=('llama','litert'),required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    select_backend(args.backend)
    # Pin this isolated comparison's backend in every request thread. The private
    # fixture does not change the owner's production routing or installation INI.
    with patch('inference_backends.routing.decision',return_value=args.backend):
        run(args.output)


if __name__ == '__main__':
    main()
