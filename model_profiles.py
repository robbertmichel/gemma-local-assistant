"""Model files and llama.cpp settings shared by the installer and app."""

from dataclasses import dataclass
from pathlib import Path

from gemma_config import ALIASES, config_path, load, resolve_path, setting

ROOT = Path(__file__).resolve().parent
PROFILE_FILE = ROOT / "models/gemma-profile"


@dataclass(frozen=True)
class ModelProfile:
    repo: str
    directory: Path
    files: tuple[str, ...]
    context: int
    draft: str | None = None
    projector: str | None = None
    checksums: tuple[str, ...] = ()
    revision: str = "main"
    draft_build: str = ""
    draft_checksum: str = ""

    @property
    def target(self) -> Path:
        return self.directory / self.files[0]


def _profile(name: str) -> ModelProfile:
    row = load(config_path())[f"model.{name}"]
    derived = bool(row["draft"] and row["draft"] not in row["files"].split())
    return ModelProfile(
        row["repo"], resolve_path(row["directory"]), tuple(row["files"].split()),
        int(row["context"]), draft=row["draft"] or None,
        projector=row["projector"] or None,
        checksums=tuple(row["checksums"].split()), revision=row["revision"],
        draft_build=row.get("draft_build", "") if derived else "",
        draft_checksum=row.get("draft_checksum", "") if derived else "",
    )


PROFILES = {name: _profile(name) for name in ("small", "medium", "full")}
SMALL, MEDIUM, FULL = (PROFILES[name] for name in ("small", "medium", "full"))


def active_profile() -> ModelProfile:
    if config_path().is_file():
        name = setting("installation", "profile")
    else:
        try:
            name = PROFILE_FILE.read_text().strip()
        except FileNotFoundError:
            return FULL
    return PROFILES[ALIASES.get(name, name)]
