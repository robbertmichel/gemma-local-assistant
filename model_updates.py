"""Check and download the Hugging Face assets used by this project."""

import fcntl
import hashlib
import json
from functools import lru_cache
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

# The check button explicitly needs network access; normal Kokoro use stays offline.
os.environ["HF_HUB_OFFLINE"] = "0"
os.environ["TRANSFORMERS_OFFLINE"] = "0"

from huggingface_hub import HfApi, hf_hub_download, snapshot_download
from huggingface_hub.constants import HF_HUB_CACHE

from model_profiles import ROOT, ModelProfile, active_profile


ASSETS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("mlx-community/Kokoro-82M-bf16", (
        "config.json", "kokoro-v1_0.safetensors", "voices/af_heart.safetensors",
        "voices/af_bella.safetensors",
        "voices/bf_emma.safetensors",
    )),
)
FLUX_REPO = "mlx-community/flux2-klein-4b-4bit"
FLUX_CACHE = ROOT / "flux/cache/hub"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@lru_cache(maxsize=12)
def _file_hash(path: Path, size: int, modified_ns: int) -> str:
    return _sha256(path)


def _matches(path: Path, checksum: str) -> bool:
    try:
        stat = path.stat()
        return _file_hash(path, stat.st_size, stat.st_mtime_ns) == checksum
    except FileNotFoundError:
        return False


