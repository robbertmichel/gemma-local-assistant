"""Check that the distributed LaunchAgent template becomes a portable user job."""

import plistlib
import tempfile
import unittest
from pathlib import Path

from browser_agent.install_launchagent import LABEL, render_launch_agent


class LaunchAgentTemplateTest(unittest.TestCase):
    def test_render_uses_actual_checkout_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "My & Project"
            python = root / ".venv-stagehand315" / "bin" / "python"
            python.parent.mkdir(parents=True)
            python.touch()
            resolved_root = root.resolve()

            data = plistlib.loads(render_launch_agent(root))

            self.assertEqual(data["Label"], LABEL)
            self.assertEqual(data["ProgramArguments"],
                             [str(resolved_root / ".venv-stagehand315/bin/python"),
                              "-m", "browser_agent.pihole_filter"])
            self.assertEqual(data["WorkingDirectory"], str(resolved_root))
            self.assertEqual(data["StandardOutPath"],
                             str(resolved_root / "browser_agent" / "pihole-update.log"))
            self.assertEqual(data["StandardErrorPath"], data["StandardOutPath"])


if __name__ == "__main__":
    unittest.main()
