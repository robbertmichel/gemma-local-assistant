"""Diagnostics must tolerate broken setup without loading models or exposing env."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from web import diagnostics as diagnostic


class DiagnosticsTest(unittest.TestCase):
    def test_asset_checks_empty_missing_and_nonexecutable_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/"helper"
            self.assertFalse(diagnostic.asset("test", path, True, "install")["ready"])
            path.touch()
            self.assertFalse(diagnostic.asset("test", path, True, "install")["ready"])
            path.write_bytes(b"nonempty")
            with patch.object(diagnostic.os, "access", return_value=False):
                result = diagnostic.asset("test", path, True, "install", executable=True)
                self.assertFalse(result["ready"])
                self.assertEqual(result["action"], "install")
            self.assertTrue(diagnostic.asset("test", path, True, "install")["ready"])

    @patch("web.diagnostics.config_path", return_value=Path("/private/tmp/gemma-diagnostic-missing.ini"))
    def test_page_counts_are_not_mislabeled_as_model_budget(self, _path):
        with patch.object(diagnostic.platform, "system", return_value="Darwin"), \
             patch.object(diagnostic, "_capture", side_effect=[str(24*1024**3),
                "Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free: 100.\nPages inactive: 200.\n"]):
            result = diagnostic.memory()
        self.assertEqual(result["total_bytes"], 24*1024**3)
        self.assertEqual(result["free_page_bytes"], 100*16384)
        self.assertEqual(result["inactive_page_bytes"], 200*16384)
        self.assertIn("not a safe model budget", result["limits"])

    def test_invalid_configuration_reports_actions_without_dumping_environment(self):
        with patch.object(diagnostic, "active_profile", side_effect=KeyError("bad")), \
             patch.object(diagnostic, "_capture", return_value=None), \
             patch.dict("os.environ", {"SECRET_TOKEN": "do-not-expose-this",
                "KOKORO_VOICE": "../../private-value", "GEMMA_WHISPER_CHECK_BACKEND": "invalid"}):
            result = diagnostic.snapshot()
        self.assertFalse(result["files_ready"]["chat"])
        self.assertGreater(len(result["errors"]), 0)
        self.assertNotIn("do-not-expose-this", json.dumps(result))
        self.assertNotIn("../../private-value", json.dumps(result))

    def test_fresh_cli_snapshot_imports_no_inference_framework_or_worker(self):
        code = '''import sys
from unittest.mock import patch
from web.diagnostics import snapshot
with patch('web.diagnostics._capture',return_value=None), patch('subprocess.Popen',side_effect=AssertionError('worker start')):
    result=snapshot()
assert not {'torch','whisper','mlx','numpy','mlx_audio','kokoro_onnx'} & set(sys.modules)
assert result['limits']
'''
        subprocess.run([sys.executable, "-c", code], check=True, timeout=15,
                       capture_output=True, text=True)

    def test_missing_onnx_worker_is_required_unless_legacy_package_is_present(self):
        original=diagnostic.path_setting
        def path(section,key):
            return Path('/missing-test-onnx-worker/python') if (section,key)==('tts','onnx_worker_python') else original(section,key)
        for legacy in (None,object()):
            with (self.subTest(legacy=legacy is not None),
                  patch.dict('os.environ',KOKORO_RUNTIME='onnx'),
                  patch.object(diagnostic,'path_setting',side_effect=path),
                  patch.object(diagnostic.importlib.util,'find_spec',return_value=legacy),
                  patch.object(diagnostic,'_capture',return_value=None)):
                value=diagnostic.snapshot()
                worker=next(row for row in value['assets']['speech'] if row['name']=='ONNX worker Python')
                self.assertEqual(worker['required'],legacy is None)
                self.assertFalse(worker['ready'])

    def test_route_uses_same_read_only_snapshot(self):
        from web.app import app
        with patch.object(diagnostic, "snapshot", return_value={"files_ready": {"chat": False}}):
            result = app.test_client().get("/api/diagnostics")
            self.assertEqual(result.status_code, 200)
            self.assertFalse(result.json["files_ready"]["chat"])


if __name__ == "__main__":
    unittest.main()