def install_gemma(profile: ModelProfile, *, before_replace=None, prepare_draft=False) -> None:
    """Install model files, publishing each pinned file after verification."""
    profile.directory.mkdir(parents=True, exist_ok=True)
    if not profile.checksums:
        for name in profile.files:
            hf_hub_download(repo_id=profile.repo, filename=name, local_dir=profile.directory)
        return
    with (profile.directory / ".download.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for name, checksum in zip(profile.files, profile.checksums, strict=True):
            target = profile.directory / name
            if _matches(target, checksum):
                continue
            partial = target.with_suffix(".gguf.part")
            previous = ROOT / "models" / partial.name
            if previous.is_file() and not partial.exists():
                previous.replace(partial)
            if not _matches(partial, checksum):
                subprocess.run([
                    "curl", "--fail", "--location", "--retry", "2",
                    "--continue-at", "-", "--output", str(partial),
                    f"https://huggingface.co/{profile.repo}/resolve/{profile.revision}/{name}",
                ], check=True)
            if not _matches(partial, checksum):
                partial.unlink()
                raise RuntimeError(f"Checksum mismatch for {name}. Run again to download a fresh copy.")
            if before_replace is not None:
                before_replace()
            partial.replace(target)
        if profile.draft_build and not _matches(profile.directory / profile.draft, profile.draft_checksum):
            if not prepare_draft:
                raise RuntimeError('QAT draft needs explicit installation-time preparation; rerun the installer')
            from prepare_qat import prepare
            if before_replace is not None:
                before_replace()
            prepare(profile)


def _gemma_status(api) -> "UpdateStatus":
    profile = active_profile()
    if profile.checksums:
        invalid = tuple(name for name, checksum in zip(profile.files, profile.checksums, strict=True)
                        if not _matches(profile.directory / name, checksum))
        if profile.draft_build and not _matches(profile.directory / profile.draft, profile.draft_checksum):
            invalid += (profile.draft,)
        revision = profile.revision
        return UpdateStatus(profile.repo, profile.files, "" if invalid else revision, revision, invalid)
    info = api.model_info(profile.repo, revision="main", files_metadata=True)
    siblings = {item.rfilename: item for item in info.siblings}
    missing = tuple(name for name in profile.files if not (profile.directory / name).is_file())
    # GGUF files were installed directly, so no Hugging Face cache revision exists.
    # Compare their actual contents with the Hub's LFS hashes.
    current = not missing and all(
        name in siblings and getattr(siblings[name], "lfs", None)
        and _file_hash(profile.directory / name, (profile.directory / name).stat().st_size,
                       (profile.directory / name).stat().st_mtime_ns) == siblings[name].lfs["sha256"]
        for name in profile.files
    )
    return UpdateStatus(profile.repo, profile.files, info.sha if current else "",
                        info.sha, missing)


def _flux_status(api) -> "UpdateStatus":
    cache = FLUX_CACHE / ("models--" + FLUX_REPO.replace("/", "--"))
    ref = cache / "refs/main"
    local_revision = ref.read_text().strip() if ref.exists() else ""
    snapshot = cache / "snapshots" / local_revision
    info = api.model_info(FLUX_REPO, revision="main")
    required = tuple(item.rfilename for item in info.siblings
                     if item.rfilename.endswith((".safetensors", ".json", ".jinja", ".txt")))
    missing = tuple(name for name in required if not (snapshot / name).is_file())
    remote_revision = info.sha
    return UpdateStatus(FLUX_REPO, (), local_revision, remote_revision, missing)


@dataclass(frozen=True)
class UpdateStatus:
    repo_id: str
    files: Tuple[str, ...]
    local_revision: str
    remote_revision: str
    missing_files: Tuple[str, ...]

    @property
    def needs_update(self) -> bool:
        return self.local_revision != self.remote_revision or bool(self.missing_files)


def check_updates() -> List[UpdateStatus]:
    """Compare installed cache revisions and required files with the Hub."""
    api = HfApi()
    statuses = []
    for repo_id, files in ASSETS:
        cache = Path(HF_HUB_CACHE) / ("models--" + repo_id.replace("/", "--"))
        ref = cache / "refs" / "main"
        local_revision = ref.read_text().strip() if ref.exists() else ""
        snapshot = cache / "snapshots" / local_revision
        missing = tuple(name for name in files if not (snapshot / name).exists())
        if repo_id == "mlx-community/Kokoro-82M-bf16":
            built = Path(__file__).resolve().parent / "models/kokoro-82m-v1.0-fp16"
            manifest = built / "BUILD_INFO.json"
            built_revision = json.loads(manifest.read_text()).get("source_revision") if manifest.exists() else ""
            if (built_revision != local_revision or not (built / "model.safetensors").exists()
                    or not (built / "voices/af_heart.safetensors").exists()
                    or not (built / "voices/af_bella.safetensors").exists()
                    or not (built / "voices/bf_emma.safetensors").exists()):
                missing += ("local FP16 build",)
        remote_revision = api.model_info(repo_id, revision="main").sha
        statuses.append(UpdateStatus(repo_id, files, local_revision, remote_revision, missing))
    statuses.append(_gemma_status(api))
    statuses.append(_flux_status(api))
    return statuses


def download_updates(statuses: List[UpdateStatus]) -> List[str]:
    """Download only the files this app uses; leave other models untouched."""
    updated = []
    profile = active_profile()
    for status in statuses:
        if status.needs_update:
            if profile.checksums and status.repo_id == profile.repo:
                from local_gemma import stop_server
                install_gemma(profile, before_replace=stop_server)
                updated.append(status.repo_id)
                continue
            if status.repo_id == profile.repo:
                snapshot = Path(snapshot_download(repo_id=profile.repo, revision="main",
                                                  allow_patterns=list(profile.files)))
                staged = []
                try:
                    for name in profile.files:
                        target = profile.directory / name
                        temporary = target.with_name(target.name + ".update")
                        shutil.copy2(snapshot / name, temporary)
                        staged.append((temporary, target))
                    from local_gemma import stop_server
                    stop_server()
                    for temporary, target in staged:
                        os.replace(temporary, target)
                finally:
                    for temporary, _ in staged:
                        temporary.unlink(missing_ok=True)
                updated.append(status.repo_id)
                continue
            if status.repo_id == FLUX_REPO:
                snapshot_download(repo_id=FLUX_REPO, revision="main",
                                  cache_dir=str(FLUX_CACHE))
                updated.append(status.repo_id)
                continue
            snapshot_download(repo_id=status.repo_id, revision="main",
                              allow_patterns=list(status.files))
            if status.repo_id == "mlx-community/Kokoro-82M-bf16":
                root = Path(__file__).resolve().parent
                subprocess.run([str(root / ".venv-mlx315/bin/python"),
                                "-m", "voice.build_mlx_model"],
                               cwd=str(root), check=True)
            updated.append(status.repo_id)
    return updated
