"""Installation receipts must never bless an incompatible or failed build."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import native_build as build


class NativeBuildTest(unittest.TestCase):
    def test_receipt_tracks_sources_architecture_and_rebuilds(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runtime = root / ".native-runtime"
            runtime.mkdir()
            artifact, source = runtime/"helper", root/"helper.c"
            artifact.write_bytes(b"compiled")
            source.write_text("version one")
            receipt = runtime/"builds.json"
            with patch.object(build, "ROOT", root), patch.object(build, "RUNTIME", runtime), \
                 patch.object(build, "MANIFEST", receipt), \
                 patch.object(build.platform, "machine", return_value="arm64"), \
                 patch.object(build.subprocess, "check_output", return_value="arm64\n"):
                build.record("test", artifact, [source], compiler="test compiler")
                first = json.loads(receipt.read_text())["test"]
                source.write_text("version two")
                build.record("test", artifact, [source])
                second = json.loads(receipt.read_text())["test"]
            self.assertNotEqual(first["source_sha256"], second["source_sha256"])
            self.assertEqual(second["architecture"], "arm64")
            self.assertEqual(set(runtime.iterdir()), {artifact, receipt})

    def test_wrong_architecture_leaves_existing_receipt_unchanged(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipt = root/"builds.json"
            receipt.write_text('{"previous": {}}')
            with patch.object(build, "MANIFEST", receipt), \
                 patch.object(build.platform, "machine", return_value="arm64"), \
                 patch.object(build.subprocess, "check_output", return_value="x86_64\n"):
                with self.assertRaises(RuntimeError):
                    build.record("test", root/"helper", [])
            self.assertEqual(receipt.read_text(), '{"previous": {}}')

    def test_failed_compilation_does_not_create_receipt(self):
        with patch("voice.build_apple_speech.build", side_effect=RuntimeError("compile failed")), \
             patch.object(build, "record") as record:
            with self.assertRaisesRegex(RuntimeError, "compile failed"):
                build.build_apple()
            record.assert_not_called()

    def test_failed_pcm_compile_or_wrong_architecture_preserves_installed_binary(self):
        for failure in ("compile", "architecture"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as temporary:
                runtime = Path(temporary)
                destination = runtime/"audio-pcm"
                destination.mkdir()
                artifact = destination/"libgemma_pcm_c.dylib"
                artifact.write_bytes(b"previous good build")
                staged_paths = []
                def compile_candidate(backend, staged):
                    staged_paths.append(staged)
                    staged.write_bytes(b"incomplete candidate")
                    if failure == "compile":
                        raise RuntimeError("compile failed")
                    return [], "compiler"
                with patch.object(build, "RUNTIME", runtime), \
                     patch.object(build, "_compile_pcm", side_effect=compile_candidate), \
                     patch.object(build.platform, "machine", return_value="arm64"), \
                     patch.object(build.subprocess, "check_output", return_value="x86_64\n"), \
                     patch.object(build, "record") as record:
                    with self.assertRaises(RuntimeError):
                        build.build_pcm("c")
                    record.assert_not_called()
                self.assertEqual(artifact.read_bytes(), b"previous good build")
                self.assertFalse(staged_paths[0].parent.exists())

    def test_failed_audio_player_build_preserves_installed_binary(self):
        for failure in ("compile", "architecture"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as temporary:
                runtime = Path(temporary)
                destination = runtime/"audio-player"
                destination.mkdir()
                artifact = destination/"GemmaAudioPlayer"
                artifact.write_bytes(b"previous good build")
                staged_paths = []

                def compile_candidate(command, **_kwargs):
                    staged = Path(command[-1])
                    staged_paths.append(staged)
                    staged.write_bytes(b"incomplete candidate")
                    if failure == "compile":
                        raise RuntimeError("compile failed")

                with patch.object(build, "RUNTIME", runtime), \
                     patch.object(build.subprocess, "run", side_effect=compile_candidate), \
                     patch.object(build.platform, "machine", return_value="arm64"), \
                     patch.object(build.subprocess, "check_output", return_value="x86_64\n"), \
                     patch.object(build, "record") as record:
                    with self.assertRaises(RuntimeError):
                        build.build_audio_player()
                    record.assert_not_called()
                self.assertEqual(artifact.read_bytes(), b"previous good build")
                self.assertFalse(staged_paths[0].parent.exists())
