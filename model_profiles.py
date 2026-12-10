"""Model files and llama.cpp settings shared by the installer and app."""

from dataclasses import dataclass
from pathlib import Path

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

    @property
    def target(self) -> Path:
        return self.directory / self.files[0]


FULL = ModelProfile(
    "unsloth/gemma-4-26B-A4B-it-GGUF", ROOT / "benchmarks/gemma_mtp/models",
    ("gemma-4-26B-A4B-it-UD-Q4_K_M.gguf", "mtp-gemma-4-26B-A4B-it.gguf", "mmproj-BF16.gguf"),
    16_384, draft="mtp-gemma-4-26B-A4B-it.gguf",
)
SMALL = ModelProfile(
    "unsloth/gemma-4-E4B-it-GGUF", ROOT / "models/small",
    ("gemma-4-E4B-it-Q5_K_M.gguf", "mmproj-BF16.gguf"),
    8_192, projector="mmproj-BF16.gguf",
    revision="bfc15c382204943c3a8fff0c750b94ae2364d7a3",
    checksums=(
        "a5d6e634db151368d2caa4270fd32ab604d96c2d1291950586989f46d8e17d36",
        "ee01cba03fd9c71ea2ea722225d24a84f72e7197714367e550ef705ef8851bc6",
    ),
)
PROFILES = {"full": FULL, "small": SMALL}


def active_profile() -> ModelProfile:
    try:
        name = PROFILE_FILE.read_text().strip()
    except FileNotFoundError:
        return FULL
    return PROFILES[name]
