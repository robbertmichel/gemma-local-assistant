"""Checks that update detection stays scoped to installed model assets."""

from dataclasses import replace
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import model_updates
from model_profiles import FULL, MEDIUM, SMALL


class ModelUpdateTest(unittest.TestCase):
    def test_kokoro_download_rebuilds_fp16_model(self):
        status = model_updates.UpdateStatus(
            "mlx-community/Kokoro-82M-bf16", ("model.safetensors",),
            "old", "new", (),
        )
        with patch.object(model_updates, "snapshot_download") as download, \
             patch.object(model_updates.subprocess, "run") as run:
            self.assertEqual(model_updates.download_updates([status]), [status.repo_id])
        download.assert_called_once()
        run.assert_called_once()
        self.assertIn("voice.build_mlx_model", run.call_args.args[0])

    def test_revision_and_missing_file_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / "models--example--model"
            (repo / "refs").mkdir(parents=True)
            (repo / "refs" / "main").write_text("old")
            (repo / "snapshots" / "old").mkdir(parents=True)
            (repo / "snapshots" / "old" / "weights.gguf").write_bytes(b"data")
            with patch.object(model_updates, "HF_HUB_CACHE", directory), \
                 patch.object(model_updates, "ASSETS", (("example/model", ("weights.gguf",)),)), \
                 patch.object(model_updates, "_gemma_status"), \
                 patch.object(model_updates, "_flux_status"), \
                 patch.object(model_updates, "HfApi") as api:
                api.return_value.model_info.return_value = SimpleNamespace(sha="new")
                status = model_updates.check_updates()[0]
            self.assertTrue(status.needs_update)
            self.assertEqual(status.missing_files, ())
            self.assertEqual(status.local_revision, "old")
            self.assertEqual(status.remote_revision, "new")

    def test_gemma_checks_installed_files_against_hub_hashes(self):
        with tempfile.TemporaryDirectory() as directory:
            files = ("model.gguf", "draft.gguf")
            for name in files:
                (Path(directory) / name).write_bytes(name.encode())
            siblings = [SimpleNamespace(rfilename=name, lfs={"sha256": model_updates._sha256(Path(directory) / name)})
                        for name in files]
            api = SimpleNamespace(model_info=lambda *args, **kwargs: SimpleNamespace(sha="new", siblings=siblings))
            for profile in (FULL, MEDIUM):
                from dataclasses import replace
                installed = replace(profile, directory=Path(directory), files=files,
                                    checksums=(), draft_build='', draft_checksum='')
                with self.subTest(profile=profile.repo), \
                     patch.object(model_updates, "active_profile", return_value=installed):
                    self.assertFalse(model_updates._gemma_status(api).needs_update)
                    (Path(directory) / files[0]).write_bytes(b"changed")
                    self.assertTrue(model_updates._gemma_status(api).needs_update)
                    (Path(directory) / files[0]).write_bytes(files[0].encode())

    def test_pinned_small_files_are_verified_before_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            partial = root / "model.gguf.part"
            partial.write_bytes(b"verified model")
            profile = replace(SMALL, directory=root, files=("model.gguf",),
                              checksums=(model_updates._sha256(partial),))
            with patch.object(model_updates.subprocess, "run") as download, \
                 patch.object(model_updates, "active_profile", return_value=profile):
                model_updates.install_gemma(profile)
                download.assert_not_called()
                self.assertFalse(partial.exists())
                self.assertFalse(model_updates._gemma_status(None).needs_update)

    def test_legacy_medium_install_downloads_its_three_files(self):
        with tempfile.TemporaryDirectory() as directory:
            files = ('gemma-4-12b-it-Q5_K_M.gguf', 'mtp-gemma-4-12b-it.gguf', 'mmproj-BF16.gguf')
            profile = replace(MEDIUM, directory=Path(directory),
                              repo='unsloth/gemma-4-12b-it-GGUF', files=files,
                              checksums=(), draft_build='', draft_checksum='')
            with patch.object(model_updates, "hf_hub_download") as download:
                model_updates.install_gemma(profile)
            self.assertEqual(download.call_count, 3)
            self.assertEqual(
                [call.kwargs["filename"] for call in download.call_args_list],
                list(files),
            )
            self.assertTrue(all(call.kwargs["repo_id"] == profile.repo
                                for call in download.call_args_list))

    def test_flux_uses_its_separate_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "models--mlx-community--flux2-klein-4b-4bit"
            (cache / "refs").mkdir(parents=True)
            (cache / "refs/main").write_text("old")
            weights = cache / "snapshots/old/transformer/model.safetensors"
            weights.parent.mkdir(parents=True)
            weights.write_bytes(b"weights")
            api = SimpleNamespace(model_info=lambda *args, **kwargs: SimpleNamespace(
                sha="new", siblings=[SimpleNamespace(rfilename="transformer/model.safetensors")]))
            with patch.object(model_updates, "FLUX_CACHE", Path(directory)):
                status = model_updates._flux_status(api)
            self.assertTrue(status.needs_update)
            self.assertEqual(status.local_revision, "old")

    def test_flux_download_uses_image_runtime_cache(self):
        status = model_updates.UpdateStatus(model_updates.FLUX_REPO, (), "old", "new", ())
        with patch.object(model_updates, "snapshot_download") as download:
            self.assertEqual(model_updates.download_updates([status]), [model_updates.FLUX_REPO])
        self.assertEqual(download.call_args.kwargs["cache_dir"], str(model_updates.FLUX_CACHE))


if __name__ == "__main__":
    unittest.main()
